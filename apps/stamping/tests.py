from unittest.mock import patch

from django.test import SimpleTestCase
from rest_framework.exceptions import ValidationError

from apps.stamping.serializers.audit_record_serializer import (
    OpBlockParamsSerializer,
    OpDocumentParamsSerializer,
    validate_query_params,
)
from apps.stamping.services.audit_record_service import AuditRecordService

REPOSITORY = "apps.stamping.services.audit_record_service.AuditRecordRepository"


class AuditQueryParamsTests(SimpleTestCase):

    def test_block_params_missing_are_reported_per_field(self):
        with self.assertRaises(ValidationError) as ctx:
            validate_query_params(OpBlockParamsSerializer, {})
        self.assertEqual(
            {field: str(message) for field, message in ctx.exception.detail.items()},
            {
                "op_number": "Este parámetro es obligatorio.",
                "op_rowid": "Este parámetro es obligatorio.",
                "op_type": "Este parámetro es obligatorio.",
            },
        )

    def test_block_params_are_converted_to_int(self):
        params = validate_query_params(
            OpBlockParamsSerializer, {"op_number": "40497", "op_rowid": "12", "op_type": "OP"}
        )
        self.assertEqual(params, {"op_number": 40497, "op_rowid": 12, "op_type": "OP"})

    def test_document_number_must_be_an_integer(self):
        with self.assertRaises(ValidationError) as ctx:
            validate_query_params(OpDocumentParamsSerializer, {"docType": "OP", "docNumber": "abc"})
        self.assertEqual(str(ctx.exception.detail["docNumber"]), "Debe ser un número entero.")


class AuditRecordServiceTests(SimpleTestCase):

    @patch(REPOSITORY)
    def test_confirm_block_returns_none_when_op_has_no_block(self, repository):
        repository.mark_audited.return_value = 0
        self.assertIsNone(AuditRecordService.confirm_block(1, 2, "OP", user="u"))
        repository.block_details.assert_not_called()

    @patch(REPOSITORY)
    def test_confirm_block_returns_details_when_marked(self, repository):
        repository.mark_audited.return_value = 1
        result = AuditRecordService.confirm_block(1, 2, "OP", user="u")
        repository.mark_audited.assert_called_once_with(1, 2, "OP", "u")
        self.assertIs(result, repository.block_details.return_value)

    @patch(REPOSITORY)
    def test_status_for_unknown_document(self, repository):
        repository.find_by_document.return_value = None
        status = AuditRecordService.status_for_document("OP", 40346)
        self.assertEqual(status["exists"], False)
        self.assertEqual(status["is_audited"], False)
        self.assertIsNone(status["matches_total"])

    @patch(REPOSITORY)
    def test_replace_block_deletes_then_creates(self, repository):
        data = {"op_number": 1, "op_rowid": 2, "op_type": "OP", "total_ordered_quantity": 10, "colors": []}
        calls = []
        repository.delete_block.side_effect = lambda *a: calls.append("delete")
        repository.create_block.side_effect = lambda **kw: calls.append("create") or []

        with patch("apps.stamping.services.audit_record_service.transaction"):
            AuditRecordService.replace_block(data, user="u")

        self.assertEqual(calls, ["delete", "create"])


LOTE = "apps.stamping.services.audit_record_service.OPCommonRepository.get_trazabilidad_op_lote_json"


def _row(code, done, total, completed, operation="OP"):
    return {
        "workCenterCode": code, "operation": operation,
        "qtyToExecute": total, "qtyCompleted": completed, "isCompleted": done,
    }


def _entry(number, cutting, stamping, found=True):
    return {
        "docType": "OP", "docNumber": number, "orderFound": found,
        "cutting": cutting, "stamping": stamping,
    }


class TpStatusTests(SimpleTestCase):
    """ERP-only cutting/stamping TP status from the batch traceability SP (mocked)."""

    def _statuses(self, entries, keys):
        with patch(LOTE, return_value=entries):
            return AuditRecordService.tp_statuses(keys)

    def test_completed_in_progress_pending_and_missing_tp(self):
        entries = [
            _entry(1, [_row("CR001", True, 10, 10)], [_row("E1", True, 10, 10)]),
            _entry(2, [_row("CR001", False, 10, 4)], [_row("E1", False, 10, 0)]),
            _entry(3, [_row("CR001", False, 10, 0)], []),
        ]
        result = self._statuses(entries, [("OP", 1), ("OP", 2), ("OP", 3)])
        self.assertEqual(result[("OP", 1)]["cut_tp_status"], "completed")
        self.assertEqual(result[("OP", 1)]["stamping_tp_status"], "completed")
        self.assertEqual(result[("OP", 2)]["cut_tp_status"], "in_progress")
        self.assertEqual(result[("OP", 2)]["stamping_tp_status"], "pending")
        self.assertEqual(result[("OP", 3)]["cut_tp_status"], "pending")
        self.assertEqual(result[("OP", 3)]["stamping_tp_status"], "tp_not_found")
        self.assertIsNone(result[("OP", 3)]["stamping_tracking"])

    def test_multiple_stamping_centers_complete_only_when_all_are(self):
        stamping = [_row("E1", True, 5, 5), _row("E2", False, 5, 0)]
        result = self._statuses([_entry(1, [], stamping)], [("OP", 1)])[("OP", 1)]
        self.assertEqual(result["stamping_tp_status"], "in_progress")
        self.assertEqual(result["stamping_tracking"]["qtyToExecute"], 10)
        self.assertEqual(result["stamping_tracking"]["qtyCompleted"], 5)
        self.assertFalse(result["stamping_tracking"]["isCompleted"])

    def test_invalid_order_is_not_reported_as_missing_tp(self):
        result = self._statuses([_entry(9, [], [], found=False)], [("OP", 9)])[("OP", 9)]
        self.assertEqual(result["cut_tp_status"], "order_not_found")
        self.assertEqual(result["stamping_tp_status"], "order_not_found")

    def test_erp_failure_is_unavailable_and_does_not_raise(self):
        with patch(LOTE, side_effect=RuntimeError("erp down")):
            result = AuditRecordService.tp_statuses([("OP", 1), ("OP", 2)])
        for value in result.values():
            self.assertEqual(value["cut_tp_status"], "unavailable")
            self.assertEqual(value["stamping_tp_status"], "unavailable")
            self.assertIsNone(value["cut_tracking"])

    def test_one_sp_call_for_the_whole_page(self):
        entries = [_entry(n, [_row("CR001", True, 1, 1)], []) for n in (1, 2, 3)]
        with patch(LOTE, return_value=entries) as sp:
            AuditRecordService.tp_statuses([("OP", 1), ("OP", 2), ("OP", 3)])
        self.assertEqual(sp.call_count, 1)

    def test_status_for_document_exposes_cut_and_stamping_fields(self):
        entries = [_entry(1, [_row("CR001", True, 10, 10, "CORTE")], [_row("E1", False, 8, 3)])]
        with patch(LOTE, return_value=entries), patch(REPOSITORY) as repo:
            repo.find_by_document.return_value = None
            data = AuditRecordService.status_for_document("OP", 1)
        self.assertEqual(data["cut_tp_status"], "completed")
        self.assertTrue(data["cut_completed"])
        self.assertEqual(data["cut_tracking"]["operation"], "CORTE")
        self.assertEqual(data["stamping_tp_status"], "in_progress")
        self.assertFalse(data["stamping_completed"])
        self.assertEqual(data["stamping_tracking"]["qty_completed"], 3)
