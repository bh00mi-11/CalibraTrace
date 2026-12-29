from typing import Any, Dict, Optional
from sqlalchemy.orm import Session

from app.agent.tools import (
    assess_measurement_tool,
    detect_evidence_gaps,
    draft_report,
    retrieve_daily_verifications,
    retrieve_measurements,
    trace_affected_batches,
)
from app.models import CalibrationCertificate, Investigation, InvestigationEvent


STEP_ORDER = [
    "RETRIEVING_EVIDENCE",
    "DETECTING_GAPS",
    "ASSESSING_MEASUREMENTS",
    "TRACING_BATCHES",
    "DRAFTING_REPORT",
    "AWAITING_HUMAN_REVIEW",
]


def _log_event(
    db: Session,
    investigation_id: str,
    step_name: str,
    event_type: str,
    details: Optional[Dict[str, Any]] = None,
) -> None:
    ev = InvestigationEvent(
        investigation_id=investigation_id,
        step_name=step_name,
        event_type=event_type,
        details=details or {},
    )
    db.add(ev)
    db.commit()


class InvestigationConflictError(Exception):
    """Raised when an investigation is already running concurrently."""


class InvestigationOrchestrator:
    """Persistent, tool-driven state machine for calibration impact investigations."""

    def interrupt(self, db: Session, investigation_id: str, reason: str = "User requested interruption") -> Investigation:
        inv = db.query(Investigation).filter_by(id=investigation_id).first()
        if not inv:
            raise ValueError(f"Investigation '{investigation_id}' not found.")
        inv.status = "interrupted"
        db.commit()
        _log_event(db, inv.id, inv.current_step, "interrupted", {"reason": reason})
        db.refresh(inv)
        return inv

    def resume(self, db: Session, investigation_id: str) -> Investigation:
        inv = db.query(Investigation).filter_by(id=investigation_id).first()
        if not inv:
            raise ValueError(f"Investigation '{investigation_id}' not found.")

        if inv.status == "running":
            raise InvestigationConflictError(f"Investigation '{investigation_id}' is already running.")

        # Idempotent: do not re-run if already awaiting review or completed
        if inv.status in ("awaiting_review", "completed"):
            return inv

        _log_event(db, inv.id, inv.current_step, "resumed", {"from_step": inv.current_step})
        return self.run(db, investigation_id)

    def run(
        self,
        db: Session,
        investigation_id: str,
        stop_after_assessments: Optional[int] = None,
    ) -> Investigation:
        inv = db.query(Investigation).filter_by(id=investigation_id).first()
        if not inv:
            raise ValueError(f"Investigation '{investigation_id}' not found.")

        if inv.status == "running":
            raise InvestigationConflictError(f"Investigation '{investigation_id}' is already running.")

        if inv.status in ("awaiting_review", "completed"):
            return inv

        cert = db.query(CalibrationCertificate).filter_by(id=inv.certificate_id).first()
        if not cert or not cert.confirmed_by_human:
            inv.status = "awaiting_confirmation"
            inv.current_step = "CERTIFICATE_PENDING_CONFIRMATION"
            db.commit()
            return inv

        inv.status = "running"
        db.commit()

        try:
            return self._execute_steps(db, inv, cert, stop_after_assessments)
        except Exception as exc:
            db.rollback()
            inv = db.query(Investigation).filter_by(id=investigation_id).first()
            if inv:
                inv.status = "failed"
                db.commit()
                _log_event(
                    db,
                    inv.id,
                    inv.current_step,
                    "tool_failed",
                    {"error": str(exc)},
                )
            raise

    def _execute_steps(
        self,
        db: Session,
        inv: Investigation,
        cert: CalibrationCertificate,
        stop_after_assessments: Optional[int] = None,
    ) -> Investigation:

        completed = list(inv.completed_steps or [])

        # Always-needed evidence queries (read-only)
        measurements = retrieve_measurements(db, inv)
        verifications = retrieve_daily_verifications(db, inv)
        verif_by_date = {v.check_date: v for v in verifications}

        # Step 1: RETRIEVING_EVIDENCE
        if inv.current_step == "RETRIEVING_EVIDENCE" and "RETRIEVING_EVIDENCE" not in completed:
            _log_event(
                db,
                inv.id,
                "RETRIEVING_EVIDENCE",
                "step_completed",
                {
                    "tool": "retrieve_measurements + retrieve_daily_verifications",
                    "measurement_count": len(measurements),
                    "verification_count": len(verifications),
                },
            )
            completed.append("RETRIEVING_EVIDENCE")
            inv.completed_steps = completed
            inv.current_step = "DETECTING_GAPS"
            db.commit()

        # Step 2: DETECTING_GAPS
        if inv.current_step == "DETECTING_GAPS" and "DETECTING_GAPS" not in completed:
            gaps = detect_evidence_gaps(measurements, verifications, inv.period_start, inv.period_end)
            inv.missing_evidence = gaps["missing_evidence"]
            inv.quality_alerts = gaps["quality_alerts"]
            completed.append("DETECTING_GAPS")
            inv.completed_steps = completed
            inv.current_step = "ASSESSING_MEASUREMENTS"
            db.commit()
            _log_event(
                db,
                inv.id,
                "DETECTING_GAPS",
                "step_completed",
                {
                    "tool": "detect_evidence_gaps",
                    "missing_evidence_count": len(gaps["missing_evidence"]),
                    "quality_alerts_count": len(gaps["quality_alerts"]),
                },
            )

        # Step 3: ASSESSING_MEASUREMENTS (per-measurement checkpointing)
        if inv.current_step == "ASSESSING_MEASUREMENTS" and "ASSESSING_MEASUREMENTS" not in completed:
            assessed_this_run = 0
            for m in measurements:
                res = assess_measurement_tool(db, inv, cert, m, verif_by_date)
                if res["status"] == "assessed":
                    assessed_this_run += 1
                    _log_event(
                        db,
                        inv.id,
                        "ASSESSING_MEASUREMENTS",
                        "measurement_assessed",
                        res,
                    )
                    if stop_after_assessments is not None and assessed_this_run >= stop_after_assessments:
                        inv.status = "interrupted"
                        db.commit()
                        _log_event(
                            db,
                            inv.id,
                            "ASSESSING_MEASUREMENTS",
                            "interrupted",
                            {"reason": f"Simulated interruption after {assessed_this_run} assessments"},
                        )
                        db.refresh(inv)
                        return inv

            completed.append("ASSESSING_MEASUREMENTS")
            inv.completed_steps = completed
            inv.current_step = "TRACING_BATCHES"
            db.commit()
            _log_event(
                db,
                inv.id,
                "ASSESSING_MEASUREMENTS",
                "step_completed",
                {"tool": "assess_measurement_tool", "total_measurements": len(measurements)},
            )

        # Step 4: TRACING_BATCHES
        batch_summary: Dict[str, Any] = {}
        if inv.current_step == "TRACING_BATCHES" and "TRACING_BATCHES" not in completed:
            batch_summary = trace_affected_batches(db, inv)
            completed.append("TRACING_BATCHES")
            inv.completed_steps = completed
            inv.current_step = "DRAFTING_REPORT"
            db.commit()
            _log_event(
                db,
                inv.id,
                "TRACING_BATCHES",
                "step_completed",
                {
                    "tool": "trace_affected_batches",
                    "affected_batches_count": len(batch_summary.get("affected_batches", [])),
                },
            )
        else:
            batch_summary = trace_affected_batches(db, inv)

        # Step 5: DRAFTING_REPORT
        if inv.current_step == "DRAFTING_REPORT" and "DRAFTING_REPORT" not in completed:
            report = draft_report(db, inv, batch_summary)
            completed.append("DRAFTING_REPORT")
            inv.completed_steps = completed
            inv.current_step = "AWAITING_HUMAN_REVIEW"
            inv.status = "awaiting_review"
            db.commit()
            _log_event(
                db,
                inv.id,
                "DRAFTING_REPORT",
                "step_completed",
                {"tool": "draft_report", "report_id": report.id, "version": report.version},
            )

        db.refresh(inv)
        return inv
