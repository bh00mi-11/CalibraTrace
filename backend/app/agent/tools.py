from datetime import timedelta
from typing import Any, Dict, List
from sqlalchemy.orm import Session

from app.engine.assessment import HISTORICAL_LIMITATION_DISCLOSURE, assess_measurement
from app.engine.units import SUPPORTED_MASS_UNITS
from app.models import (
    AssessmentResult,
    CalibrationCertificate,
    DailyVerification,
    Investigation,
    MeasurementRecord,
    ProductionBatch,
    Report,
)


def retrieve_measurements(db: Session, investigation: Investigation) -> List[MeasurementRecord]:
    """Retrieve all measurement records for the instrument within the investigation period."""
    return (
        db.query(MeasurementRecord)
        .filter(
            MeasurementRecord.instrument_id == investigation.instrument_id,
            MeasurementRecord.timestamp >= investigation.period_start,
            MeasurementRecord.timestamp <= investigation.period_end,
        )
        .order_by(MeasurementRecord.timestamp.asc(), MeasurementRecord.id.asc())
        .all()
    )


def retrieve_daily_verifications(db: Session, investigation: Investigation) -> List[DailyVerification]:
    """Retrieve daily verification records for the instrument within the investigation period."""
    start_date = investigation.period_start.date()
    end_date = investigation.period_end.date()
    return (
        db.query(DailyVerification)
        .filter(
            DailyVerification.instrument_id == investigation.instrument_id,
            DailyVerification.check_date >= start_date,
            DailyVerification.check_date <= end_date,
        )
        .order_by(DailyVerification.check_date.asc())
        .all()
    )


def detect_evidence_gaps(
    measurements: List[MeasurementRecord],
    verifications: List[DailyVerification],
    period_start,
    period_end,
) -> Dict[str, List[Dict[str, Any]]]:
    """
    Separate missing evidence (gaps) from documented quality alerts (failed daily checks).
    """
    missing_evidence: List[Dict[str, Any]] = []
    quality_alerts: List[Dict[str, Any]] = []

    verif_by_date = {v.check_date: v for v in verifications}

    # Check each calendar day in the investigation window
    cur_date = period_start.date()
    end_date = period_end.date()
    while cur_date <= end_date:
        dv = verif_by_date.get(cur_date)
        if dv is None:
            missing_evidence.append(
                {
                    "type": "missing_daily_verification",
                    "date": cur_date.isoformat(),
                    "detail": f"No daily verification record found for {cur_date.isoformat()}.",
                }
            )
        elif dv.result == "fail":
            quality_alerts.append(
                {
                    "type": "failed_daily_verification",
                    "date": cur_date.isoformat(),
                    "verification_id": dv.id,
                    "detail": dv.notes or f"Daily verification failed on {cur_date.isoformat()}.",
                }
            )
        cur_date += timedelta(days=1)

    for m in measurements:
        if m.batch_id is None:
            missing_evidence.append(
                {
                    "type": "missing_batch_id",
                    "measurement_id": m.id,
                    "detail": f"Measurement {m.id} has no associated production batch.",
                }
            )
        if m.unit is None or m.unit.strip().lower() not in SUPPORTED_MASS_UNITS:
            missing_evidence.append(
                {
                    "type": "unsupported_unit",
                    "measurement_id": m.id,
                    "unit": m.unit,
                    "detail": f"Measurement {m.id} has unsupported unit '{m.unit}'.",
                }
            )

    return {"missing_evidence": missing_evidence, "quality_alerts": quality_alerts}


def assess_measurement_tool(
    db: Session,
    investigation: Investigation,
    certificate: CalibrationCertificate,
    measurement: MeasurementRecord,
    verifications_by_date: Dict[Any, DailyVerification],
) -> Dict[str, Any]:
    """
    Idempotent per-measurement assessment tool.
    Skips if already committed; otherwise delegates to Module 2's deterministic engine and commits.
    """
    existing = (
        db.query(AssessmentResult)
        .filter_by(investigation_id=investigation.id, measurement_id=measurement.id)
        .first()
    )
    if existing is not None:
        return {"measurement_id": measurement.id, "status": "skipped_already_assessed", "verdict": existing.verdict}

    dv = verifications_by_date.get(measurement.timestamp.date())
    dv_status = dv.result if dv is not None else "missing"

    out = assess_measurement(
        recorded_weight=measurement.recorded_weight,
        measurement_unit=measurement.unit,
        min_weight_g=measurement.min_weight_g,
        confirmed_by_human=certificate.confirmed_by_human,
        value_type=certificate.value_type,
        reported_value=certificate.reported_value,
        certificate_unit=certificate.unit,
        uncertainty_value=certificate.uncertainty_value,
        uncertainty_unit=certificate.uncertainty_unit,
        uncertainty_type=certificate.uncertainty_type,
        coverage_factor=certificate.coverage_factor,
        applicable_conditions=certificate.applicable_conditions,
        daily_verification_status=dv_status,
        known_instrument_fault=False,
    )

    row = AssessmentResult(
        investigation_id=investigation.id,
        measurement_id=measurement.id,
        certificate_id=certificate.id,
        verdict=out.verdict,
        corrected_weight_g=out.corrected_weight_g,
        interval_low_g=out.interval_low_g,
        interval_high_g=out.interval_high_g,
        threshold_g=out.threshold_g,
        calculation_inputs=out.calculation_inputs,
        calculation_methodology=out.calculation_methodology,
        warnings=out.warnings,
        reasoning=out.reasoning,
    )
    db.add(row)
    db.commit()
    return {"measurement_id": measurement.id, "status": "assessed", "verdict": out.verdict}


