from datetime import date, datetime
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field


class CertificateUploadRequest(BaseModel):
    id: Optional[str] = None
    instrument_id: str
    filename: str
    raw_text: str


class CertificateConfirmRequest(BaseModel):
    instrument_id: str
    calibration_date: date
    result_status: str = Field(..., pattern="^(pass|fail)$")
    value_type: str = Field(..., pattern="^(error|correction)$")
    reported_value: float
    unit: str
    uncertainty_value: float = Field(..., ge=0)
    uncertainty_unit: str
    uncertainty_type: str = Field(..., pattern="^(expanded|standard)$")
    coverage_factor: float = Field(..., gt=0)
    applicable_conditions: str = Field(..., min_length=1)
    reference_value: Optional[float] = None


class CertificateResponse(BaseModel):
    id: str
    instrument_id: str
    filename: str
    raw_text: str
    calibration_date: Optional[date] = None
    result_status: Optional[str] = None
    value_type: Optional[str] = None
    reported_value: Optional[float] = None
    unit: Optional[str] = None
    uncertainty_value: Optional[float] = None
    uncertainty_unit: Optional[str] = None
    uncertainty_type: Optional[str] = None
    coverage_factor: Optional[float] = None
    applicable_conditions: Optional[str] = None
    reference_value: Optional[float] = None
    extracted_json: Optional[Dict[str, Any]] = None
    confirmed_by_human: bool
    confirmed_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class InvestigationCreateRequest(BaseModel):
    id: Optional[str] = None
    instrument_id: str
    certificate_id: str
    period_start: datetime
    period_end: datetime


class InvestigationResponse(BaseModel):
    id: str
    instrument_id: str
    certificate_id: str
    period_start: datetime
    period_end: datetime
    status: str
    current_step: str

    model_config = {"from_attributes": True}
