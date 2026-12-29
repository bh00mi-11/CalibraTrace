from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.engine.units import normalize_to_grams

METHODOLOGY_VERSION = "screening_heuristic_v1"
HISTORICAL_LIMITATION_DISCLOSURE = (
    "SCREENING HEURISTIC ONLY: Applying a later calibration result to historical "
    "measurements does not establish the actual historical instrument error at the time "
    "of measurement, nor does the screening interval represent a guaranteed true-value range. "
    "Verdicts are screening classifications, not safety or product-release decisions."
)


@dataclass
class AssessmentOutput:
    verdict: str  # "within_available_margin" | "could_flip" | "not_enough_data"
    corrected_weight_g: Optional[float]
    interval_low_g: Optional[float]
    interval_high_g: Optional[float]
    threshold_g: Optional[float]
    calculation_inputs: Dict[str, Any]
    calculation_methodology: str
    warnings: List[str] = field(default_factory=list)
    quality_alerts: List[str] = field(default_factory=list)
    reasoning: str = ""


def assess_measurement(
    *,
    recorded_weight: Optional[float],
    measurement_unit: Optional[str],
    min_weight_g: Optional[float],
    confirmed_by_human: bool,
    value_type: Optional[str],
    reported_value: Optional[float],
    certificate_unit: Optional[str],
    uncertainty_value: Optional[float],
    uncertainty_unit: Optional[str],
    uncertainty_type: Optional[str],
    coverage_factor: Optional[float],
    applicable_conditions: Optional[str] = None,
    daily_verification_status: Optional[str] = None,  # "pass" | "fail" | "missing" | None
    known_instrument_fault: bool = False,
) -> AssessmentOutput:
    """Deterministically assess a single measurement against a confirmed calibration certificate."""
    warnings: List[str] = []
    quality_alerts: List[str] = []

    # Quality alerts & daily verification gaps are tracked independently of numeric verdicts.
    if daily_verification_status == "missing":
        warnings.append("evidence_gap: Missing daily verification record for measurement date; requires review.")
    elif daily_verification_status == "fail":
        alert = "quality_alert: Documented failed daily verification on measurement date; mandatory escalation."
        quality_alerts.append(alert)
        warnings.append(alert)

    if known_instrument_fault:
        alert = "quality_alert: Known instrument fault documented; mandatory escalation."
        quality_alerts.append(alert)
        warnings.append(alert)

    calc_inputs: Dict[str, Any] = {
        "recorded_weight": recorded_weight,
        "measurement_unit": measurement_unit,
        "min_weight_g": min_weight_g,
        "confirmed_by_human": confirmed_by_human,
        "value_type": value_type,
        "reported_value": reported_value,
        "certificate_unit": certificate_unit,
        "uncertainty_value": uncertainty_value,
        "uncertainty_unit": uncertainty_unit,
        "uncertainty_type": uncertainty_type,
        "coverage_factor": coverage_factor,
        "applicable_conditions": applicable_conditions,
        "daily_verification_status": daily_verification_status,
        "known_instrument_fault": known_instrument_fault,
    }
    methodology = f"{METHODOLOGY_VERSION}: {HISTORICAL_LIMITATION_DISCLOSURE}"

    def _not_enough_data(reason: str) -> AssessmentOutput:
        warnings.append(f"insufficient_data: {reason}")
        return AssessmentOutput(
            verdict="not_enough_data",
            corrected_weight_g=None,
            interval_low_g=None,
            interval_high_g=None,
            threshold_g=min_weight_g,
            calculation_inputs=calc_inputs,
            calculation_methodology=methodology,
            warnings=warnings,
            quality_alerts=quality_alerts,
            reasoning=reason,
        )

    if not confirmed_by_human:
        return _not_enough_data("Calibration certificate values have not been confirmed by a human.")

    if min_weight_g is None:
        return _not_enough_data("Missing applicable minimum weight threshold.")

    recorded_g, err = normalize_to_grams(recorded_weight, measurement_unit)
    if err:
        return _not_enough_data(f"Measurement unit/value error: {err}")

    if value_type not in ("error", "correction"):
        return _not_enough_data(f"Unsupported or missing calibration value_type '{value_type}'.")

    cal_val_g, err = normalize_to_grams(reported_value, certificate_unit)
    if err:
        return _not_enough_data(f"Calibration value unit/value error: {err}")

    if uncertainty_value is None or uncertainty_value < 0:
        return _not_enough_data("Missing or negative uncertainty value.")

    u_g, err = normalize_to_grams(uncertainty_value, uncertainty_unit)
    if err:
        return _not_enough_data(f"Uncertainty unit/value error: {err}")

    # Uncertainty basis check: never assume k=2.
    if uncertainty_type == "expanded":
        if coverage_factor is None or coverage_factor <= 0:
            return _not_enough_data("Expanded uncertainty requires a documented positive coverage factor (k).")
        expanded_u_g = u_g
    elif uncertainty_type == "standard":
        if coverage_factor is None or coverage_factor <= 0:
            return _not_enough_data(
                "Standard uncertainty cannot be converted to expanded uncertainty without a justified coverage factor (k)."
            )
        expanded_u_g = u_g * float(coverage_factor)
    else:
        return _not_enough_data(f"Unsupported uncertainty_type '{uncertainty_type}'.")

    # Apply documented error/correction convention.
    if value_type == "error":
        # E = Measured - Reference => Corrected = Recorded - E
        corrected_g = recorded_g - cal_val_g
    else:
        # C = Reference - Measured => Corrected = Recorded + C
        corrected_g = recorded_g + cal_val_g

    interval_low_g = corrected_g - expanded_u_g
    interval_high_g = corrected_g + expanded_u_g

    if interval_low_g >= float(min_weight_g):
        verdict = "within_available_margin"
        reasoning = (
            f"Corrected weight {corrected_g:.4f} g with screening interval "
            f"[{interval_low_g:.4f}, {interval_high_g:.4f}] g (k={coverage_factor}) "
            f"remains >= threshold {min_weight_g:.4f} g."
        )
    else:
        verdict = "could_flip"
        reasoning = (
            f"Corrected weight {corrected_g:.4f} g with screening interval "
            f"[{interval_low_g:.4f}, {interval_high_g:.4f}] g (k={coverage_factor}) "
            f"overlaps or falls below threshold {min_weight_g:.4f} g; human review required."
        )

    calc_inputs["normalized_recorded_g"] = recorded_g
    calc_inputs["normalized_cal_value_g"] = cal_val_g
    calc_inputs["expanded_uncertainty_g"] = expanded_u_g

    return AssessmentOutput(
        verdict=verdict,
        corrected_weight_g=round(corrected_g, 6),
        interval_low_g=round(interval_low_g, 6),
        interval_high_g=round(interval_high_g, 6),
        threshold_g=float(min_weight_g),
        calculation_inputs=calc_inputs,
        calculation_methodology=methodology,
        warnings=warnings,
        quality_alerts=quality_alerts,
        reasoning=reasoning,
    )
