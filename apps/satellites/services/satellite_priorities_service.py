import json
import logging

from django.db import transaction

from apps.satellites.services.pickup_day_service import set_pickup_weekdays
from apps.satellites.repositories.priority_list_repository import PriorityListRepository
from apps.satellites.repositories.satellite_repository import SatelliteRepository
from apps.satellites.services.exceptions import (
    PriorityConflictError, PriorityOrderNotFoundError, SatelliteNotFoundError,
)

logger = logging.getLogger(__name__)

EMPTY_STATISTICS = {"to_send": 0, "to_pick_up": 0, "in_confection": 0, "received": 0, "total": 0}


class SatellitePrioritiesService:

    @staticmethod
    def get_priorities(satellite_uuid=None, repository=SatelliteRepository, list_repository=PriorityListRepository):
        """Satellites with their statistics and open production orders.

        The SQL procedure owns the business rules; this only swaps the internal numeric
        `satellite_id` for its public UUID (one extra query, no N+1) and adds a display name.
        `satellite_uuid` optionally restricts the result to one satellite; in that case every OP also carries
        its `colorRows` (same shape as the OP detail), fetched for all the OPs in one query.
        """
        uuid_by_id = repository.get_uuid_by_local_id()

        local_id = None
        if satellite_uuid is not None:
            local_id = next((i for i, u in uuid_by_id.items() if u == satellite_uuid), None)
            if local_id is None:
                raise SatelliteNotFoundError(str(satellite_uuid))

        data = repository.get_priorities_json(local_id) or {}
        saved_by_satellite = list_repository.get_saved_by_satellite([local_id] if local_id else None)

        color_rows = {}
        if local_id is not None:
            ops = [(local_id, (o.get("document_type") or "").strip(), o.get("document_number"))
                   for s in data.get("satellites", []) for o in s.get("production_orders") or []]
            color_rows = repository.get_color_rows_by_op(ops)

        satellites = []
        for item in data.get("satellites", []):
            satellite_id = item.pop("satellite_id", None)
            public_id = uuid_by_id.get(satellite_id)
            if public_id is None:
                logger.warning("Satellite without public UUID skipped in priorities response")
                continue
            public = SatellitePrioritiesService._to_public(item, public_id, saved_by_satellite.get(satellite_id))
            if local_id is not None:
                for o in public["production_orders"]:
                    key = (satellite_id, (o.get("document_type") or "").strip(), o.get("document_number"))
                    o["colorRows"] = color_rows.get(key, [])
            satellites.append(public)

        return {
            "statistics": data.get("statistics") or dict(EMPTY_STATISTICS),
            "satellites": satellites,
        }

    @staticmethod
    def get_order_detail(satellite_uuid, doc_type, number, id_plan="300", repository=SatelliteRepository):
        """OP detail with the satellite's own records (sp_detalle_op_produccion_satellite_json); None when empty."""
        satellite_id = next((i for i, u in repository.get_uuid_by_local_id().items() if u == satellite_uuid), None)
        if satellite_id is None:
            raise SatelliteNotFoundError(str(satellite_uuid))
        return repository.get_op_detail_json(doc_type, number, id_plan, satellite_id)

    @staticmethod
    def save_orders(satellite_uuid, version, op_rowids, user, inputs_sent_op_rowid=None,
                    skus=None, repository=SatelliteRepository, list_repository=PriorityListRepository):
        """Persists the OP sequence of a satellite; returns {"priority_version", "published_version"}.

        When `skus` is given the result also has `orders`: [{op_rowid, selection_mode, skus: [{position, sku_rowid}]}]
        with the final saved state of each rewritten OP.

        `version` is the draft version the client loaded (optimistic lock). `op_rowids` must be exactly the
        satellite's open OPs, otherwise the client view is stale and a conflict is raised.
        `inputs_sent_op_rowid`, when given, also marks that OP's inputs as sent in the same transaction.
        `skus` [{op_rowid, selection_mode?, items: [{sku_rowid, position}]}] (mode stored on the OP, NULL if absent) rewrites the SKU positions of those OPs (must be in `op_rowids`).
        """
        satellite_id, open_ops = SatellitePrioritiesService._open_ops(satellite_uuid, repository)
        if len(set(op_rowids)) != len(op_rowids) or set(op_rowids) != set(open_ops):
            raise PriorityConflictError("OP list out of date")
        if inputs_sent_op_rowid is not None and inputs_sent_op_rowid not in open_ops:
            raise PriorityOrderNotFoundError(str(inputs_sent_op_rowid))
        if any(s["op_rowid"] not in open_ops for s in skus or []):
            raise PriorityOrderNotFoundError("SKU selection for an OP outside the list")

        with transaction.atomic():
            priority_list = list_repository.get_or_create_for_update(satellite_id, user)
            if priority_list.version != version:
                raise PriorityConflictError("Version out of date")
            list_repository.replace_orders(
                priority_list,
                [(r, (open_ops[r].get("document_type") or "").strip(), open_ops[r].get("document_number"))
                 for r in op_rowids],
                user,
            )
            for selection in skus or []:
                list_repository.replace_skus(
                    priority_list, selection["op_rowid"], selection.get("selection_mode"), selection["items"], user
                )
            if inputs_sent_op_rowid is not None:
                list_repository.mark_inputs_sent(satellite_id, inputs_sent_op_rowid, user)
            new_version = list_repository.bump_version(priority_list, user)
            saved_ops = {s["op_rowid"] for s in skus or []}
            if saved_ops:  # final saved state of the rewritten OPs, same readers as the publish snapshot
                skus_by_op = list_repository.get_skus_by_op(priority_list)
                mode_by_op = list_repository.get_selection_mode_by_op(priority_list)
        result = {"priority_version": new_version, "published_version": priority_list.published_version}
        if saved_ops:
            result["orders"] = [
                {"op_rowid": r, "selection_mode": mode_by_op.get(r), "skus": skus_by_op.get(r, [])}
                for r in op_rowids if r in saved_ops
            ]
        return result

    @staticmethod
    def set_pickup_days(satellite_uuid, weekdays, user, repository=SatelliteRepository):
        """Replaces the weekly pickup days of a satellite; returns the saved, sorted days."""
        satellite_id = next((i for i, u in repository.get_uuid_by_local_id().items() if u == satellite_uuid), None)
        if satellite_id is None:
            raise SatelliteNotFoundError(str(satellite_uuid))
        days = sorted(set(weekdays))
        set_pickup_weekdays(satellite_id, days, user)
        return {"pickup_weekdays": days}

    @staticmethod
    def mark_inputs_sent(satellite_uuid, op_rowid, user, repository=SatelliteRepository,
                         list_repository=PriorityListRepository):
        """Marks the OP's inputs as sent to the satellite; idempotent. Returns {"op_rowid", "inputs_sent"}."""
        satellite_id = next((i for i, u in repository.get_uuid_by_local_id().items() if u == satellite_uuid), None)
        if satellite_id is None:
            raise SatelliteNotFoundError(str(satellite_uuid))
        if not list_repository.mark_inputs_sent(satellite_id, op_rowid, user):
            raise PriorityOrderNotFoundError(str(op_rowid))
        return {"op_rowid": op_rowid, "inputs_sent": True}

    @staticmethod
    def publish(satellite_uuid, user, repository=SatelliteRepository, list_repository=PriorityListRepository):
        """Sends the saved sequence to the satellite: appends a publication snapshot of the current version."""
        satellite_id, open_ops = SatellitePrioritiesService._open_ops(satellite_uuid, repository)

        with transaction.atomic():
            priority_list = list_repository.get_or_create_for_update(satellite_id, user)
            if priority_list.published_version != priority_list.version:  # already sent: nothing to do
                positions = list_repository.get_saved_by_satellite([satellite_id]).get(satellite_id, {}).get(
                    "positions", {}
                )
                ordered = SatellitePrioritiesService._sorted_orders(list(open_ops.values()), positions)
                skus_by_op = list_repository.get_skus_by_op(priority_list)
                mode_by_op = list_repository.get_selection_mode_by_op(priority_list)
                payload = json.dumps(
                    [{"position": i, "op_rowid": o["op_rowid"], "op_type": (o.get("document_type") or "").strip(),
                      "op_number": o.get("document_number"), "selection_mode": mode_by_op.get(o["op_rowid"]),
                      "skus": skus_by_op.get(o["op_rowid"], [])}
                     for i, o in enumerate(ordered, start=1)]
                )
                list_repository.publish(priority_list, payload, user)
        return {"priority_version": priority_list.version, "published_version": priority_list.published_version}

    @staticmethod
    def _open_ops(satellite_uuid, repository):
        """(local satellite id, {op_rowid: order}) of the satellite's open OPs, from the SQL procedure."""
        uuid_by_id = repository.get_uuid_by_local_id()
        satellite_id = next((i for i, u in uuid_by_id.items() if u == satellite_uuid), None)
        if satellite_id is None:
            raise SatelliteNotFoundError(str(satellite_uuid))
        data = repository.get_priorities_json(satellite_id) or {}
        orders = [o for s in data.get("satellites", []) for o in s.get("production_orders") or []]
        return satellite_id, {o["op_rowid"]: o for o in orders}

    @staticmethod
    def _sorted_orders(orders, positions):
        """Saved position first; OPs without one (new assignments) go last in their original order."""
        return sorted(orders, key=lambda o: positions.get(o["op_rowid"], float("inf")))

    @staticmethod
    def _to_public(item, public_id, saved=None):
        """Public shape of one satellite: no internal numeric id of the satellite is exposed."""
        saved = saved or {"version": 0, "published_version": None, "positions": {}}
        parts = (item.get("destination_first_names"), item.get("destination_last_name1"),
                 item.get("destination_last_name2"))
        person_name = " ".join(p.strip() for p in parts if p and p.strip())
        name = (item.get("destination_business_name") or "").strip() or person_name
        return {
            "public_id": str(public_id),
            "name": name,
            "nit": (item.get("destination_nit") or "").strip() or None,
            "is_active": item.get("is_active"),
            "pickup_day_name": item.get("pickup_day_name"),
            "pickup_day": item.get("pickup_day") or 0,
            "pickup_weekdays": item.get("pickup_weekdays") or [],
            "statistics": item.get("statistics") or dict(EMPTY_STATISTICS),
            "priority_version": saved["version"],
            "published_version": saved["published_version"],
            # inputs_sent travels inside each order's "priority" object, straight from the SP
            "production_orders": SatellitePrioritiesService._sorted_orders(
                item.get("production_orders") or [], saved["positions"]
            ),
        }
