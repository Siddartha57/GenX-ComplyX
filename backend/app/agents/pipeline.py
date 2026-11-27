"""Pipeline orchestrator: runs the agents in order for one circular.

    ingestion (already done at upload) -> extraction -> citation_check -> mapping -> drafting

Each step's status/message is committed as it happens, so the UI progress strip can poll
GET /documents/{id}/pipeline. A failure stops the run, marks that step `error` with a
readable message and leaves later steps `pending`; officer decisions are never touched.
"""
import logging
from collections.abc import Callable
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import SessionLocal
from ..llm.client import LLMError
from ..models import (
    ActorType,
    Document,
    DocumentStatus,
    Finding,
    Obligation,
    PipelineRun,
    PipelineStep,
    ReviewStatus,
    StepStatus,
    utcnow,
)
from ..services import audit
from ..services.codes import write_lock
from . import drafting, extraction, mapping

log = logging.getLogger("complyx.pipeline")
ANALYSIS_STEPS = [PipelineStep.extraction, PipelineStep.citation_check, PipelineStep.mapping, PipelineStep.drafting]


class AnalysisBlocked(Exception):
    """Analysis cannot start (already running, or findings already reviewed)."""


def reviewed_findings(db: Session, doc: Document) -> int:
    return db.scalar(select(Finding.id).join(Obligation).where(
        Obligation.document_id == doc.id, Finding.review_status != ReviewStatus.pending_review
    ).limit(1)) is not None


def prepare_analysis(db: Session, doc: Document) -> None:
    """Validate and reset step status (called in the request, before the background run)."""
    if doc.status == DocumentStatus.analysing:
        raise AnalysisBlocked("Analysis is already running for this circular")
    if reviewed_findings(db, doc):
        raise AnalysisBlocked("Findings of this circular have already been reviewed by a compliance officer; "
                              "re-running the analysis would discard those decisions")
    if not doc.clauses:
        raise AnalysisBlocked("This circular has no clauses to analyse")
    for run in doc.pipeline_runs:
        if run.step in ANALYSIS_STEPS:
            run.status, run.message, run.started_at, run.finished_at = StepStatus.pending, "", None, None
    doc.status = DocumentStatus.analysing
    db.commit()


def _step(db: Session, doc: Document, step: PipelineStep) -> PipelineRun:
    run = db.scalar(select(PipelineRun).where(PipelineRun.document_id == doc.id, PipelineRun.step == step))
    if run is None:
        run = PipelineRun(document_id=doc.id, step=step)
        db.add(run)
    return run


def _run_step(db: Session, doc: Document, step: PipelineStep, work: Callable[[], str]) -> None:
    run = _step(db, doc, step)
    run.status, run.started_at, run.message = StepStatus.running, utcnow(), ""
    db.commit()
    message = work()
    run.status, run.finished_at, run.message = StepStatus.done, utcnow(), message
    db.commit()


def run_analysis(doc_id: int, today: date | None = None) -> None:
    """Background task entry point - uses its own DB session."""
    db = SessionLocal()
    try:
        _analyse(db, doc_id, today or date.today())
    finally:
        db.close()


def _analyse(db: Session, doc_id: int, today: date) -> None:
    doc = db.get(Document, doc_id)
    if doc is None:
        return
    state: dict = {}

    def do_extraction():
        state["extracted"] = extraction.extract(doc, today)
        return f"Extracted {len(state['extracted'].obligations)} obligations"

    def do_citations():
        with write_lock:  # creates OBL- codes: generate and commit while holding the lock
            s = extraction.store_obligations(db, doc, state["extracted"])
            db.commit()
        msg = f"{s['verified']}/{s['obligations']} citations verified"
        if s["corrected"]:
            msg += f", {s['corrected']} clause reference{'s' if s['corrected'] > 1 else ''} corrected"
        return msg

    def do_mapping():
        proposal = mapping.map_obligations(db, doc, today)          # AI call - outside the lock
        with write_lock:
            c = mapping.store_findings(db, doc, proposal, today)
            db.commit()
        return (f"{c['gap']} gap{'s' if c['gap'] != 1 else ''}, {c['partial']} partial, "
                f"{c['covered']} covered")

    def do_drafting():
        proposal = drafting.draft_actions(db, doc, today)           # AI call - outside the lock
        with write_lock:
            n = drafting.store_actions(db, doc, proposal, today)
            db.commit()
        return f"{n} action item{'s' if n != 1 else ''} drafted - sent to Review Queue"

    current = PipelineStep.extraction
    try:
        for current, work in [(PipelineStep.extraction, do_extraction),
                              (PipelineStep.citation_check, do_citations),
                              (PipelineStep.mapping, do_mapping),
                              (PipelineStep.drafting, do_drafting)]:
            _run_step(db, doc, current, work)
        doc.status = DocumentStatus.analysed
        db.commit()
    except Exception as e:  # noqa: BLE001 - every failure must be recorded, not lost in a background thread
        db.rollback()
        message = str(e) if isinstance(e, LLMError) else f"Unexpected error: {type(e).__name__}: {e}"
        log.exception("Analysis failed for document %s at step %s", doc_id, current)
        doc = db.get(Document, doc_id)
        run = _step(db, doc, current)
        run.status, run.finished_at, run.message = StepStatus.error, utcnow(), message[:500]
        doc.status = DocumentStatus.error
        audit.log(db, actor_type=ActorType.ai, actor_name="Pipeline", action="analysis_failed",
                  entity_type="document", entity_code=doc.code, after={"step": current}, comment=message)
        db.commit()


def recover_interrupted(db: Session) -> int:
    """On startup: a run that was 'analysing' when the server stopped can never finish."""
    stuck = db.scalars(select(Document).where(Document.status == DocumentStatus.analysing)).all()
    for doc in stuck:
        doc.status = DocumentStatus.error
        for run in doc.pipeline_runs:
            if run.status == StepStatus.running:
                run.status, run.message = StepStatus.error, "Interrupted by a server restart - run the analysis again"
    db.commit()
    return len(stuck)
