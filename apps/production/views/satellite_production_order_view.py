from rest_framework.views import APIView

from apps.common.http import ok_or_404
from apps.production.services.op_production_service import OPProductionService


class SatelliteProductionOrderDetailView(APIView):
    """Production-order detail scoped to a satellite (public UUID in the URL).

    Returns exactly what `production-orders/detail/` returns for the same type/number.
    """

    def get(self, request, uuid, doc_type, number):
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
