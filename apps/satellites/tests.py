import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.db import DatabaseError
from django.test import SimpleTestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.satellites.repositories.satellite_repository import SatelliteRepository
from apps.satellites.services.exceptions import SatelliteNotFoundError
from apps.satellites.services.satellite_priorities_service import SatellitePrioritiesService
from apps.satellites.views.satellite_priorities_view import SatellitePrioritiesView

SERVICE = "apps.satellites.views.satellite_priorities_view.SatellitePrioritiesService"
UUID_10144 = uuid.UUID("6b19541b-533c-43e8-ba22-5dc1fed9e570")
STATS = {"to_send": 1, "to_pick_up": 2, "in_confection": 3, "received": 4, "total": 10}


def sp_payload():
    return {
        "statistics": STATS,
        "satellites": [{
            "satellite_id": 10144, "is_satellite": True, "is_active": True, "is_deleted": False,
            "destination_third_party_rowid": 7, "destination_nit": "900123 ",
            "destination_business_name": " Taller Andina ",
            "destination_first_names": None, "destination_last_name1": None,
            "destination_last_name2": None,
            "statistics": STATS,
            "production_orders": [{"document_type": "OP", "document_number": 1}],
        }],
    }


def fake_repository(payload, uuid_map=None):
    repo = MagicMock()
    repo.get_uuid_by_local_id.return_value = uuid_map if uuid_map is not None else {10144: UUID_10144}
    repo.get_priorities_json.return_value = payload
    return repo


class PrioritiesServiceTests(SimpleTestCase):

    def test_success_replaces_numeric_id_with_uuid(self):
        data = SatellitePrioritiesService.get_priorities(repository=fake_repository(sp_payload()))
        satellite = data["satellites"][0]
        self.assertEqual(satellite["public_id"], str(UUID_10144))
        self.assertEqual(satellite["name"], "Taller Andina")
        self.assertEqual(satellite["nit"], "900123")
        self.assertEqual(data["statistics"], STATS)
        self.assertEqual(satellite["production_orders"], [{"document_type": "OP", "document_number": 1}])

    def test_no_internal_numeric_id_is_exposed(self):
        data = SatellitePrioritiesService.get_priorities(repository=fake_repository(sp_payload()))
        self.assertNotIn("10144", str(data))
        self.assertNotIn("satellite_id", data["satellites"][0])

    def test_empty_result_returns_zeroed_statistics(self):
        data = SatellitePrioritiesService.get_priorities(repository=fake_repository(None))
        self.assertEqual(data["satellites"], [])
        self.assertEqual(data["statistics"]["total"], 0)

    def test_uuid_filter_resolves_to_local_id(self):
        repo = fake_repository(sp_payload())
        SatellitePrioritiesService.get_priorities(UUID_10144, repository=repo)
        repo.get_priorities_json.assert_called_once_with(10144)

    def test_unknown_uuid_raises_not_found(self):
        with self.assertRaises(SatelliteNotFoundError):
            SatellitePrioritiesService.get_priorities(uuid.uuid4(), repository=fake_repository(sp_payload()))

    def test_satellite_without_uuid_is_skipped(self):
        data = SatellitePrioritiesService.get_priorities(repository=fake_repository(sp_payload(), uuid_map={}))
        self.assertEqual(data["satellites"], [])


class UuidConsistencyTests(SimpleTestCase):

    def test_uuid_comes_from_the_database_function_in_one_query(self):
        cursor = MagicMock()
        cursor.fetchall.return_value = [(10144, str(UUID_10144)), (10145, str(uuid.uuid4()))]
        with patch("apps.satellites.repositories.satellite_repository.connection") as conn:
            conn.cursor.return_value.__enter__.return_value = cursor
            result = SatelliteRepository.get_uuid_by_local_id()
        self.assertEqual(cursor.execute.call_count, 1)
        self.assertIn("fn_generar_guid_deterministico", cursor.execute.call_args[0][0])
        self.assertEqual(result[10144], UUID_10144)


class PrioritiesViewTests(SimpleTestCase):

    def call(self, query=""):
        request = APIRequestFactory().get(f"/api/v1/satellites/priorities/{query}")
        force_authenticate(request, user=SimpleNamespace(is_authenticated=True))
        return SatellitePrioritiesView.as_view()(request)

    def test_ok(self):
        with patch(SERVICE) as service:
            service.get_priorities.return_value = {"statistics": STATS, "satellites": []}
            response = self.call()
        self.assertEqual(response.status_code, 200)
        service.get_priorities.assert_called_once_with(None)

    def test_invalid_uuid_returns_400(self):
        response = self.call("?satellite=not-a-uuid")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "validation_error")

    def test_unknown_uuid_returns_404(self):
        with patch(SERVICE) as service:
            service.get_priorities.side_effect = SatelliteNotFoundError("x")
            response = self.call(f"?satellite={uuid.uuid4()}")
        self.assertEqual(response.status_code, 404)

    def test_database_error_returns_503(self):
        with patch(SERVICE) as service:
            service.get_priorities.side_effect = DatabaseError("boom")
            response = self.call()
        self.assertEqual(response.status_code, 503)
