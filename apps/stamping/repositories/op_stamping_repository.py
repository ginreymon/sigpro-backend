from django.db import connection

from apps.common.repositories.sp_json import exec_json_procedure


class OPStampingRepository:

    @staticmethod
    def get_detalle_estampacion_op_json(tipo_docto: str, consec_docto: int):
        # Only operationCenters uses KEY_MAP keys (operacion/centro_id/
        # centro_nombre); the rest of the JSON already comes out in camelCase
        # from the SP and passes through unchanged (fallback in translate_keys).
        return exec_json_procedure(
            "sp_detalle_estampacion_op_json", [tipo_docto, consec_docto], apply_order_visibility=True
        )

    @staticmethod
    def get_ordenes_produccion_proceso_json(tipo_docto: str, consec_docto: int, id_plan: str = "300"):
        return exec_json_procedure(
            "sp_ordenes_produccion_proceso_json", [tipo_docto, consec_docto, id_plan],
            apply_order_visibility=True,
        )

    @staticmethod
    def get_estado_op(tipo_docto, consec_docto: int):
        """ERP state (t850.f850_ind_estado) of an OP, read straight from the ERP table (no state filter), or None
        when no such OP exists. `tipo_docto` may be None (any document type); the first match wins."""
        sql = (
            "SELECT TOP 1 f850_ind_estado FROM reymon.dbo.t850_mf_op_docto "
            "WHERE f850_consec_docto = %s"
        )
        params = [consec_docto]
        if tipo_docto:
            sql += " AND TRIM(f850_id_tipo_docto) = %s"
            params.append(tipo_docto.strip())
        with connection.cursor() as cursor:
            cursor.execute(sql, params)
            row = cursor.fetchone()
        return None if row is None else row[0]
