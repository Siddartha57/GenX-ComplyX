"""Persist an ingested circular: document row, clauses, pipeline steps, stored file, audit entry."""
import hashlib
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agents.ingestion import ParsedDocument
from ..config import get_settings
from ..models import (
    ActorType,
    Clause,
    Document,
    PipelineRun,
    PipelineStep,
    SourceType,
    StepStatus,
    utcnow,
)
from . import audit
from .codes import next_code, write_lock


class DuplicateDocument(Exception):
    def __init__(self, existing: Document):
        self.existing = existing
        super().__init__(f"This circular was already ingested as {existing.code}")


def content_hash(parsed: ParsedDocument) -> str:
    """Hash of the normalised text, so the same circular is detected whether it comes as PDF or URL."""
    return hashlib.sha256(" ".join(parsed.text.split()).lower().encode()).hexdigest()


def store_document(db: Session, parsed: ParsedDocument, **kwargs) -> Document:
    """Serialised with other code-generating writes (see services/codes.py)."""
    with write_lock:
        return _store_document(db, parsed, **kwargs)


def _store_document(
    db: Session,
    parsed: ParsedDocument,
    *,
    source_type: SourceType,
    source: str,
    raw_pdf: bytes | None = None,
    regulator: str | None = None,
    title: str | None = None,
    ref_no: str | None = None,
    issue_date: date | None = None,
) -> Document:
    digest = content_hash(parsed)
    if existing := db.scalar(select(Document).where(Document.content_hash == digest)):
        raise DuplicateDocument(existing)

    code = next_code(db, Document, "DOC")
    doc = Document(
        code=code,
        title=(title or parsed.title or source)[:300],
        regulator=(regulator or parsed.regulator or "Unknown")[:40],
        ref_no=(ref_no or parsed.ref_no)[:120],
        issue_date=issue_date or parsed.issue_date,
        source_type=source_type,
        source=source[:1000],
        content_hash=digest,
        page_count=parsed.page_count,
        is_sample=parsed.is_sample,
    )
    for seq, c in enumerate(parsed.clauses, 1):
        doc.clauses.append(Clause(clause_ref=c.clause_ref, text=c.text, seq=seq))

    now = utcnow()
    for step in PipelineStep:
        run = PipelineRun(step=step, status=StepStatus.pending)
        if step == PipelineStep.ingestion:
            run.status, run.started_at, run.finished_at = StepStatus.done, now, now
            pages = f"{parsed.page_count} page{'s' if parsed.page_count != 1 else ''}"
            run.message = f"Parsed {pages}, found {len(parsed.clauses)} clauses"
        doc.pipeline_runs.append(run)

    db.add(doc)
    db.flush()

    if raw_pdf is not None:
        upload_dir = get_settings().upload_dir
        upload_dir.mkdir(parents=True, exist_ok=True)
        (upload_dir / f"{code}.pdf").write_bytes(raw_pdf)

    audit.log(
        db, actor_type=ActorType.ai, actor_name="Ingestion Agent", action="ingested",
        entity_type="document", entity_code=code,
        after={"title": doc.title, "regulator": doc.regulator, "ref_no": doc.ref_no,
               "issue_date": doc.issue_date, "source_type": source_type, "source": doc.source,
               "pages": parsed.page_count, "clauses": len(parsed.clauses), "is_sample": doc.is_sample},
    )
    db.commit()
    return doc
