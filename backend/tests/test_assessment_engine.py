import pytest

from app.engine.assessment import (
    HISTORICAL_LIMITATION_DISCLOSURE,
    assess_measurement,
)


def _base_kwargs(**overrides):
    data = dict(
        recorded_weight=510.0,
        measurement_unit="g",
        min_weight_g=500.0,
        confirmed_by_human=True,
        value_type="error",
        reported_value=4.0,
        certificate_unit="g",
        uncertainty_value=1.5,
        uncertainty_unit="g",
        uncertainty_type="expanded",
        coverage_factor=2.0,
        applicable_conditions="18-24 C, 0-6000 g range",
        daily_verification_status="pass",
        known_instrument_fault=False,
    )
    data.update(overrides)
    return data


def test_positive_and_negative_errors():
    # Positive error E = +4.0 g -> Corrected = 503.0 - 4.0 = 499.0 g -> [497.5, 500.5] -> could_flip
    res_pos = assess_measurement(**_base_kwargs(recorded_weight=503.0, value_type="error", reported_value=4.0))
    assert res_pos.verdict == "could_flip"
    assert res_pos.corrected_weight_g == 499.0
    assert res_pos.interval_low_g == 497.5

    # Negative error E = -3.0 g -> Corrected = 499.0 - (-3.0) = 502.0 g -> [500.5, 503.5] -> within_available_margin
    res_neg = assess_measurement(**_base_kwargs(recorded_weight=499.0, value_type="error", reported_value=-3.0))
    assert res_neg.verdict == "within_available_margin"
    assert res_neg.corrected_weight_g == 502.0
    assert res_neg.interval_low_g == 500.5


def test_positive_and_negative_corrections_match_error_convention():
    # Error E = +4.0 g is equivalent to Correction C = -4.0 g
    res_err = assess_measurement(**_base_kwargs(recorded_weight=503.0, value_type="error", reported_value=4.0))
    res_corr = assess_measurement(**_base_kwargs(recorded_weight=503.0, value_type="correction", reported_value=-4.0))
    assert res_err.verdict == res_corr.verdict == "could_flip"
    assert res_err.corrected_weight_g == res_corr.corrected_weight_g == 499.0
    assert res_err.interval_low_g == res_corr.interval_low_g == 497.5

    # Positive correction C = +4.0 g -> Corrected = 498.0 + 4.0 = 502.0 g -> [500.5, 503.5]
    res_pos_corr = assess_measurement(**_base_kwargs(recorded_weight=498.0, value_type="correction", reported_value=4.0))
    assert res_pos_corr.verdict == "within_available_margin"
    assert res_pos_corr.corrected_weight_g == 502.0


def test_gram_to_kilogram_conversion():
    # 0.503 kg = 503.0 g, E = +4.0 g, U = 1.5 g -> [497.5, 500.5] -> could_flip
    res = assess_measurement(**_base_kwargs(recorded_weight=0.503, measurement_unit="kg"))
    assert res.verdict == "could_flip"
    assert res.corrected_weight_g == 499.0


@pytest.mark.parametrize("bad_unit", ["pcs", "", None])
def test_unsupported_and_missing_units(bad_unit):
    res = assess_measurement(**_base_kwargs(measurement_unit=bad_unit))
    assert res.verdict == "not_enough_data"
    assert res.corrected_weight_g is None


def test_exact_threshold_and_just_below_threshold():
    # Exact boundary: Recorded 505.5 g, E=+4.0 g, U=1.5 g -> Corrected 501.5 g, low = 500.0 g -> within_available_margin
    exact = assess_measurement(**_base_kwargs(recorded_weight=505.5))
    assert exact.interval_low_g == 500.0
    assert exact.verdict == "within_available_margin"

    # Just below: Recorded 505.4 g -> low = 499.9 g -> could_flip
    below = assess_measurement(**_base_kwargs(recorded_weight=505.4))
    assert below.interval_low_g == 499.9
    assert below.verdict == "could_flip"


def test_missing_and_unsupported_uncertainty():
    missing_u = assess_measurement(**_base_kwargs(uncertainty_value=None))
    assert missing_u.verdict == "not_enough_data"

    unsupported_u = assess_measurement(**_base_kwargs(uncertainty_type="unknown_basis"))
    assert unsupported_u.verdict == "not_enough_data"


def test_standard_uncertainty_with_and_without_coverage_factor():
    # Standard uncertainty u = 0.8 g WITH justified k = 2.5 -> U = 2.0 g
    # Recorded 506.0 g, E = +4.0 g -> Corrected = 502.0 g, low = 500.0 g -> within_available_margin
    with_k = assess_measurement(
        **_base_kwargs(
            recorded_weight=506.0,
            uncertainty_type="standard",
            uncertainty_value=0.8,
            coverage_factor=2.5,
        )
    )
    assert with_k.verdict == "within_available_margin"
    assert with_k.interval_low_g == 500.0

    # Standard uncertainty WITHOUT coverage factor -> must NOT assume k=2 -> not_enough_data
    without_k = assess_measurement(
        **_base_kwargs(
            recorded_weight=506.0,
            uncertainty_type="standard",
            uncertainty_value=0.8,
            coverage_factor=None,
        )
    )
    assert without_k.verdict == "not_enough_data"


def test_missing_and_failed_daily_verification():
    # Missing daily check creates evidence gap warning, does NOT invalidate numeric verdict
    missing_dv = assess_measurement(**_base_kwargs(recorded_weight=512.0, daily_verification_status="missing"))
    assert missing_dv.verdict == "within_available_margin"
    assert any("evidence_gap" in w for w in missing_dv.warnings)
    assert missing_dv.quality_alerts == []

    # Failed daily check creates separate quality alert even when numeric verdict is within_available_margin
    failed_dv = assess_measurement(**_base_kwargs(recorded_weight=512.0, daily_verification_status="fail"))
    assert failed_dv.verdict == "within_available_margin"
    assert len(failed_dv.quality_alerts) == 1
    assert "failed daily verification" in failed_dv.quality_alerts[0].lower()


def test_historical_limitation_disclosure_present():
    res = assess_measurement(**_base_kwargs())
    assert HISTORICAL_LIMITATION_DISCLOSURE in res.calculation_methodology
