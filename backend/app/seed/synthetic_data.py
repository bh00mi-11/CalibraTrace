from datetime import date, datetime, timezone
from sqlalchemy.orm import Session

from app.models import (
    DailyVerification,
    Instrument,
    MeasurementRecord,
    ProductionBatch,
)


def seed_synthetic_data(db: Session) -> dict:
    """Populate reproducible synthetic manufacturing records if not already seeded."""
    if db.query(Instrument).filter_by(id="BAL-001").first():
        return {"seeded": False, "message": "Synthetic data already exists."}

    instrument = Instrument(
        id="BAL-001",
        name="Mettler Toledo Industrial Balance #1",
        model="IND570-6000G",
        serial_number="SN-IND570-88412",
        location="Packaging Line A",
        last_passed_calibration_date=date(2026, 11, 1),
    )
    db.add(instrument)

    batches = [
        ProductionBatch(
            id="BATCH-2026-101",
            product_id="PROD-500G",
            product_name="Protein Powder 500g Tub",
            min_weight_g=500.0,
            start_time=datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc),
            end_time=datetime(2026, 12, 1, 16, 0, tzinfo=timezone.utc),
        ),
        ProductionBatch(
            id="BATCH-2026-102",
            product_id="PROD-500G",
            product_name="Protein Powder 500g Tub",
            min_weight_g=500.0,
            start_time=datetime(2026, 12, 2, 8, 0, tzinfo=timezone.utc),
            end_time=datetime(2026, 12, 2, 16, 0, tzinfo=timezone.utc),
        ),
        ProductionBatch(
            id="BATCH-2026-103",
            product_id="PROD-500G",
            product_name="Protein Powder 500g Tub",
            min_weight_g=500.0,
            start_time=datetime(2026, 12, 3, 8, 0, tzinfo=timezone.utc),
            end_time=datetime(2026, 12, 3, 16, 0, tzinfo=timezone.utc),
        ),
    ]
    db.add_all(batches)

    # Day 1: pass, Day 2: missing (gap!), Day 3: fail (quality alert!)
    verifications = [
        DailyVerification(
            id="DV-001",
            instrument_id="BAL-001",
            check_date=date(2026, 12, 1),
            result="pass",
            notes="500.0 g check weight read 500.2 g (within +/-0.5 g)",
        ),
        DailyVerification(
            id="DV-003",
            instrument_id="BAL-001",
            check_date=date(2026, 12, 3),
            result="fail",
            notes="500.0 g check weight read 504.2 g; escalated for calibration",
        ),
    ]
    db.add_all(verifications)

    measurements = [
        # Normal, comfortably above threshold
        MeasurementRecord(
            id="MEAS-001",
            instrument_id="BAL-001",
            batch_id="BATCH-2026-101",
            timestamp=datetime(2026, 12, 1, 9, 15, tzinfo=timezone.utc),
            recorded_weight=512.0,
            unit="g",
            product_id="PROD-500G",
            min_weight_g=500.0,
        ),
        # Boundary - could flip if error=+4.0g, U=1.5g -> [497.5, 500.5]
        MeasurementRecord(
            id="MEAS-002",
            instrument_id="BAL-001",
            batch_id="BATCH-2026-101",
            timestamp=datetime(2026, 12, 1, 11, 30, tzinfo=timezone.utc),
            recorded_weight=503.0,
            unit="g",
            product_id="PROD-500G",
            min_weight_g=500.0,
        ),
        # Day 2 (missing daily verification) + unit in kg
        MeasurementRecord(
            id="MEAS-003",
            instrument_id="BAL-001",
            batch_id="BATCH-2026-102",
            timestamp=datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc),
            recorded_weight=0.503,
            unit="kg",
            product_id="PROD-500G",
            min_weight_g=500.0,
        ),
        # Day 2 + missing batch_id
        MeasurementRecord(
            id="MEAS-004",
            instrument_id="BAL-001",
            batch_id=None,
            timestamp=datetime(2026, 12, 2, 14, 45, tzinfo=timezone.utc),
            recorded_weight=506.0,
            unit="g",
            product_id="PROD-500G",
            min_weight_g=500.0,
        ),
        # Day 3 (documented failed daily verification) - numerically within_available_margin, but must still be escalated!
        MeasurementRecord(
            id="MEAS-005",
            instrument_id="BAL-001",
            batch_id="BATCH-2026-103",
            timestamp=datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc),
            recorded_weight=510.0,
            unit="g",
            product_id="PROD-500G",
            min_weight_g=500.0,
        ),
        # Day 3 + invalid unit
        MeasurementRecord(
            id="MEAS-006",
            instrument_id="BAL-001",
            batch_id="BATCH-2026-103",
            timestamp=datetime(2026, 12, 3, 10, 30, tzinfo=timezone.utc),
            recorded_weight=504.0,
            unit="pcs",
            product_id="PROD-500G",
            min_weight_g=500.0,
        ),
    ]
    db.add_all(measurements)
    db.commit()

    return {
        "seeded": True,
        "instruments": 1,
        "batches": len(batches),
        "daily_verifications": len(verifications),
        "measurements": len(measurements),
    }
