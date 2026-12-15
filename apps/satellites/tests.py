import json
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.db import DatabaseError
from django.test import SimpleTestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.satellites.repositories.satellite_repository import SatelliteRepository
from apps.satellites.serializers.priority_orders_serializer import PriorityOrdersSaveSerializer
from apps.satellites.services.exceptions import (
    PriorityConflictError, PriorityOrderNotFoundError, SatelliteNotFoundError,
)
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


SERVICE_MODULE = "apps.satellites.services.satellite_priorities_service"


def ops_repository(op_rowids):
    payload = {"satellites": [{"satellite_id": 10144, "production_orders": [
        {"op_rowid": r, "document_type": "OP ", "document_number": r} for r in op_rowids
    ]}]}
    return fake_repository(payload)


def fake_list_repository(version=3, published_version=3):
    repo = MagicMock()
    repo.get_or_create_for_update.return_value = SimpleNamespace(version=version, published_version=published_version)
    repo.bump_version.return_value = version + 1
    repo.get_saved_by_satellite.return_value = {}
    repo.get_skus_by_op.return_value = {}
    repo.get_selection_mode_by_op.return_value = {}
    return repo


@patch(f"{SERVICE_MODULE}.transaction", MagicMock())
class SaveOrdersSkusTests(SimpleTestCase):

    def save(self, skus, ops=(1, 2), order=(2, 1), list_repo=None):
        list_repo = list_repo or fake_list_repository()
        result = SatellitePrioritiesService.save_orders(
            UUID_10144, 3, list(order), "user", skus=skus,
            repository=ops_repository(ops), list_repository=list_repo,
        )
        return result, list_repo

    def test_writes_sku_column_positions_after_the_op_order(self):
        items = [{"sku_rowid": 30, "position": 1}, {"sku_rowid": 10, "position": 1}, {"sku_rowid": 20, "position": 2}]
        _, repo = self.save([{"op_rowid": 1, "selection_mode": "SIZE", "items": items}])
        self.assertEqual([c[0] for c in repo.method_calls if c[0] in ("replace_orders", "replace_skus")],
                         ["replace_orders", "replace_skus"])
        repo.replace_skus.assert_called_once_with(repo.get_or_create_for_update.return_value, 1, "SIZE", items, "user")

    def test_without_skus_nothing_is_written_to_the_sku_table(self):
        result, repo = self.save(None)
        repo.replace_skus.assert_not_called()
        self.assertEqual(result["priority_version"], 4)

    def test_missing_selection_mode_is_passed_as_none(self):
        items = [{"sku_rowid": 1, "position": 1}]
        _, repo = self.save([{"op_rowid": 1, "items": items}])
        repo.replace_skus.assert_called_once_with(repo.get_or_create_for_update.return_value, 1, None, items, "user")

    def test_empty_sku_list_clears_the_skus_of_that_op(self):
        _, repo = self.save([{"op_rowid": 1, "selection_mode": "SKU", "items": []}])
        repo.replace_skus.assert_called_once()

    def test_op_outside_the_open_orders_is_rejected_before_writing(self):
        list_repo = fake_list_repository()
        with self.assertRaises(PriorityOrderNotFoundError):
            self.save([{"op_rowid": 99, "selection_mode": "SKU", "items": [{"sku_rowid": 1, "position": 1}]}], list_repo=list_repo)
        list_repo.replace_skus.assert_not_called()
        list_repo.replace_orders.assert_not_called()

    def test_stale_version_writes_no_skus(self):
        list_repo = fake_list_repository(version=5)
        with self.assertRaises(PriorityConflictError):
            self.save([{"op_rowid": 1, "selection_mode": "SKU", "items": [{"sku_rowid": 1, "position": 1}]}], list_repo=list_repo)
        list_repo.replace_skus.assert_not_called()


