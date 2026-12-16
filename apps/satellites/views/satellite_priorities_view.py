import logging

from django.db import DatabaseError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.satellites.repositories.satellite_repository import SatelliteRepository
from apps.satellites.serializers.priorities_query_serializer import PrioritiesQuerySerializer
from apps.satellites.services.exceptions import SatelliteNotFoundError
from apps.satellites.services.satellite_priorities_service import SatellitePrioritiesService
from core.exceptions import error_response

logger = logging.getLogger(__name__)


class SatellitePrioritiesView(APIView):
    """GET /api/v1/satellites/priorities/[?satellite=<uuid>|?mine=true]

    `mine=true` resolves the satellite linked to the logged-in user (404 when the user has none) and returns only
    that satellite's OPs, whether or not their supplies were sent (`priority.inputs_sent_at` is not filtered on).
    With `satellite` or `mine`, each OP also has `colorRows` (same contract as the satellite OP detail).

    200: {
      "statistics": {to_send, to_pick_up, in_confection, received, total},
      "satellites": [{
        "public_id": "<uuid>", "name": str, "nit": str|null, "is_active": bool,
        "statistics": {to_send, to_pick_up, in_confection, received, total},
        "production_orders": [{op_rowid, document_id, document_type, document_number,
          created_at, status, reference, reference_rowid, destination,
          destination_master_rowid, destination_master_id, destination_note,
          selectionMode ("COLOR"|"SIZE"|"SKU"|null), priority, colorRows?}]
      }]
    }
    400: invalid `satellite` UUID. 404: unknown satellite. 503: database failure.
    Empty result: zeroed statistics and "satellites": [].
    """

    def get(self, request):
        query = PrioritiesQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)

        satellite_uuid = query.validated_data.get("satellite")
        if query.validated_data["mine"]:
            satellite_uuid = SatelliteRepository.get_uuid_by_user(request.user.id)
            if satellite_uuid is None:
                return error_response(
                    "Tu usuario no está asociado a un satélite.",
                    status_code=status.HTTP_404_NOT_FOUND, code="not_found",
                )

        try:
            data = SatellitePrioritiesService.get_priorities(satellite_uuid)
        except SatelliteNotFoundError:
            return error_response(
                "Satélite no encontrado.", status_code=status.HTTP_404_NOT_FOUND, code="not_found",
            )
        except DatabaseError:
            # Keep the 503 generic for the client, but record the real cause (missing procedure, bad ERP table...).
            logger.exception("Satellite priorities query failed")
            return error_response(
                "No se pudo consultar la información de satélites.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE, code="service_unavailable",
            )
        return Response(data, status=status.HTTP_200_OK)
