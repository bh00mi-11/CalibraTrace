import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Tuple

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.engine.units import SUPPORTED_MASS_UNITS
from app.models import CalibrationCertificate, Instrument
from app.schemas import (
    CertificateConfirmRequest,
    CertificateResponse,
    CertificateUploadRequest,
)

router = APIRouter(prefix="/api/certificates", tags=["certificates"])


def _extract_controlled_certificate(raw_text: str) -> Tuple[Dict[str, Any], list[str]]:
    """
    Parse a controlled JSON or key:value text certificate.
    Never invents missing values; records source snippets alongside extracted fields.
    """
    text = raw_text.strip()
    if not text:
        raise ValueError("Certificate content is empty.")

    parsed: Dict[str, Any] = {}
    snippets: Dict[str, str] = {}

    if text.startswith("{"):
        try:
            data = json.loads(text)
            if not isinstance(data, dict):
                raise ValueError("JSON certificate must be an object.")
            for k, v in data.items():
                parsed[k] = v
                snippets[k] = f'"{k}": {json.dumps(v)}'
        except json.JSONDecodeError as exc:
            raise ValueError(f"Malformed JSON certificate: {exc}") from exc
    else:
        for line in text.splitlines():
            line_stripped = line.strip()
            if not line_stripped or line_stripped.startswith("#"):
                continue
            if ":" not in line_stripped:
                raise ValueError(f"Malformed line (expected 'key: value'): {line_stripped}")
            key, val = line_stripped.split(":", 1)
            k = key.strip().lower().replace(" ", "_")
            v = val.strip()
            if v != "":
                parsed[k] = v
                snippets[k] = line_stripped

    if not parsed:
        raise ValueError("No extractable fields found in certificate.")

    warnings: list[str] = []
    required_keys = [
        "calibration_date",
        "result_status",
        "value_type",
        "reported_value",
        "unit",
        "uncertainty_value",
        "uncertainty_unit",
        "uncertainty_type",
        "coverage_factor",
        "applicable_conditions",
    ]
    for rk in required_keys:
        if rk not in parsed or parsed[rk] in (None, ""):
            warnings.append(f"Missing extracted field: {rk}")

    return {"fields": parsed, "source_snippets": snippets, "extraction_warnings": warnings}, warnings


@router.get("", response_model=list[CertificateResponse])
def list_certificates(db: Session = Depends(get_db)):
    return db.query(CalibrationCertificate).order_by(CalibrationCertificate.id.asc()).all()


@router.post("/upload", response_model=CertificateResponse, status_code=status.HTTP_201_CREATED)
def upload_certificate(payload: CertificateUploadRequest, db: Session = Depends(get_db)):
    instrument = db.query(Instrument).filter_by(id=payload.instrument_id).first()
    if not instrument:
        raise HTTPException(status_code=404, detail=f"Instrument '{payload.instrument_id}' not found.")

    # Check duplicate by ID or identical (instrument_id, filename, raw_text)
    if payload.id and db.query(CalibrationCertificate).filter_by(id=payload.id).first():
        raise HTTPException(status_code=409, detail=f"Certificate ID '{payload.id}' already exists.")

    dup = (
        db.query(CalibrationCertificate)
        .filter_by(
            instrument_id=payload.instrument_id,
            filename=payload.filename,
            raw_text=payload.raw_text,
        )
        .first()
    )
    if dup:
        raise HTTPException(status_code=409, detail="Duplicate certificate upload detected.")

    try:
        extracted, _ = _extract_controlled_certificate(payload.raw_text)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    cert_id = payload.id or f"CERT-{uuid.uuid4().hex[:8].upper()}"
    cert = CalibrationCertificate(
        id=cert_id,
        instrument_id=payload.instrument_id,
        filename=payload.filename,
        raw_text=payload.raw_text,
        extracted_json=extracted,
        confirmed_by_human=False,
    )
    db.add(cert)
    db.commit()
    db.refresh(cert)
    return cert


@router.get("/{certificate_id}", response_model=CertificateResponse)
def get_certificate(certificate_id: str, db: Session = Depends(get_db)):
    cert = db.query(CalibrationCertificate).filter_by(id=certificate_id).first()
    if not cert:
        raise HTTPException(status_code=404, detail=f"Certificate '{certificate_id}' not found.")
    return cert


@router.post("/{certificate_id}/confirm", response_model=CertificateResponse)
def confirm_certificate(
    certificate_id: str,
    payload: CertificateConfirmRequest,
    db: Session = Depends(get_db),
):
    cert = db.query(CalibrationCertificate).filter_by(id=certificate_id).first()
    if not cert:
        raise HTTPException(status_code=404, detail=f"Certificate '{certificate_id}' not found.")

    instrument = db.query(Instrument).filter_by(id=payload.instrument_id).first()
    if not instrument:
        raise HTTPException(status_code=404, detail=f"Instrument '{payload.instrument_id}' not found.")

    if payload.unit.strip().lower() not in SUPPORTED_MASS_UNITS:
        raise HTTPException(status_code=422, detail=f"Unsupported unit '{payload.unit}'. Use g or kg.")
    if payload.uncertainty_unit.strip().lower() not in SUPPORTED_MASS_UNITS:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported uncertainty_unit '{payload.uncertainty_unit}'. Use g or kg.",
        )

    cert.instrument_id = payload.instrument_id
    cert.calibration_date = payload.calibration_date
    cert.result_status = payload.result_status
    cert.value_type = payload.value_type
    cert.reported_value = payload.reported_value
    cert.unit = payload.unit.strip().lower()
    cert.uncertainty_value = payload.uncertainty_value
    cert.uncertainty_unit = payload.uncertainty_unit.strip().lower()
    cert.uncertainty_type = payload.uncertainty_type
    cert.coverage_factor = payload.coverage_factor
    cert.applicable_conditions = payload.applicable_conditions.strip()
    cert.reference_value = payload.reference_value
    cert.confirmed_by_human = True
    cert.confirmed_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(cert)
    return cert
