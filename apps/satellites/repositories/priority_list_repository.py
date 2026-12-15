from django.db import DatabaseError
from django.db.models import F
from django.utils import timezone

from apps.satellites.models import (
    PriorityList, PriorityOrder, PriorityOrderSku, PriorityPublication, PrioritySelectionMode,
)


class PriorityListRepository:

    @staticmethod
    def get_saved_by_satellite(satellite_ids=None):
        """{satellite_id: {"version", "published_version", "positions": {op_rowid: position}}} in two queries."""
        lists = PriorityList.objects.all()
        if satellite_ids is not None:
            lists = lists.filter(satellite_id__in=satellite_ids)
        saved = {
            pl.id: {
                "satellite_id": pl.satellite_id,
                "version": pl.version,
                "published_version": pl.published_version,
                "positions": {},
            }
            for pl in lists
        }
        rows = PriorityOrder.objects.filter(list_id__in=saved.keys(), is_deleted=False).values_list(
            "list_id", "op_rowid", "position"
        )
        for list_id, op_rowid, position in rows:
            saved[list_id]["positions"][op_rowid] = position
        return {entry["satellite_id"]: entry for entry in saved.values()}

    @staticmethod
    def get_or_create_for_update(satellite_id, user):
        """Locks the satellite's list row for the duration of the transaction (created on first save)."""
        PriorityList.objects.get_or_create(satellite_id=satellite_id, defaults={"created_by": user})
        return PriorityList.objects.select_for_update().get(satellite_id=satellite_id)

    @staticmethod
    def replace_orders(priority_list, ordered_ops, user):
        """Rewrites positions 1..N for `ordered_ops` [(op_rowid, op_type, op_number)]; other active rows are soft-deleted.

        Positions are freed first (soft delete of every active row) because of the unique (list, position)
        constraint, then each OP gets its row back (revived when it was deleted before, created otherwise).
        """
        now = timezone.now()
        existing = {o.op_rowid: o for o in PriorityOrder.objects.filter(list=priority_list)}
        PriorityOrder.objects.filter(list=priority_list, is_deleted=False).update(
            is_deleted=True, deleted_at=now, updated_by=user
        )
        for position, (op_rowid, op_type, op_number) in enumerate(ordered_ops, start=1):
            order = existing.get(op_rowid)
            if order is None:
                PriorityOrder.objects.create(
                    list=priority_list, op_rowid=op_rowid, op_type=op_type, op_number=op_number,
                    position=position, created_by=user, updated_by=user,
                )
                continue
            order.op_type, order.op_number, order.position = op_type, op_number, position
            order.is_deleted, order.deleted_at, order.updated_by = False, None, user
            order.save()

    @staticmethod
    def replace_skus(priority_list, op_rowid, selection_mode, items, user):
        """Rewrites the SKU rows of the OP's active order from `items` [{sku_rowid, position}]; bumps `sku_version`.

        `selection_mode` (COLOR|SIZE|SKU or None) is stored on the order itself; None persists NULL.
        `position` is the order number of the grid column holding the SKU, so several SKUs may share it. Active rows
        are soft-deleted first (SKUs no longer selected stay deleted), then each SKU is revived or created.
        The caller holds the list lock, so this is race-free.
        """
        mode = None
        if selection_mode is not None:
            mode = PrioritySelectionMode.objects.filter(code=selection_mode, is_active=True).first()
            if mode is None:  # seeded by migration 0003; a missing row is a deployment problem, not a client error
                raise DatabaseError(f"Selection mode {selection_mode} is missing or inactive")
        order = PriorityOrder.objects.get(list=priority_list, op_rowid=op_rowid, is_deleted=False)
        now = timezone.now()
        existing = {s.sku_rowid: s for s in PriorityOrderSku.objects.filter(order=order)}
        PriorityOrderSku.objects.filter(order=order, is_deleted=False).update(
            is_deleted=True, deleted_at=now, updated_by=user
        )
        for item in items:
            sku_rowid, position = item["sku_rowid"], item["position"]
            sku = existing.get(sku_rowid)
            if sku is None:
                PriorityOrderSku.objects.create(
                    order=order, sku_rowid=sku_rowid, position=position, created_by=user, updated_by=user,
                )
                continue
            sku.position = position
            sku.is_deleted, sku.deleted_at, sku.updated_by = False, None, user
            sku.save()
        PriorityOrder.objects.filter(pk=order.pk).update(
            selection_mode=mode, sku_version=F("sku_version") + 1, updated_by=user, updated_at=now
        )

    @staticmethod
    def get_skus_by_op(priority_list):
        """{op_rowid: [{"position", "sku_rowid"}]} of the list's active OPs, ordered by column position."""
        rows = PriorityOrderSku.objects.filter(
            order__list=priority_list, order__is_deleted=False, is_deleted=False
        ).order_by("order_id", "position", "sku_rowid").values_list("order__op_rowid", "position", "sku_rowid")
        result = {}
        for op_rowid, position, sku_rowid in rows:
            result.setdefault(op_rowid, []).append({"position": position, "sku_rowid": sku_rowid})
        return result

    @staticmethod
    def get_selection_mode_by_op(priority_list):
        """{op_rowid: "COLOR"|"SIZE"|"SKU"} of the list's active OPs that have a selection mode."""
        return dict(
            PriorityOrder.objects.filter(list=priority_list, is_deleted=False, selection_mode__isnull=False)
            .values_list("op_rowid", "selection_mode__code")
        )

    @staticmethod
    def mark_inputs_sent(satellite_id, op_rowid, user):
        """Sets inputs_sent on the satellite's active order; False when the OP is not in its saved list.

        The send date is stamped once: a repeated send keeps the first one.
        """
        orders = PriorityOrder.objects.filter(list__satellite_id=satellite_id, op_rowid=op_rowid, is_deleted=False)
        now = timezone.now()
        orders.filter(inputs_sent_at__isnull=True).update(inputs_sent_at=now)
        return orders.update(inputs_sent=True, updated_by=user, updated_at=now) > 0

    @staticmethod
    def bump_version(priority_list, user):
        priority_list.version += 1
        priority_list.updated_by = user
        priority_list.save(update_fields=["version", "updated_by", "updated_at"])
        return priority_list.version

    @staticmethod
    def publish(priority_list, payload_json, user):
        PriorityPublication.objects.create(
            list=priority_list, version=priority_list.version, payload=payload_json,
            published_at=timezone.now(), published_by=user,
        )
        priority_list.published_version = priority_list.version
        priority_list.updated_by = user
        priority_list.save(update_fields=["published_version", "updated_by", "updated_at"])
