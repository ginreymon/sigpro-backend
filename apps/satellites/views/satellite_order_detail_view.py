import logging
from uuid import UUID

from django.db import DatabaseError
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.views import APIView

from apps.common.http import ok_or_404
from apps.satellites.services.exceptions import SatelliteNotFoundError
from apps.satellites.services.satellite_priorities_service import SatellitePrioritiesService
from core.exceptions import error_response

logger = logging.getLogger(__name__)


def _parse_query(params):
    """Reads `satellite_id`, `type` and `number` from the query string of the query-style route."""
    try:
        return UUID(params.get("satellite_id", "")), params.get("type", ""), int(params.get("number", ""))
    except (ValueError, TypeError):
        raise ValidationError("Parámetros inválidos: satellite_id (UUID), type y number (entero).")


class SatelliteOrderDetailView(APIView):
    """OP detail scoped to a satellite (public UUID). Two routes share this view:

      - GET /api/v1/satellites/<uuid>/production-orders/<type>/<number>/
      - GET /api/v1/satellites/production-orders/detail/?type=&number=&satellite_id=

    200: same JSON contract as the production OP detail, with the satellite's quantities.
    400: invalid query params. 404: unknown satellite or OP. 503: database failure.
    """

    def get(self, request, satellite_uuid=None, doc_type=None, number=None):
        if satellite_uuid is None:
            satellite_uuid, doc_type, number = _parse_query(request.query_params)
        try:
            data = SatellitePrioritiesService.get_order_detail(
                satellite_uuid, doc_type, number, request.query_params.get("id_plan", "300")
            )
        except SatelliteNotFoundError:
            return error_response("Satélite no encontrado.", status_code=status.HTTP_404_NOT_FOUND, code="not_found")
        except DatabaseError:
            logger.exception("Satellite order detail query failed")
            return error_response(
                "No se pudo consultar la orden del satélite.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE, code="service_unavailable",
            )
        return ok_or_404(data)
