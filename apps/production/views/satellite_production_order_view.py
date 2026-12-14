from uuid import UUID

from rest_framework.exceptions import ValidationError
from rest_framework.views import APIView

from apps.common.http import ok_or_404
from apps.production.services.op_production_service import OPProductionService


def _parse_query(params):
    """Reads `satellite_id`, `type` and `number` from the query string of the query-style route."""
    try:
        return UUID(params.get("satellite_id", "")), params.get("type", ""), int(params.get("number", ""))
    except (ValueError, TypeError):
        raise ValidationError("Parámetros inválidos: satellite_id (UUID), type y number (entero).")


class SatelliteProductionOrderDetailView(APIView):
    """Production-order detail scoped to a satellite (public UUID).

    Two routes share this view:
      - /api/v1/satellites/<uuid>/production-orders/<type>/<number>/
      - /api/v1/satellites/production-orders/detail/?type=&number=&satellite_id=
    Returns exactly what `production-orders/detail/` returns for the same type/number.
    """

    def get(self, request, uuid=None, doc_type=None, number=None):
        if uuid is None:
            uuid, doc_type, number = _parse_query(request.query_params)
        # TODO(pending): validate the satellite <-> OP association before returning data.
        #   1. Resolve `uuid` (public id, never a FK) to the internal satellite record.
        #   2. Check the satellite exists and the user may access it.
        #   3. Check OP (doc_type, number) belongs to that satellite.
        #   If any check fails, return [] (no OP information exposed).
        #   Until the satellite model/relationship exists, the OP detail is returned unvalidated.
        id_plan = request.query_params.get("id_plan", 300)

        data = OPProductionService.get_detalle_produccion_op_json_with_tracking(
            doc_type, number, int(id_plan)
        )

        return ok_or_404(data)
