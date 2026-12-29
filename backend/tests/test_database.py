from datetime import date, datetime, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.main import app
from app.models import (
    AssessmentResult,
    CalibrationCertificate,
    DailyVerification,
    Instrument,
    Investigation,
    MeasurementRecord,
)
from app.seed.synthetic_data import seed_synthetic_data


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _set_fk(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()


def test_health_endpoint():
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_seed_synthetic_data_is_reproducible_and_idempotent(db_session):
    first = seed_synthetic_data(db_session)
    assert first["seeded"] is True
    assert first["measurements"] == 6

    second = seed_synthetic_data(db_session)
    assert second["seeded"] is False
    assert db_session.query(MeasurementRecord).count() == 6


def test_unique_assessment_per_investigation_measurement(db_session):
    seed_synthetic_data(db_session)
    cert = CalibrationCertificate(
        id="CERT-001",
        instrument_id="BAL-001",
        filename="cert_001.txt",
        raw_text="Error: +4.0 g, U: 1.5 g (k=2, expanded)",
        calibration_date=date(2026, 12, 3),
        result_status="fail",
        value_type="error",
        reported_value=4.0,
        uncertainty_value=1.5,
        uncertainty_unit="g",
        coverage_factor=2.0,
        uncertainty_type="expanded",
        unit="g",
        confirmed_by_human=True,
    )
    inv = Investigation(
        id="INV-001",
        instrument_id="BAL-001",
        certificate_id="CERT-001",
        period_start=datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc),
        period_end=datetime(2026, 12, 3, 23, 59, tzinfo=timezone.utc),
    )
    db_session.add_all([cert, inv])
    db_session.commit()

    r1 = AssessmentResult(
        investigation_id="INV-001",
        measurement_id="MEAS-001",
        certificate_id="CERT-001",
        verdict="within_available_margin",
        corrected_weight_g=508.0,
        interval_low_g=506.5,
        interval_high_g=509.5,
        threshold_g=500.0,
        calculation_inputs={"error_g": 4.0},
        calculation_methodology="screening_heuristic_v1",
        warnings=[],
        reasoning="Lower bound 506.5 >= 500.0",
    )
    db_session.add(r1)
    db_session.commit()

    r2 = AssessmentResult(
        investigation_id="INV-001",
        measurement_id="MEAS-001",
        certificate_id="CERT-001",
        verdict="within_available_margin",
        calculation_inputs={"error_g": 4.0},
        calculation_methodology="screening_heuristic_v1",
        warnings=[],
        reasoning="Duplicate should fail",
    )
    db_session.add(r2)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_foreign_key_constraint_enforced(db_session):
    bad_meas = MeasurementRecord(
        id="MEAS-BAD",
        instrument_id="NON-EXISTENT",
        timestamp=datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc),
        recorded_weight=500.0,
        unit="g",
        product_id="PROD-500G",
    )
    db_session.add(bad_meas)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
