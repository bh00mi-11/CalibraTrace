import uuid
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.agent.orchestrator import InvestigationConflictError, InvestigationOrchestrator
from app.agent.tools import trace_affected_batches
from app.database import get_db
from app.models import (
    AssessmentResult,
    CalibrationCertificate,
    Instrument,
    Investigation,
    InvestigationEvent,
    Report,
)
from app.schemas import InvestigationCreateRequest, InvestigationResponse

router = APIRouter(prefix="/api/investigations", tags=["investigations"])
orchestrator = InvestigationOrchestrator()


class ReviewRequest(BaseModel):
    reviewer_notes: str = ""
    approve_draft: bool = True


@router.get("")
def list_investigations(db: Session = Depends(get_db)):
    invs = db.query(Investigation).order_by(Investigation.created_at.desc()).all()
    return [
        {
            "id": inv.id,
            "instrument_id": inv.instrument_id,
            "certificate_id": inv.certificate_id,
            "period_start": inv.period_start,
            "period_end": inv.period_end,
            "status": inv.status,
            "current_step": inv.current_step,
            "completed_steps": inv.completed_steps or [],
            "missing_evidence_count": len(inv.missing_evidence or []),
            "quality_alerts_count": len(inv.quality_alerts or []),
            "created_at": inv.created_at,
        }
        for inv in invs
    ]


@router.post("", response_model=InvestigationResponse, status_code=status.HTTP_201_CREATED)
def create_investigation(payload: InvestigationCreateRequest, db: Session = Depends(get_db)):
    instrument = db.query(Instrument).filter_by(id=payload.instrument_id).first()
    if not instrument:
        raise HTTPException(status_code=404, detail=f"Instrument '{payload.instrument_id}' not found.")

    cert = db.query(CalibrationCertificate).filter_by(id=payload.certificate_id).first()
    if not cert:
        raise HTTPException(status_code=404, detail=f"Certificate '{payload.certificate_id}' not found.")

    if cert.instrument_id != payload.instrument_id:
        raise HTTPException(
            status_code=400,
            detail=f"Certificate '{cert.id}' belongs to instrument '{cert.instrument_id}', not '{payload.instrument_id}'.",
        )

    if not cert.confirmed_by_human:
        raise HTTPException(
            status_code=400,
            detail="Investigation blocked: calibration certificate must be confirmed by a human before starting.",
        )

    if payload.period_end <= payload.period_start:
        raise HTTPException(status_code=400, detail="period_end must be after period_start.")

    inv_id = payload.id or f"INV-{uuid.uuid4().hex[:8].upper()}"
    inv = Investigation(
        id=inv_id,
        instrument_id=payload.instrument_id,
        certificate_id=payload.certificate_id,
        period_start=payload.period_start,
        period_end=payload.period_end,
        status="created",
        current_step="RETRIEVING_EVIDENCE",
        completed_steps=["CERTIFICATE_CONFIRMED"],
    )
    db.add(inv)
    db.commit()
    db.refresh(inv)
    return inv


@router.post("/{investigation_id}/run", response_model=InvestigationResponse)
def run_investigation(
    investigation_id: str,
    stop_after_assessments: Optional[int] = Query(default=None, ge=1),
    db: Session = Depends(get_db),
):
    try:
        return orchestrator.run(db, investigation_id, stop_after_assessments=stop_after_assessments)
    except InvestigationConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{investigation_id}/interrupt", response_model=InvestigationResponse)
def interrupt_investigation(investigation_id: str, reason: str = "User requested interruption", db: Session = Depends(get_db)):
    try:
        return orchestrator.interrupt(db, investigation_id, reason=reason)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{investigation_id}/resume", response_model=InvestigationResponse)
def resume_investigation(investigation_id: str, db: Session = Depends(get_db)):
    try:
        return orchestrator.resume(db, investigation_id)
    except InvestigationConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{investigation_id}")
def get_investigation(investigation_id: str, db: Session = Depends(get_db)):
    inv = db.query(Investigation).filter_by(id=investigation_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail=f"Investigation '{investigation_id}' not found.")

    results = db.query(AssessmentResult).filter_by(investigation_id=inv.id).all()
    events = (
        db.query(InvestigationEvent)
        .filter_by(investigation_id=inv.id)
        .order_by(InvestigationEvent.id.asc())
        .all()
    )
    return {
        "id": inv.id,
        "instrument_id": inv.instrument_id,
        "certificate_id": inv.certificate_id,
        "period_start": inv.period_start,
        "period_end": inv.period_end,
        "status": inv.status,
        "current_step": inv.current_step,
        "completed_steps": inv.completed_steps,
        "missing_evidence": inv.missing_evidence,
        "quality_alerts": inv.quality_alerts,
        "assessment_results": [
            {
                "measurement_id": r.measurement_id,
                "verdict": r.verdict,
                "corrected_weight_g": r.corrected_weight_g,
                "interval_low_g": r.interval_low_g,
                "interval_high_g": r.interval_high_g,
                "threshold_g": r.threshold_g,
                "warnings": r.warnings,
                "reasoning": r.reasoning,
            }
            for r in results
        ],
        "events": [
            {
                "id": e.id,
                "step_name": e.step_name,
                "event_type": e.event_type,
                "details": e.details,
                "created_at": e.created_at,
            }
            for e in events
        ],
    }


@router.get("/{investigation_id}/batches")
def get_investigation_batches(investigation_id: str, db: Session = Depends(get_db)):
    inv = db.query(Investigation).filter_by(id=investigation_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail=f"Investigation '{investigation_id}' not found.")
    return trace_affected_batches(db, inv)


@router.get("/{investigation_id}/report")
def get_investigation_report(investigation_id: str, db: Session = Depends(get_db)):
    report = (
        db.query(Report)
        .filter_by(investigation_id=investigation_id)
        .order_by(Report.version.desc())
        .first()
    )
    if not report:
        raise HTTPException(status_code=404, detail="Report not yet generated for this investigation.")
    return {
        "id": report.id,
        "investigation_id": report.investigation_id,
        "version": report.version,
        "content_markdown": report.content_markdown,
        "human_reviewed": report.human_reviewed,
        "reviewer_notes": report.reviewer_notes,
        "created_at": report.created_at,
    }


@router.post("/{investigation_id}/review")
def review_investigation_report(investigation_id: str, payload: ReviewRequest, db: Session = Depends(get_db)):
    inv = db.query(Investigation).filter_by(id=investigation_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail=f"Investigation '{investigation_id}' not found.")
    report = (
        db.query(Report)
        .filter_by(investigation_id=investigation_id)
        .order_by(Report.version.desc())
        .first()
    )
    if not report:
        raise HTTPException(status_code=404, detail="Report not found.")

    report.human_reviewed = True
    report.reviewer_notes = payload.reviewer_notes
    if payload.approve_draft:
        inv.status = "completed"
        inv.current_step = "COMPLETED"
    db.commit()
    return {"status": inv.status, "human_reviewed": report.human_reviewed, "reviewer_notes": report.reviewer_notes}
