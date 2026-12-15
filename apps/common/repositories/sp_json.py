import json
from contextlib import contextmanager, nullcontext

from django.db import connection

from apps.common.mappers.recursive_mapper import translate_keys
from core.models.app_setting import AppSetting
from core.utils.app_setting_value import parse_value

SHOW_ALL_ORDERS_SETTING_KEY = "SHOW_ALL_PRODUCTION_ORDERS"
# Read by dbo.fn_estados_validos_orden_produccion (SESSION_CONTEXT) to also admit ERP state 9.
SHOW_ALL_ORDERS_CONTEXT_KEY = "show_all_production_orders"


def show_all_production_orders() -> bool:
    """True when the SHOW_ALL_PRODUCTION_ORDERS app setting is enabled (active, BOOLEAN true).
    Mirrors the frontend typed rule so both layers always agree."""
    setting = (
        AppSetting.objects.select_related("data_type")
        .filter(key=SHOW_ALL_ORDERS_SETTING_KEY, is_active=True)
        .first()
    )
    if setting is None:
        return False
    try:
        return parse_value(setting.data_type.code, setting.value) is True
    except ValueError:
        return False


@contextmanager
def order_visibility_session():
    """While active and only when SHOW_ALL_PRODUCTION_ORDERS is true, flags the DB session so the
    ERP order state filter admits state 9. The flag is always cleared afterwards: connections are
    pooled (CONN_MAX_AGE), so a leaked flag would change unrelated queries on the same connection.
    When the setting is false nothing is sent and the existing state filter is untouched."""
    enabled = show_all_production_orders()
    if enabled:
        _set_order_visibility_flag(1)
    try:
        yield
    finally:
        if enabled:
            _set_order_visibility_flag(0)


def _set_order_visibility_flag(value: int) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            f"EXEC sp_set_session_context N'{SHOW_ALL_ORDERS_CONTEXT_KEY}', %s", [value]
        )


def exec_json_procedure(procedure: str, params: list, apply_order_visibility: bool = False):
    """Executes a stored procedure that returns a single JSON column and
    returns it parsed and passed through `translate_keys`, or None when the
    procedure returns no data.

    `procedure` must be a constant stored procedure name, never user input.
    `apply_order_visibility` marks procedures that filter ERP orders by state, so they honor the
    SHOW_ALL_PRODUCTION_ORDERS setting (see `order_visibility_session`).
    """
    placeholders = ", ".join(["%s"] * len(params))
    with order_visibility_session() if apply_order_visibility else nullcontext():
        with connection.cursor() as cursor:
            cursor.execute(f"EXEC {procedure} {placeholders}", params)
            row = cursor.fetchone()

    if not row or not row[0]:
        return None

    return translate_keys(json.loads(row[0]))
