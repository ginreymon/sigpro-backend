import logging

from django.db import DatabaseError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.satellites.serializers.priority_orders_serializer import PickupDaysSerializer, PriorityOrdersSaveSerializer
from apps.satellites.services.exceptions import (
    PriorityConflictError, PriorityOrderNotFoundError, SatelliteNotFoundError,
)
from apps.satellites.services.satellite_priorities_service import SatellitePrioritiesService
from core import option_keys as opt
from core.exceptions import error_response

logger = logging.getLogger(__name__)


def _run(action, *args):
    """Maps the service errors shared by both endpoints to API responses."""
    try:
        return Response(action(*args), status=status.HTTP_200_OK)
    except SatelliteNotFoundError:
        return error_response("Satélite no encontrado.", status_code=status.HTTP_404_NOT_FOUND, code="not_found")
    except PriorityOrderNotFoundError:
        return error_response(
            "La orden no está en las prioridades guardadas del satélite. Guarda las prioridades primero.",
            status_code=status.HTTP_404_NOT_FOUND, code="not_found",
        )
    except PriorityConflictError:
        return error_response(
            "Las prioridades cambiaron. Recarga para ver la última versión.",
            status_code=status.HTTP_409_CONFLICT, code="conflict",
        )
    except DatabaseError:
        logger.exception("Satellite priorities update failed")
        return error_response(
            "No se pudo actualizar la información de satélites.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, code="service_unavailable",
        )


class SatellitePriorityOrdersView(APIView):
    """PUT /api/v1/satellites/priorities/<uuid>/orders/  {version, order: [op_rowid...], inputs_sent_op_rowid?, skus?}

    `skus` (optional): [{op_rowid (in `order`), selection_mode?: COLOR|SIZE|SKU|null (stored on the OP), items: [{sku_rowid, position}]}];
    `position` is the order number of the grid column holding the SKU (SKUs of one column share it). That OP's
    SKU rows are rewritten and its `sku_version` is bumped. Published with the OPs.
    `inputs_sent_op_rowid` (optional, must be in `order`) also marks that OP's inputs as sent, atomically.
    200: {priority_version, published_version, orders?}; `orders` ([{op_rowid, selection_mode, skus: [{position, sku_rowid}]}])
    is present only when `skus` was sent and holds the final saved state of those OPs. 400: invalid body. 404: unknown satellite.
    409: stale version or OP list differs from the satellite's open OPs. 503: database failure.
    """

    write_options = (opt.SATELLITE_PRIORITIES,)

    def put(self, request, satellite_uuid):
        body = PriorityOrdersSaveSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        return _run(
            SatellitePrioritiesService.save_orders,
            satellite_uuid, body.validated_data["version"], body.validated_data["order"], request.user,
            body.validated_data.get("inputs_sent_op_rowid"), body.validated_data.get("skus"),
        )


class SatellitePickupDaysView(APIView):
    """PUT /api/v1/satellites/priorities/<uuid>/pickup-days/  {pickup_weekdays: [1..5]}

    Replaces the satellite's weekly pickup days (1 = Monday .. 5 = Friday; empty list clears them).
    200: {pickup_weekdays}. 400: invalid body. 404: unknown satellite. 503: database failure.
    """

    write_options = (opt.SATELLITE_PRIORITIES,)

    def put(self, request, satellite_uuid):
        body = PickupDaysSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        return _run(
            SatellitePrioritiesService.set_pickup_days,
            satellite_uuid, body.validated_data["pickup_weekdays"], request.user,
        )


class SatellitePriorityPublishView(APIView):
    """POST /api/v1/satellites/priorities/<uuid>/publish/ — sends the saved sequence to the satellite.

    200: {priority_version, published_version}. 404: unknown satellite. 503: database failure.
    """

    write_options = (opt.SATELLITE_PRIORITIES,)

    def post(self, request, satellite_uuid):
        return _run(SatellitePrioritiesService.publish, satellite_uuid, request.user)


class SatelliteInputsSentView(APIView):
    """POST /api/v1/satellites/priorities/<uuid>/orders/<op_rowid>/inputs-sent/ - marks the OP's inputs as sent.

    200: {op_rowid, inputs_sent: true} (idempotent). 404: unknown satellite, or the OP is not in the satellite's
    saved priority list. 503: database failure.
    """

    write_options = (opt.SATELLITE_PRIORITIES,)

    def post(self, request, satellite_uuid, op_rowid):
        return _run(SatellitePrioritiesService.mark_inputs_sent, satellite_uuid, op_rowid, request.user)