def trace_affected_batches(db: Session, investigation: Investigation) -> Dict[str, Any]:
    """
    Trace affected production batches from actual assessment_results and measurement_records.
    Never invents a batch_id when missing.
    """
    results = (
        db.query(AssessmentResult)
        .filter_by(investigation_id=investigation.id)
        .all()
    )
    meas_ids = [r.measurement_id for r in results]
    measurements = {
        m.id: m
        for m in db.query(MeasurementRecord).filter(MeasurementRecord.id.in_(meas_ids)).all()
    } if meas_ids else {}

    batches_map: Dict[str, Dict[str, Any]] = {}
    unassigned_measurements: List[Dict[str, Any]] = []

    for r in results:
        m = measurements.get(r.measurement_id)
        if m is None:
            continue
        has_quality_alert = any("quality_alert:" in w for w in (r.warnings or []))
        flagged = r.verdict in ("could_flip", "not_enough_data") or has_quality_alert

        entry = {
            "measurement_id": m.id,
            "timestamp": m.timestamp.isoformat(),
            "recorded_weight": m.recorded_weight,
            "unit": m.unit,
            "verdict": r.verdict,
            "warnings": r.warnings,
        }

        if m.batch_id is None:
            if flagged:
                unassigned_measurements.append(entry)
            continue

        if m.batch_id not in batches_map:
            batch_obj = db.query(ProductionBatch).filter_by(id=m.batch_id).first()
            batches_map[m.batch_id] = {
                "batch_id": m.batch_id,
                "product_id": batch_obj.product_id if batch_obj else m.product_id,
                "product_name": batch_obj.product_name if batch_obj else "Unknown",
                "total_measurements": 0,
                "flagged_measurements": [],
                "verdict_counts": {"within_available_margin": 0, "could_flip": 0, "not_enough_data": 0},
            }

        b_info = batches_map[m.batch_id]
        b_info["total_measurements"] += 1
        b_info["verdict_counts"][r.verdict] = b_info["verdict_counts"].get(r.verdict, 0) + 1
        if flagged:
            b_info["flagged_measurements"].append(entry)

    affected_batches = [b for b in batches_map.values() if b["flagged_measurements"]]
    return {
        "affected_batches": affected_batches,
        "unassigned_flagged_measurements": unassigned_measurements,
        "total_batches_reviewed": len(batches_map),
    }


def draft_report(db: Session, investigation: Investigation, batch_summary: Dict[str, Any]) -> Report:
    """
    Generate an evidence-linked Markdown draft report for human quality-officer review.
    Idempotent: returns existing report if already drafted.
    """
    existing = (
        db.query(Report)
        .filter_by(investigation_id=investigation.id)
        .order_by(Report.version.desc())
        .first()
    )
    if existing is not None:
        return existing

    cert = db.query(CalibrationCertificate).filter_by(id=investigation.certificate_id).first()
    results = db.query(AssessmentResult).filter_by(investigation_id=investigation.id).all()

    counts = {"within_available_margin": 0, "could_flip": 0, "not_enough_data": 0}
    for r in results:
        counts[r.verdict] = counts.get(r.verdict, 0) + 1

    lines = [
        f"# CalibraTrace Draft Investigation Report: {investigation.id}",
        "",
        "> **AI-ASSISTED DRAFT — NOT A REGULATORY CERTIFICATION OR PRODUCT SAFETY APPROVAL.**",
        "> A qualified human quality officer must review and approve this assessment.",
        "",
        "## 1. Investigation & Instrument Details",
        f"- **Investigation ID:** {investigation.id}",
        f"- **Instrument ID:** {investigation.instrument_id}",
        f"- **Period:** {investigation.period_start.isoformat()} to {investigation.period_end.isoformat()}",
        f"- **Status:** {investigation.status}",
        "",
        "## 2. Confirmed Certificate Details",
        f"- **Certificate ID:** {cert.id if cert else 'N/A'}",
        f"- **Value Type / Reported:** {cert.value_type} = {cert.reported_value} {cert.unit}",
        f"- **Uncertainty:** {cert.uncertainty_value} {cert.uncertainty_unit} ({cert.uncertainty_type}, k={cert.coverage_factor})",
        f"- **Applicable Conditions:** {cert.applicable_conditions}",
        "",
        "## 3. Assessment Methodology & Limitations",
        f"- {HISTORICAL_LIMITATION_DISCLOSURE}",
        "",
        "## 4. Measurement-Level Summary",
        f"- **Total Records Reviewed:** {len(results)}",
        f"- **within_available_margin:** {counts['within_available_margin']}",
        f"- **could_flip:** {counts['could_flip']}",
        f"- **not_enough_data:** {counts['not_enough_data']}",
        "",
        "## 5. Batch Traceability",
        f"- **Potentially Affected Batches:** {len(batch_summary.get('affected_batches', []))}",
        f"- **Unassigned Flagged Measurements:** {len(batch_summary.get('unassigned_flagged_measurements', []))}",
        "",
        "## 6. Missing Evidence & Quality Alerts",
        f"- **Missing Evidence Gaps:** {len(investigation.missing_evidence or [])}",
        f"- **Quality Alerts:** {len(investigation.quality_alerts or [])}",
    ]

    report = Report(
        investigation_id=investigation.id,
        version=1,
        content_markdown="\n".join(lines),
        human_reviewed=False,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report
