import json
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import AssessmentResult, Investigation
from app.seed.synthetic_data import seed_synthetic_data


@pytest.fixture()
def db_and_client():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _set_fk(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def _override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    with TestingSession() as db:
        seed_synthetic_data(db)

    with TestClient(app) as c:
        yield TestingSession, c

    app.dependency_overrides.clear()


def _create_confirmed_cert_and_inv(client: TestClient, inv_id: str = "INV-ORCH-1"):
    cert_json = json.dumps(
        {
            "calibration_date": "2026-12-03",
            "result_status": "fail",
            "value_type": "error",
            "reported_value": 4.0,
            "unit": "g",
            "uncertainty_value": 1.5,
            "uncertainty_unit": "g",
            "uncertainty_type": "expanded",
            "coverage_factor": 2.0,
            "applicable_conditions": "18-24 C, 0-6000 g range",
        }
    )
    up = client.post(
        "/api/certificates/upload",
        json={
            "id": f"CERT-{inv_id}",
            "instrument_id": "BAL-001",
            "filename": "cert.json",
            "raw_text": cert_json,
        },
    )
    assert up.status_code == 201

    conf = client.post(
        f"/api/certificates/CERT-{inv_id}/confirm",
        json={
            "instrument_id": "BAL-001",
            "calibration_date": "2026-12-03",
            "result_status": "fail",
            "value_type": "error",
            "reported_value": 4.0,
            "unit": "g",
            "uncertainty_value": 1.5,
            "uncertainty_unit": "g",
            "uncertainty_type": "expanded",
            "coverage_factor": 2.0,
            "applicable_conditions": "18-24 C, 0-6000 g range",
        },
    )
    assert conf.status_code == 200

    inv = client.post(
        "/api/investigations",
        json={
            "id": inv_id,
            "instrument_id": "BAL-001",
            "certificate_id": f"CERT-{inv_id}",
            "period_start": "2026-12-01T00:00:00Z",
            "period_end": "2026-12-03T23:59:59Z",
        },
    )
    assert inv.status_code == 201
    return inv.json()


def test_complete_investigation_execution_and_traceability(db_and_client):
    _, client = db_and_client
    _create_confirmed_cert_and_inv(client, "INV-FULL")

    run_resp = client.post("/api/investigations/INV-FULL/run")
    assert run_resp.status_code == 200
    assert run_resp.json()["status"] == "awaiting_review"
    assert run_resp.json()["current_step"] == "AWAITING_HUMAN_REVIEW"

    details = client.get("/api/investigations/INV-FULL").json()
    assert details["completed_steps"] == [
        "CERTIFICATE_CONFIRMED",
        "RETRIEVING_EVIDENCE",
        "DETECTING_GAPS",
        "ASSESSING_MEASUREMENTS",
        "TRACING_BATCHES",
        "DRAFTING_REPORT",
    ]
    # Missing daily verification (2026-12-02), missing batch_id (MEAS-004), unsupported unit (MEAS-006)
    assert len(details["missing_evidence"]) >= 3
    # Documented failed daily verification (2026-12-03)
    assert len(details["quality_alerts"]) == 1
    assert len(details["assessment_results"]) == 6

    # Batch traceability
    batches = client.get("/api/investigations/INV-FULL/batches").json()
    affected_ids = {b["batch_id"] for b in batches["affected_batches"]}
    assert "BATCH-2026-101" in affected_ids
    assert "BATCH-2026-102" in affected_ids
    assert "BATCH-2026-103" in affected_ids

    # Report & human review
    rep = client.get("/api/investigations/INV-FULL/report").json()
    assert rep["human_reviewed"] is False
    assert "NOT A REGULATORY CERTIFICATION" in rep["content_markdown"]

    rev = client.post(
        "/api/investigations/INV-FULL/review",
        json={"reviewer_notes": "Reviewed and escalated BATCH-2026-103.", "approve_draft": True},
    )
    assert rev.status_code == 200
    assert rev.json()["status"] == "completed"
    assert rev.json()["human_reviewed"] is True


def test_interrupt_mid_assessment_and_resume_idempotently(db_and_client):
    SessionLocal, client = db_and_client
    _create_confirmed_cert_and_inv(client, "INV-INT")

    # Simulate interruption after 2 of 6 measurements
    r1 = client.post("/api/investigations/INV-INT/run?stop_after_assessments=2")
    assert r1.status_code == 200
    assert r1.json()["status"] == "interrupted"
    assert r1.json()["current_step"] == "ASSESSING_MEASUREMENTS"

    # Verify exactly 2 assessments are committed in DB
    with SessionLocal() as db:
        count_mid = db.query(AssessmentResult).filter_by(investigation_id="INV-INT").count()
        assert count_mid == 2

    # Resume (simulating fresh session/restart)
    r2 = client.post("/api/investigations/INV-INT/resume")
    assert r2.status_code == 200
    assert r2.json()["status"] == "awaiting_review"
    assert r2.json()["current_step"] == "AWAITING_HUMAN_REVIEW"

    # Verify all 6 assessments exist with NO duplicates
    with SessionLocal() as db:
        count_final = db.query(AssessmentResult).filter_by(investigation_id="INV-INT").count()
        assert count_final == 6

    # Duplicate resume request must be idempotent
    r3 = client.post("/api/investigations/INV-INT/resume")
    assert r3.status_code == 200
    assert r3.json()["status"] == "awaiting_review"
    with SessionLocal() as db:
        assert db.query(AssessmentResult).filter_by(investigation_id="INV-INT").count() == 6


def test_tool_failure_persists_recoverable_state_and_resumes(db_and_client, monkeypatch):
    SessionLocal, client = db_and_client
    _create_confirmed_cert_and_inv(client, "INV-FAIL")

    import app.agent.orchestrator as orch_mod

    orig_assess = orch_mod.assess_measurement_tool
    call_count = {"n": 0}

    def _flaky_assess(db, inv, cert, m, verif_by_date):
        call_count["n"] += 1
        if call_count["n"] == 3:
            raise RuntimeError("Simulated database/tool failure on 3rd measurement")
        return orig_assess(db, inv, cert, m, verif_by_date)

    monkeypatch.setattr(orch_mod, "assess_measurement_tool", _flaky_assess)

    with pytest.raises(RuntimeError, match="Simulated database/tool failure"):
        client.post("/api/investigations/INV-FAIL/run")

    # Verify failed state + 2 preserved assessments + tool_failed event
    with SessionLocal() as db:
        inv = db.query(Investigation).filter_by(id="INV-FAIL").first()
        assert inv.status == "failed"
        assert inv.current_step == "ASSESSING_MEASUREMENTS"
        assert db.query(AssessmentResult).filter_by(investigation_id="INV-FAIL").count() == 2

    # Restore real tool and resume
    monkeypatch.setattr(orch_mod, "assess_measurement_tool", orig_assess)
    res = client.post("/api/investigations/INV-FAIL/resume")
    assert res.status_code == 200
    assert res.json()["status"] == "awaiting_review"

    with SessionLocal() as db:
        assert db.query(AssessmentResult).filter_by(investigation_id="INV-FAIL").count() == 6


def test_concurrent_run_or_resume_rejected_with_409(db_and_client):
    SessionLocal, client = db_and_client
    _create_confirmed_cert_and_inv(client, "INV-CONC")

    with SessionLocal() as db:
        inv = db.query(Investigation).filter_by(id="INV-CONC").first()
        inv.status = "running"
        db.commit()

    r_run = client.post("/api/investigations/INV-CONC/run")
    assert r_run.status_code == 409

    r_res = client.post("/api/investigations/INV-CONC/resume")
    assert r_res.status_code == 409
