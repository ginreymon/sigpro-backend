"""Typed access to AppSetting values.

The `value` column stays canonical text because SQL functions read it with CAST/TRY_CAST.
Types are enforced here, at the API boundary, and exposed as native Python/JSON types.
"""
import json
from decimal import Decimal, InvalidOperation

STRING = "STRING"
INTEGER = "INTEGER"
DECIMAL = "DECIMAL"
BOOLEAN = "BOOLEAN"
JSON = "JSON"


def parse_value(code: str, text):
    """Return `text` as the native type for `code`. Raises ValueError when it does not fit."""
    text = "" if text is None else str(text)
    stripped = text.strip()
    if code == BOOLEAN:
        if stripped not in ("true", "false"):
            raise ValueError("Debe ser 'true' o 'false'.")
        return stripped == "true"
    if code == INTEGER:
        try:
            return int(stripped)
        except ValueError:
            raise ValueError("Debe ser un número entero.")
    if code == DECIMAL:
        try:
            number = Decimal(stripped.replace(",", "."))
        except InvalidOperation:
            raise ValueError("Debe ser un número decimal.")
        if not number.is_finite():
            raise ValueError("Debe ser un número decimal.")
        return float(number)
    if code == JSON:
        try:
            return json.loads(text)
        except ValueError:
            raise ValueError("Debe ser un JSON válido.")
    return text


def normalize_value(code: str, text) -> str:
    """Canonical text form stored in the DB (e.g. booleans always 'true'/'false')."""
    parsed = parse_value(code, text)
    if code == BOOLEAN:
        return "true" if parsed else "false"
    if code == INTEGER:
        return str(parsed)
    if code == DECIMAL:
        # Stored with a dot: SQL TRY_CAST does not read a decimal comma.
        return str(text).strip().replace(",", ".")
    return "" if text is None else str(text)


def infer_code(text) -> str:
    """Best-fit type for a legacy text value; STRING when nothing else fits."""
    for code in (BOOLEAN, INTEGER, DECIMAL):
        try:
            parse_value(code, text)
            return code
        except ValueError:
            continue
    return STRING
