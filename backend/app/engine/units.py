from typing import Tuple

SUPPORTED_MASS_UNITS = {
    "g": 1.0,
    "gram": 1.0,
    "grams": 1.0,
    "kg": 1000.0,
    "kilogram": 1000.0,
    "kilograms": 1000.0,
}


def normalize_to_grams(value: float | None, unit: str | None) -> Tuple[float | None, str | None]:
    """
    Convert a mass value in 'g' or 'kg' to grams.
    Returns (value_in_grams, error_message). Never guesses missing or unsupported units.
    """
    if value is None:
        return None, "Missing numeric value."
    if unit is None or not str(unit).strip():
        return None, "Missing unit."

    norm_unit = str(unit).strip().lower()
    factor = SUPPORTED_MASS_UNITS.get(norm_unit)
    if factor is None:
        return None, f"Unsupported unit '{unit}'. Only g and kg are supported."

    return float(value) * factor, None
