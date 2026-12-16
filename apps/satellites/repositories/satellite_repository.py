import json
import uuid

from django.db import connection

from apps.common.repositories.sp_json import exec_json_procedure
from apps.people.models import EmployeeLocal

# Key hashed by dbo.fn_generar_guid_deterministico to build the public UUID of a satellite.
# Changing it changes every public id, so it must stay stable.
SATELLITE_UUID_KEY_PREFIX = "satellite:"


class SatelliteRepository:

    @staticmethod
    def get_priorities_json(satellite_local_id=None, tercero_rowid=None):
        """Runs sp_satelites_ordenes_produccion_json; None when it returns no data."""
        return exec_json_procedure(
            "sp_satelites_ordenes_produccion_json", [satellite_local_id, tercero_rowid]
        )

    @staticmethod
    def get_op_detail_json(tipo_docto: str, consec_docto: int, id_plan: str = "300", satellite_local_id=None):
        """Runs sp_detalle_op_produccion_satellite_json: same JSON contract as the production OP detail,
        with colorRows built from satellite records. None when it returns no data."""
        return exec_json_procedure(
            "sp_detalle_op_produccion_satellite_json",
            [tipo_docto, consec_docto, id_plan, satellite_local_id],
        )

    @staticmethod
    def get_color_rows_by_op(ops):
        """colorRows of many OPs in one call (sp_filas_color_ops_satellite_json, the same source as the OP detail).

        `ops` is [(satellite_local_id, doc_type, doc_number)]. Returns {(satellite_local_id, doc_type, doc_number):
        colorRows}; empty when `ops` is empty or the procedure returns nothing."""
        if not ops:
            return {}
        payload = json.dumps([{"satellite_id": s, "op_type": t, "op_number": n} for s, t, n in ops])
        rows = exec_json_procedure("sp_filas_color_ops_satellite_json", [payload]) or []
        return {(r["satellite_id"], r["op_type"], r["op_number"]): r.get("colorRows") or [] for r in rows}

    @staticmethod
    def get_uuid_by_local_id() -> dict:
        """{production_employee_local.id: UUID} of every satellite, in a single query.

        The UUID comes from dbo.fn_generar_guid_deterministico (the database is the source of
        truth, same function used by the other *_json procedures). It is a one-way hash, so
        resolving a UUID back to an id is done by looking it up in this map.
        """
        table = EmployeeLocal._meta.db_table
        with connection.cursor() as cursor:
            cursor.execute(
                # The prefix is a module constant, inlined as an N'' literal: a bound parameter would be
                # rendered as `N@P1` by the SQL Server driver, which is an invalid column name.
                f"SELECT id, dbo.fn_generar_guid_deterministico(CONCAT(N'{SATELLITE_UUID_KEY_PREFIX}', id)) "
                f"FROM {table} WHERE is_satellite = 1"
            )
            return {row[0]: uuid.UUID(str(row[1])) for row in cursor.fetchall()}

    @staticmethod
    def get_uuid_by_user(user_id):
        """Public UUID of the satellite linked to a login account; None when the user is not a satellite."""
        local_id = (
            EmployeeLocal.objects.filter(is_satellite=True, is_deleted=False, user_link__auth_user_id=user_id)
            .values_list("id", flat=True)
            .first()
        )
        return SatelliteRepository.get_uuid_by_local_id().get(local_id) if local_id else None
