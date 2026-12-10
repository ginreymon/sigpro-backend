import logging

from apps.satellites.repositories.satellite_repository import SatelliteRepository
from apps.satellites.services.exceptions import SatelliteNotFoundError

logger = logging.getLogger(__name__)

EMPTY_STATISTICS = {"to_send": 0, "to_pick_up": 0, "in_confection": 0, "received": 0, "total": 0}


class SatellitePrioritiesService:

    @staticmethod
    def get_priorities(satellite_uuid=None, repository=SatelliteRepository):
        """Satellites with their statistics and open production orders.

        The SQL procedure owns the business rules; this only swaps the internal numeric
        `satellite_id` for its public UUID (one extra query, no N+1) and adds a display name.
        `satellite_uuid` optionally restricts the result to one satellite.
        """
        uuid_by_id = repository.get_uuid_by_local_id()

        local_id = None
        if satellite_uuid is not None:
            local_id = next((i for i, u in uuid_by_id.items() if u == satellite_uuid), None)
            if local_id is None:
                raise SatelliteNotFoundError(str(satellite_uuid))

        data = repository.get_priorities_json(local_id) or {}

        satellites = []
        for item in data.get("satellites", []):
            public_id = uuid_by_id.get(item.pop("satellite_id", None))
            if public_id is None:
                logger.warning("Satellite without public UUID skipped in priorities response")
                continue
            satellites.append(SatellitePrioritiesService._to_public(item, public_id))

        return {
            "statistics": data.get("statistics") or dict(EMPTY_STATISTICS),
            "satellites": satellites,
        }

    @staticmethod
    def _to_public(item, public_id):
        """Public shape of one satellite: no internal numeric id of the satellite is exposed."""
        parts = (item.get("destination_first_names"), item.get("destination_last_name1"),
                 item.get("destination_last_name2"))
        person_name = " ".join(p.strip() for p in parts if p and p.strip())
        name = (item.get("destination_business_name") or "").strip() or person_name
        return {
            "public_id": str(public_id),
            "name": name,
            "nit": (item.get("destination_nit") or "").strip() or None,
            "is_active": item.get("is_active"),
            "statistics": item.get("statistics") or dict(EMPTY_STATISTICS),
            "production_orders": item.get("production_orders") or [],
        }
