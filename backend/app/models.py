from datetime import datetime, date, timezone
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Instrument(Base):
    __tablename__ = "instruments"

    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    model = Column(String, nullable=False)
    serial_number = Column(String, nullable=False, unique=True)
    location = Column(String, nullable=False)
    last_passed_calibration_date = Column(Date, nullable=True)

    certificates = relationship("CalibrationCertificate", back_populates="instrument")
    measurements = relationship("MeasurementRecord", back_populates="instrument")
    daily_verifications = relationship("DailyVerification", back_populates="instrument")
    investigations = relationship("Investigation", back_populates="instrument")


class CalibrationCertificate(Base):
    __tablename__ = "calibration_certificates"

    id = Column(String, primary_key=True)
    instrument_id = Column(String, ForeignKey("instruments.id"), nullable=False)
    filename = Column(String, nullable=False)
    raw_text = Column(Text, nullable=False)
    calibration_date = Column(Date, nullable=True)
    result_status = Column(String, nullable=True)  # "pass" | "fail"
    value_type = Column(String, nullable=True)     # "error" | "correction"
    reported_value = Column(Float, nullable=True)
    uncertainty_value = Column(Float, nullable=True)
    uncertainty_unit = Column(String, nullable=True)
    coverage_factor = Column(Float, nullable=True)
    uncertainty_type = Column(String, nullable=True)  # "expanded" | "standard" | unsupported
    applicable_conditions = Column(Text, nullable=True)
    unit = Column(String, nullable=True)
    reference_value = Column(Float, nullable=True)
    extracted_json = Column(JSON, nullable=True)
    confirmed_by_human = Column(Boolean, default=False, nullable=False)
    confirmed_at = Column(DateTime, nullable=True)

    instrument = relationship("Instrument", back_populates="certificates")
    investigations = relationship("Investigation", back_populates="certificate")
    assessment_results = relationship("AssessmentResult", back_populates="certificate")


class ProductionBatch(Base):
    __tablename__ = "production_batches"

    id = Column(String, primary_key=True)
    product_id = Column(String, nullable=False)
    product_name = Column(String, nullable=False)
    min_weight_g = Column(Float, nullable=False)
    start_time = Column(DateTime, nullable=False)
    end_time = Column(DateTime, nullable=False)

    measurements = relationship("MeasurementRecord", back_populates="batch")


class MeasurementRecord(Base):
    __tablename__ = "measurement_records"

    id = Column(String, primary_key=True)
    instrument_id = Column(String, ForeignKey("instruments.id"), nullable=False)
    batch_id = Column(String, ForeignKey("production_batches.id"), nullable=True)
    timestamp = Column(DateTime, nullable=False)
    recorded_weight = Column(Float, nullable=False)
    unit = Column(String, nullable=False)
    product_id = Column(String, nullable=False)
    min_weight_g = Column(Float, nullable=True)

    instrument = relationship("Instrument", back_populates="measurements")
    batch = relationship("ProductionBatch", back_populates="measurements")
    assessment_results = relationship("AssessmentResult", back_populates="measurement")


class DailyVerification(Base):
    __tablename__ = "daily_verifications"
    __table_args__ = (
        UniqueConstraint("instrument_id", "check_date", name="uq_instrument_check_date"),
    )

    id = Column(String, primary_key=True)
    instrument_id = Column(String, ForeignKey("instruments.id"), nullable=False)
    check_date = Column(Date, nullable=False)
    result = Column(String, nullable=False)  # "pass" | "fail"
    notes = Column(Text, nullable=True)

    instrument = relationship("Instrument", back_populates="daily_verifications")


class Investigation(Base):
    __tablename__ = "investigations"

    id = Column(String, primary_key=True)
    instrument_id = Column(String, ForeignKey("instruments.id"), nullable=False)
    certificate_id = Column(String, ForeignKey("calibration_certificates.id"), nullable=False)
    period_start = Column(DateTime, nullable=False)
    period_end = Column(DateTime, nullable=False)
    status = Column(String, default="created", nullable=False)
    current_step = Column(String, default="CERTIFICATE_PENDING_CONFIRMATION", nullable=False)
    completed_steps = Column(JSON, default=list, nullable=False)
    missing_evidence = Column(JSON, default=list, nullable=False)
    quality_alerts = Column(JSON, default=list, nullable=False)
    unresolved_questions = Column(JSON, default=list, nullable=False)
    created_at = Column(DateTime, default=_utcnow, nullable=False)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)

    instrument = relationship("Instrument", back_populates="investigations")
    certificate = relationship("CalibrationCertificate", back_populates="investigations")
    assessment_results = relationship("AssessmentResult", back_populates="investigation")
    events = relationship("InvestigationEvent", back_populates="investigation")
    reports = relationship("Report", back_populates="investigation")


class AssessmentResult(Base):
    __tablename__ = "assessment_results"
    __table_args__ = (
        UniqueConstraint("investigation_id", "measurement_id", name="uq_investigation_measurement"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    investigation_id = Column(String, ForeignKey("investigations.id"), nullable=False)
    measurement_id = Column(String, ForeignKey("measurement_records.id"), nullable=False)
    certificate_id = Column(String, ForeignKey("calibration_certificates.id"), nullable=False)
    verdict = Column(String, nullable=False)  # within_available_margin | could_flip | not_enough_data
    corrected_weight_g = Column(Float, nullable=True)
    interval_low_g = Column(Float, nullable=True)
    interval_high_g = Column(Float, nullable=True)
    threshold_g = Column(Float, nullable=True)
    calculation_inputs = Column(JSON, nullable=False)
    calculation_methodology = Column(Text, nullable=False)
    warnings = Column(JSON, default=list, nullable=False)
    reasoning = Column(Text, nullable=False)

    investigation = relationship("Investigation", back_populates="assessment_results")
    measurement = relationship("MeasurementRecord", back_populates="assessment_results")
    certificate = relationship("CalibrationCertificate", back_populates="assessment_results")


class InvestigationEvent(Base):
    __tablename__ = "investigation_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    investigation_id = Column(String, ForeignKey("investigations.id"), nullable=False)
    step_name = Column(String, nullable=False)
    event_type = Column(String, nullable=False)
    details = Column(JSON, default=dict, nullable=False)
    created_at = Column(DateTime, default=_utcnow, nullable=False)

    investigation = relationship("Investigation", back_populates="events")


class Report(Base):
    __tablename__ = "reports"

    id = Column(Integer, primary_key=True, autoincrement=True)
    investigation_id = Column(String, ForeignKey("investigations.id"), nullable=False)
    version = Column(Integer, default=1, nullable=False)
    content_markdown = Column(Text, nullable=False)
    human_reviewed = Column(Boolean, default=False, nullable=False)
    reviewer_notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_utcnow, nullable=False)

    investigation = relationship("Investigation", back_populates="reports")
