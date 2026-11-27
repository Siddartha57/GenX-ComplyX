"""Circular ingestion and retrieval endpoints."""
from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..agents import ingestion, pipeline
from ..agents.ingestion import IngestionError
from ..config import get_settings
from ..db import get_db
from ..models import Document, Obligation, ReviewStatus, SourceType, User
from ..schemas import DocumentDetail, DocumentOut, FromUrlIn, ObligationOut, PipelineStepOut
from ..services.documents import DuplicateDocument, store_document
from .deps import officer_only, staff
from .paging import Page

router = APIRouter(prefix="/documents", tags=["documents"], dependencies=[Depends(staff)])


def _duplicate_response(e: DuplicateDocument) -> JSONResponse:
    return JSONResponse(status_code=409, content={
        "detail": str(e), "document_id": e.existing.id, "code": e.existing.code})


def _counts(doc: Document) -> dict:
    findings = [o.finding for o in doc.obligations if o.finding]
    return {
        "clause_count": len(doc.clauses),
        "obligation_count": len(doc.obligations),
        "pending_review_count": sum(f.review_status == ReviewStatus.pending_review for f in findings),
    }


def _load(db: Session, doc_id: int) -> Document:
    doc = db.scalar(
        select(Document).where(Document.id == doc_id).options(
            selectinload(Document.clauses),
            selectinload(Document.obligations).selectinload(Obligation.finding),
            selectinload(Document.pipeline_runs),
        ))
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


def _detail(doc: Document) -> DocumentDetail:
    base = DocumentOut.model_validate(doc).model_dump() | _counts(doc)
    return DocumentDetail(
        **base,
        summary=doc.summary or [],
        clauses=doc.clauses,
        obligations=[ObligationOut.model_validate(o) for o in sorted(doc.obligations, key=lambda o: o.id)],
        pipeline=[PipelineStepOut.model_validate(r) for r in doc.pipeline_runs],
    )


@router.post("/upload", response_model=DocumentDetail, status_code=201,
             responses={409: {"description": "Circular already ingested"}, 422: {"description": "Unreadable file"}})
def upload_pdf(
    file: UploadFile = File(..., description="Circular PDF"),
    regulator: str | None = Form(None),
    title: str | None = Form(None),
    ref_no: str | None = Form(None),
    issue_date: date | None = Form(None),
    db: Session = Depends(get_db),
    _: User = Depends(officer_only),
):
    data = file.file.read(ingestion.MAX_BYTES + 1)
    if len(data) > ingestion.MAX_BYTES:
        raise HTTPException(status_code=413, detail="File is larger than 20 MB")
    try:
        parsed = ingestion.parse_pdf(data)
        doc = store_document(db, parsed, source_type=SourceType.pdf, source=file.filename or "upload.pdf",
                             raw_pdf=data, regulator=regulator or None, title=title or None,
                             ref_no=ref_no or None, issue_date=issue_date)
    except IngestionError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except DuplicateDocument as e:
        return _duplicate_response(e)
    return _detail(_load(db, doc.id))


@router.post("/from-url", response_model=DocumentDetail, status_code=201,
             responses={409: {"description": "Circular already ingested"}, 422: {"description": "Unreadable or blocked URL"}})
def ingest_from_url(body: FromUrlIn, db: Session = Depends(get_db), _: User = Depends(officer_only)):
    url = str(body.url)
    try:
        parsed = ingestion.fetch_url(url)
        doc = store_document(db, parsed, source_type=SourceType.url, source=url,
                             regulator=body.regulator or None, title=body.title or None)
    except IngestionError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except DuplicateDocument as e:
        return _duplicate_response(e)
    return _detail(_load(db, doc.id))


@router.get("", response_model=list[DocumentOut])
def list_documents(
    response: Response,
    regulator: str | None = None,
    q: str | None = Query(None, max_length=200, description="Search title, reference, code"),
    page: Page = Depends(),
    db: Session = Depends(get_db),
):
    """Newest first. Paginated with limit/offset; total in the X-Total-Count header."""
    query = select(Document).order_by(Document.id.desc()).options(
        selectinload(Document.clauses),
        selectinload(Document.obligations).selectinload(Obligation.finding),
    )
    if regulator:
        query = query.where(Document.regulator == regulator)
    docs = db.scalars(query).all()
    if q and q.strip():
        needle = q.strip().lower()
        docs = [d for d in docs if needle in f"{d.code} {d.title} {d.ref_no} {d.regulator}".lower()]
    return page.apply([DocumentOut.model_validate(d).model_copy(update=_counts(d)) for d in docs], response)


@router.get("/{doc_id}", response_model=DocumentDetail)
def get_document(doc_id: int, db: Session = Depends(get_db)):
    return _detail(_load(db, doc_id))


@router.post("/{doc_id}/analyze", response_model=list[PipelineStepOut], status_code=202,
             responses={409: {"description": "Already running, or findings already reviewed"}})
def analyze(doc_id: int, background: BackgroundTasks, db: Session = Depends(get_db),
            _: User = Depends(officer_only)):
    """Start extraction -> citation check -> mapping -> drafting in the background.
    Poll GET /documents/{id}/pipeline for live progress."""
    doc = _load(db, doc_id)
    try:
        pipeline.prepare_analysis(db, doc)
    except pipeline.AnalysisBlocked as e:
        raise HTTPException(status_code=409, detail=str(e))
    background.add_task(pipeline.run_analysis, doc.id)
    db.refresh(doc)
    return doc.pipeline_runs


@router.get("/{doc_id}/pipeline", response_model=list[PipelineStepOut])
def get_pipeline(doc_id: int, db: Session = Depends(get_db)):
    """Status of each agent step: polled by the UI progress strip while analysis runs."""
    return _load(db, doc_id).pipeline_runs


@router.get("/{doc_id}/file", response_class=FileResponse)
def download_original(doc_id: int, db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    path = get_settings().upload_dir / f"{doc.code}.pdf"
    if doc.source_type != SourceType.pdf or not path.exists():
        raise HTTPException(status_code=404, detail="No stored PDF for this document")
    return FileResponse(path, media_type="application/pdf", filename=doc.source)
