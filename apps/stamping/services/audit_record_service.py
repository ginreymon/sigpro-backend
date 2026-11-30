import json
import logging

from django.db import transaction
from rest_framework.exceptions import ValidationError

from apps.common.repositories.op_common_repository import OPCommonRepository
from apps.stamping.models.stamping_machine_type import CALANDRA_MACHINE_TYPE_ID
from apps.stamping.repositories.audit_record_repository import AuditRecordRepository
from apps.stamping.services.op_stamping_service import OPStampingService

logger = logging.getLogger(__name__)

# ERP-derived TP (cutting/stamping) status values exposed to the frontend.
TP_COMPLETED = "completed"
TP_IN_PROGRESS = "in_progress"
TP_PENDING = "pending"
TP_NOT_FOUND = "tp_not_found"
TP_ORDER_NOT_FOUND = "order_not_found"
TP_UNAVAILABLE = "unavailable"


class AuditRecordService:
    """Rules for the stamping audit blocks. Audit records are always handled as a
    whole block per OP (op_number/op_rowid/op_type), never row by row."""

    @staticmethod
    def create_block(validated_data: dict, user) -> list:
        with transaction.atomic():
            return AuditRecordRepository.create_block(
                op_number=validated_data.get("op_number"),
                op_rowid=validated_data.get("op_rowid"),
                op_type=validated_data.get("op_type"),
                total_ordered_quantity=validated_data["total_ordered_quantity"],
                colors=validated_data["colors"],
                user=user,
            )

    @staticmethod
    def replace_block(validated_data: dict, user) -> list:
        """Replaces the whole audit block of an OP (delete + create). A color sent
        without the `audited_meters` key keeps the meters it had, so a partial
        payload never erases previously recorded meters (null clears them)."""
        op_number = validated_data.get("op_number")
        op_rowid = validated_data.get("op_rowid")
        op_type = validated_data.get("op_type")
        # Creating the first block stays allowed; editing an existing one is locked.
        if AuditRecordRepository.block_exists(op_number, op_rowid, op_type):
            AuditRecordService._ensure_unlocked(op_number, op_type)
        with transaction.atomic():
            previous_meters = AuditRecordRepository.meters_by_color(op_number, op_rowid, op_type)
            for entry in validated_data["colors"]:
                if "audited_meters" not in entry:
                    entry["audited_meters"] = previous_meters.get(entry["color"])
            AuditRecordRepository.delete_block(op_number, op_rowid, op_type)
            return AuditRecordService.create_block(validated_data, user)

    @staticmethod
    def delete_block(op_number, op_rowid, op_type) -> None:
        AuditRecordService._ensure_unlocked(op_number, op_type)
        AuditRecordRepository.delete_block(op_number, op_rowid, op_type)

    @staticmethod
    def _ensure_unlocked(op_number, op_type) -> None:
        """An audit can no longer be edited or deleted once the OP has stamping records."""
        if AuditRecordRepository.op_has_stamping_records(op_number, op_type):
            raise ValidationError(
                {
                    "detail": "El registro de producción de esta OP ya inició: "
                              "la auditoría ya no se puede modificar ni eliminar.",
                },
                code="audit_locked",
            )

    @staticmethod
    def confirm_block(op_number, op_rowid, op_type, user):
        """Marks the block as audited. Returns its details, or None when the OP
        has no audit block. CALANDRA orders need meters in every color first."""
        if AuditRecordService._is_calandra(op_type, op_number):
            missing = [
                d.color for d in AuditRecordRepository.block_details(op_number, op_rowid, op_type)
                if d.audited_meters is None
            ]
            if missing:
                raise ValidationError({
                    "audited_meters": "Ingresa los metros de todos los colores antes de aprobar: "
                                      + ", ".join(missing) + ".",
                })
        updated = AuditRecordRepository.mark_audited(op_number, op_rowid, op_type, user)
        if not updated:
            return None
        return AuditRecordRepository.block_details(op_number, op_rowid, op_type)

    @staticmethod
    def _is_calandra(op_type, op_number) -> bool:
        """True when the OP's machine type (same source as production-orders/processes)
        is CALANDRA. Any lookup failure counts as "not CALANDRA" so other machine
        types keep their current approval flow."""
        if op_type is None or op_number is None:
            return False
        try:
            data = OPStampingService.get_ordenes_produccion_proceso_json(op_type, op_number)
        except Exception:
            logger.warning("Machine type lookup failed for %s %s", op_type, op_number, exc_info=True)
            return False
        return bool(data) and data.get("machineTypeId") == CALANDRA_MACHINE_TYPE_ID

    @staticmethod
    def reduce_tp_status(rows) -> str:
        """Status of one TP group (cutting or stamping) from ERP rows only."""
        if not rows:
            return TP_NOT_FOUND
        if all(r.get("isCompleted") for r in rows):
            return TP_COMPLETED
        if sum(r.get("qtyCompleted") or 0 for r in rows) == 0:
            return TP_PENDING
        return TP_IN_PROGRESS

    @staticmethod
    def reduce_tp_tracking(rows):
        """Quantities of one TP group as a single camelCase dict (None when the group has no
        rows). A single row (cutting, CR001) is returned as-is; several stamping work centers
        are summed and complete only when all of them are."""
        if not rows:
            return None
        return {
            "qtyToExecute": sum(r.get("qtyToExecute") or 0 for r in rows),
            "qtyCompleted": sum(r.get("qtyCompleted") or 0 for r in rows),
            "isCompleted": all(r.get("isCompleted") for r in rows),
            "operation": rows[0].get("operation"),
        }

    @staticmethod
    def tracking_payload(tracking):
        """API shape of a tracking dict (snake_case), or None."""
        if not tracking:
            return None
        return {
            "qty_to_execute": tracking.get("qtyToExecute"),
            "qty_completed": tracking.get("qtyCompleted"),
            "is_completed": tracking.get("isCompleted"),
            "operation": tracking.get("operation"),
        }

    @staticmethod
    def tp_statuses(keys) -> dict:
        """Maps each (op_type, op_number) to the cutting/stamping TP status and tracking
        (`cut_tp_status`, `stamping_tp_status`, `cut_tracking`, `stamping_tracking`) using ONE
        SP call. Any failure yields "unavailable" so the audit page never breaks."""
        keys = list(dict.fromkeys(keys))

        def blank(status):
            return {
                "cut_tp_status": status, "stamping_tp_status": status,
                "cut_tracking": None, "stamping_tracking": None,
            }

        result = {key: blank(TP_UNAVAILABLE) for key in keys}
        if not keys:
            return result
        try:
            payload = json.dumps([{"docType": t, "docNumber": int(n)} for t, n in keys])
            entries = OPCommonRepository.get_trazabilidad_op_lote_json(payload) or []
            for entry in entries:
                key = (entry.get("docType"), int(entry.get("docNumber")))
                if key not in result:
                    continue
                if not entry.get("orderFound"):
                    result[key] = blank(TP_ORDER_NOT_FOUND)
                    continue
                cutting, stamping = entry.get("cutting"), entry.get("stamping")
                result[key] = {
                    "cut_tp_status": AuditRecordService.reduce_tp_status(cutting),
                    "stamping_tp_status": AuditRecordService.reduce_tp_status(stamping),
                    "cut_tracking": AuditRecordService.reduce_tp_tracking(cutting),
                    "stamping_tracking": AuditRecordService.reduce_tp_tracking(stamping),
                }
        except Exception:
            logger.warning("TP batch tracking lookup failed", exc_info=True)
            return {key: blank(TP_UNAVAILABLE) for key in keys}
        return result

    @staticmethod
    def status_for_document(op_type, op_number) -> dict:
        """Audit state of an OP, without the per-color detail."""
        audit_record = AuditRecordRepository.find_by_document(op_type, op_number)
        tp = AuditRecordService.tp_statuses([(op_type, op_number)])[(op_type, op_number)]
        cut, stamping = tp["cut_tracking"], tp["stamping_tracking"]
        erp = {
            "cut_tp_status": tp["cut_tp_status"],
            "cut_completed": cut["isCompleted"] if cut else None,
            "cut_tracking": AuditRecordService.tracking_payload(cut),
            "stamping_tp_status": tp["stamping_tp_status"],
            "stamping_completed": stamping["isCompleted"] if stamping else None,
            "stamping_tracking": AuditRecordService.tracking_payload(stamping),
        }

        if not audit_record:
            return {
                "exists": False,
                "is_audited": False,
                "total_ordered_quantity": None,
                "total_audited_quantity": None,
                "matches_total": None,
                **erp,
            }

        return {
            "exists": True,
            "is_audited": audit_record.is_audited,
            "total_ordered_quantity": audit_record.total_ordered_quantity,
            "total_audited_quantity": audit_record.total_audited_quantity,
            "matches_total": audit_record.matches_total,
            **erp,
        }

    @staticmethod
    def audited_ops(search=None):
        return AuditRecordRepository.audited_ops(search)

    @staticmethod
    def attach_cut_tracking(records) -> None:
        """Sets the ERP cutting/stamping TP status and tracking on each record with ONE SP call
        for the whole page (ERP data only, never audit data)."""
        statuses = AuditRecordService.tp_statuses([(r.op_type, r.op_number) for r in records])
        for record in records:
            tp = statuses[(record.op_type, record.op_number)]
            record.cut_tp_status = tp["cut_tp_status"]
            record.stamping_tp_status = tp["stamping_tp_status"]
            record.cut_tracking = tp["cut_tracking"]
            record.stamping_tracking = tp["stamping_tracking"]