@patch(f"{SERVICE_MODULE}.transaction", MagicMock())
class PublishSkusSnapshotTests(SimpleTestCase):

    def publish(self, skus_by_op, version=4, published=3, mode_by_op=None):
        list_repo = fake_list_repository(version=version, published_version=published)
        list_repo.get_skus_by_op.return_value = skus_by_op
        list_repo.get_selection_mode_by_op.return_value = mode_by_op or {}
        SatellitePrioritiesService.publish(
            UUID_10144, "user", repository=ops_repository([1, 2]), list_repository=list_repo,
        )
        return list_repo

    def test_snapshot_carries_the_skus_of_each_op(self):
        skus = [{"position": 1, "sku_rowid": 10}]
        repo = self.publish({1: skus}, mode_by_op={1: "COLOR"})
        payload = json.loads(repo.publish.call_args[0][1])
        by_op = {o["op_rowid"]: o for o in payload}
        self.assertEqual(by_op[1]["skus"], skus)
        self.assertEqual(by_op[1]["selection_mode"], "COLOR")
        self.assertEqual(by_op[2]["skus"], [])
        self.assertIsNone(by_op[2]["selection_mode"])
        self.assertEqual({"position", "op_rowid", "op_type", "op_number", "selection_mode", "skus"}, set(payload[0]))

    def test_already_published_version_writes_no_snapshot(self):
        repo = self.publish({}, version=3, published=3)
        repo.publish.assert_not_called()


class SaveSerializerSkusTests(SimpleTestCase):

    def body(self, **extra):
        return PriorityOrdersSaveSerializer(data={"version": 0, "order": [1, 2], **extra})

    def test_skus_are_optional(self):
        self.assertTrue(self.body().is_valid())

    def test_valid_skus(self):
        items = [{"sku_rowid": 3, "position": 1}, {"sku_rowid": 1, "position": 1}, {"sku_rowid": 2, "position": 2}]
        s = self.body(skus=[{"op_rowid": 1, "selection_mode": "SIZE", "items": items}])
        self.assertTrue(s.is_valid(), s.errors)  # SKUs of one column share its position
        self.assertEqual([i["position"] for i in s.validated_data["skus"][0]["items"]], [1, 1, 2])

    def test_duplicate_sku_rowids_rejected(self):
        items = [{"sku_rowid": 1, "position": 1}, {"sku_rowid": 1, "position": 2}]
        self.assertFalse(self.body(skus=[{"op_rowid": 1, "selection_mode": "SKU", "items": items}]).is_valid())

    def test_position_must_be_at_least_one(self):
        items = [{"sku_rowid": 1, "position": 0}]
        self.assertFalse(self.body(skus=[{"op_rowid": 1, "selection_mode": "SKU", "items": items}]).is_valid())

    def test_selection_mode_is_optional_and_nullable(self):
        items = [{"sku_rowid": 1, "position": 1}]
        for sel in ({"op_rowid": 1, "items": items}, {"op_rowid": 1, "selection_mode": None, "items": items}):
            s = self.body(skus=[sel])
            self.assertTrue(s.is_valid(), s.errors)

    def test_unknown_selection_mode_rejected(self):
        self.assertFalse(self.body(skus=[{"op_rowid": 1, "selection_mode": "ROW", "items": [{"sku_rowid": 1, "position": 1}]}]).is_valid())

    def test_same_op_twice_rejected(self):
        item = {"op_rowid": 1, "selection_mode": "SKU", "items": [{"sku_rowid": 1, "position": 1}]}
        self.assertFalse(self.body(skus=[item, item]).is_valid())


class OrderDetailSelectionModeTests(SimpleTestCase):
    """get_order_detail passes the SP's root-level selectionMode through (code, or null when unassigned)."""

    def detail(self, selection_mode):
        repo = MagicMock()
        repo.get_uuid_by_local_id.return_value = {10144: UUID_10144}
        repo.get_op_detail_json.return_value = {"rowId": 1, "sam": 2.8, "selectionMode": selection_mode}
        return SatellitePrioritiesService.get_order_detail(UUID_10144, "PS", 11451, repository=repo), repo

    def test_assigned_selection_mode_is_returned_at_root(self):
        data, repo = self.detail("COLOR")
        self.assertEqual(data["selectionMode"], "COLOR")
        repo.get_op_detail_json.assert_called_once_with("PS", 11451, "300", 10144)

    def test_unassigned_selection_mode_is_null(self):
        data, _ = self.detail(None)
        self.assertIn("selectionMode", data)
        self.assertIsNone(data["selectionMode"])
