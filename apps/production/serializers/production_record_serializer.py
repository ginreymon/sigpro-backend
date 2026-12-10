from decimal import Decimal
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from django.utils import timezone
from django.db import transaction
from django.db.models import Sum, F
from apps.production.models.production_record import ProductionRecord
from apps.production.models.reference_sam import ReferenceSam
from apps.production.models.sku_item_local import SkuItemLocal
from apps.production.models.work_session_activity import WorkSessionActivity
from apps.production.models.work_session_activity_employee import WorkSessionActivityEmployee
from apps.common.serializers.op_record_serializer import OpRecordSerializer, to_decimal


QUANTITY_FIELDS = ("completed_quantity", "scrap_quantity", "rejected_quantity")


class ProductionRecordSerializer(OpRecordSerializer):
    server_now = serializers.SerializerMethodField()
    is_paused = serializers.SerializerMethodField()

    class Meta(OpRecordSerializer.Meta):
        model = ProductionRecord
        read_only_fields = [*OpRecordSerializer.Meta.read_only_fields, "server_now", "is_paused", "applied_sam"]

    def get_server_now(self, obj):
        return timezone.now()

    def get_is_paused(self, obj):
        activity = self.context.get("activity")
        if activity is not None:
            return activity.is_paused
        return obj.work_session_activity.is_paused

    def _open_new_activity(self, activity):
        """
        Close all open records and current activity, open a new activity on the same
        module/session, and copy the employee snapshot. Returns the new activity.
        """
        if activity.work_session.is_closed:
            raise ValidationError("La jornada (sesión) de trabajo está cerrada.")

        user = self.context["request"].user

        activity.close()

        new_activity = activity.work_session.work_session_activities.create(
            module=activity.module,
            created_by=user,
        )

        old_employees = activity.employee_snapshots.select_related("employee").all()
        WorkSessionActivityEmployee.objects.bulk_create([
            WorkSessionActivityEmployee(
                work_session_activity=new_activity,
                employee=rel.employee,
                created_by=rel.created_by,
                is_apprentice=rel.is_apprentice,
                worked_minutes_per_hour=rel.worked_minutes_per_hour,
            )
            for rel in old_employees
        ])

        return new_activity

    @staticmethod
    def _quantities(source, current=None):
        """(completed, scrap, rejected) from `source`; a field omitted from a PATCH keeps the value
        of `current` instead of being zeroed. Negative quantities are rejected."""
        values = [to_decimal(source.get(f, getattr(current, f, None))) for f in QUANTITY_FIELDS]
        if any(v < 0 for v in values):
            raise ValidationError({"non_field_errors": "Las cantidades no pueden ser negativas."})
        return values

    @staticmethod
    def _validate_total_within_ordered(sku_rowid, op, ordered, new_quantities, exclude_pk=None):
        """
        Raises if the quantities already recorded for the SKU in the order
        (excluding `exclude_pk` on edit) plus `new_quantities` exceed `ordered`.
        `op` is the record (or validated data) holding op_rowid / op_number / op_type; without an
        op_rowid the order is identified by its number and type instead.
        """
        get = op.get if isinstance(op, dict) else lambda key: getattr(op, key)
        op_filter = (
            {"op_rowid": get("op_rowid")} if get("op_rowid") is not None
            else {"op_number": get("op_number"), "op_type": get("op_type")}
        )
        records = ProductionRecord.objects.filter(sku_rowid=sku_rowid, **op_filter)
        if exclude_pk is not None:
            records = records.exclude(pk=exclude_pk)
        existing_sum = (
            records.aggregate(total=Sum(F("completed_quantity") + F("scrap_quantity") + F("rejected_quantity")))
            ["total"] or Decimal("0")
        )
        new_total = existing_sum + new_quantities
        if new_total > ordered:
            raise ValidationError({
                "non_field_errors": (
                    f"La suma de cantidades ({new_total}) supera la cantidad ordenada ({ordered})."
                )
            })

    @staticmethod
    def _current_reference_sam(sku_rowid):
        """Current master SAM of the SKU's reference (sku -> rowid_item -> ReferenceSam) in one query."""
        return (
            ReferenceSam.objects
            .filter(rowid_item__in=SkuItemLocal.objects.filter(rowid=sku_rowid).values("rowid_item"))
            .values_list("sam", flat=True)
            .first()
        )

    def prepare_create(self, validated_data):
        sam = self._current_reference_sam(validated_data["sku_rowid"])
        if not sam or sam <= 0:
            raise ValidationError({
                "non_field_errors": (
                    "La referencia de este SKU no tiene un SAM válido configurado. "
                    "No se puede registrar producción hasta que se configure."
                )
            })
        validated_data["applied_sam"] = sam

        activity = (
            WorkSessionActivity.objects
            .select_for_update()
            .select_related("work_session")
            .get(pk=validated_data["work_session_activity"].pk)
        )
        validated_data["work_session_activity"] = activity

        if not activity.is_active:
            raise ValidationError("La actividad no está activa.")

        if activity.work_session.is_closed:
            raise ValidationError("La jornada (sesión) de trabajo está cerrada.")

        last_record = activity.production_records.order_by("-start_time").first()

        if last_record is not None and last_record.sku_rowid != validated_data["sku_rowid"]:
            validated_data["work_session_activity"] = self._open_new_activity(activity)

        completed, scrap, rejected = self._quantities(validated_data)
        has_quantities = completed > 0 or scrap > 0 or rejected > 0

        if has_quantities:
            self._validate_total_within_ordered(
                validated_data["sku_rowid"],
                validated_data,
                to_decimal(validated_data["ordered_quantity"]),
                completed + scrap + rejected,
            )

        validated_data["completed_quantity"] = completed
        validated_data["scrap_quantity"] = scrap
        validated_data["rejected_quantity"] = rejected

        return validated_data

    @transaction.atomic
    def update(self, instance, validated_data):
        completed, scrap, rejected = self._quantities(validated_data, instance)
        has_quantities = completed > 0 or scrap > 0 or rejected > 0

        if has_quantities:
            self._validate_total_within_ordered(
                instance.sku_rowid,
                instance,
                instance.ordered_quantity,
                completed + scrap + rejected,
                exclude_pk=instance.pk,
            )

        instance.completed_quantity = completed
        instance.scrap_quantity = scrap
        instance.rejected_quantity = rejected
        instance.save(update_fields=["completed_quantity", "scrap_quantity", "rejected_quantity"])

        return instance
