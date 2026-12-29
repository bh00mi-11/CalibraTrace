import json
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.seed.synthetic_data import seed_synthetic_data


@pytest.fixture()
def client():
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
        yield c

    app.dependency_overrides.clear()


VALID_CERT_JSON = json.dumps(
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


def _valid_confirm_payload(**overrides):
    data = {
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
    }
    data.update(overrides)
    return data


def test_upload_valid_certificate_and_confirm_unlocks_investigation(client):
    up = client.post(
        "/api/certificates/upload",
        json={
            "id": "CERT-100",
            "instrument_id": "BAL-001",
            "filename": "cert_100.json",
            "raw_text": VALID_CERT_JSON,
        },
    )
    assert up.status_code == 201
    body = up.json()
    assert body["confirmed_by_human"] is False
    assert body["raw_text"] == VALID_CERT_JSON
    assert body["extracted_json"]["fields"]["reported_value"] == 4.0
    assert body["extracted_json"]["extraction_warnings"] == []

    # Blocked before confirmation
    blocked = client.post(
        "/api/investigations",
        json={
            "instrument_id": "BAL-001",
            "certificate_id": "CERT-100",
            "period_start": "2026-12-01T00:00:00Z",
            "period_end": "2026-12-03T23:59:59Z",
        },
    )
    assert blocked.status_code == 400
    assert "confirmed" in blocked.json()["detail"].lower()

    # Confirm certificate
    conf = client.post("/api/certificates/CERT-100/confirm", json=_valid_confirm_payload())
    assert conf.status_code == 200
    assert conf.json()["confirmed_by_human"] is True
    assert conf.json()["confirmed_at"] is not None

    # Investigation creation now succeeds
    created = client.post(
        "/api/investigations",
        json={
            "instrument_id": "BAL-001",
            "certificate_id": "CERT-100",
            "period_start": "2026-12-01T00:00:00Z",
            "period_end": "2026-12-03T23:59:59Z",
        },
    )
    assert created.status_code == 201
    assert created.json()["current_step"] == "RETRIEVING_EVIDENCE"


def test_upload_with_missing_fields_flags_warnings_without_inventing(client):
    partial_text = "calibration_date: 2026-12-03\nreported_value: 4.0\nunit: g"
    up = client.post(
        "/api/certificates/upload",
        json={
            "id": "CERT-PARTIAL",
            "instrument_id": "BAL-001",
            "filename": "partial.txt",
            "raw_text": partial_text,
        },
    )
    assert up.status_code == 201
    warnings = up.json()["extracted_json"]["extraction_warnings"]
    assert any("uncertainty_value" in w for w in warnings)
    assert up.json()["uncertainty_value"] is None


def test_duplicate_upload_rejected(client):
    payload = {
        "instrument_id": "BAL-001",
        "filename": "dup.json",
        "raw_text": VALID_CERT_JSON,
    }
    r1 = client.post("/api/certificates/upload", json=payload)
    assert r1.status_code == 201
    r2 = client.post("/api/certificates/upload", json=payload)
    assert r2.status_code == 409


@pytest.mark.parametrize("bad_raw", ["", "   ", "{bad json", "line without colon"])
def test_malformed_certificate_rejected(client, bad_raw):
    r = client.post(
        "/api/certificates/upload",
        json={
            "instrument_id": "BAL-001",
            "filename": "bad.txt",
            "raw_text": bad_raw,
        },
    )
    assert r.status_code == 422


def test_confirm_validation_errors(client):
    up = client.post(
        "/api/certificates/upload",
        json={
            "id": "CERT-VAL",
            "instrument_id": "BAL-001",
            "filename": "val.json",
            "raw_text": VALID_CERT_JSON,
        },
    )
    assert up.status_code == 201

    # Invalid unit
    r_unit = client.post("/api/certificates/CERT-VAL/confirm", json=_valid_confirm_payload(unit="pcs"))
    assert r_unit.status_code == 422

    # Unsupported uncertainty type
    r_utype = client.post(
        "/api/certificates/CERT-VAL/confirm",
        json=_valid_confirm_payload(uncertainty_type="guess"),
    )
    assert r_utype.status_code == 422

    # Invalid coverage factor (<= 0)
    r_k = client.post(
        "/api/certificates/CERT-VAL/confirm",
        json=_valid_confirm_payload(coverage_factor=0),
    )
    assert r_k.status_code == 422
