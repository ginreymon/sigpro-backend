from django.utils import timezone

from apps.satellites.models import PriorityList, PriorityOrder, PriorityPublication


class PriorityListRepository:

    @staticmethod
    def get_saved_by_satellite(satellite_ids=None):
        """{satellite_id: {"version", "published_version", "positions": {op_rowid: position},
        "inputs_sent": {op_rowid: bool}}} in two queries."""
        lists = PriorityList.objects.all()
        if satellite_ids is not None:
            lists = lists.filter(satellite_id__in=satellite_ids)
        saved = {
            pl.id: {
                "satellite_id": pl.satellite_id,
                "version": pl.version,
                "published_version": pl.published_version,
                "positions": {},
                "inputs_sent": {},
            }
            for pl in lists
        }
        rows = PriorityOrder.objects.filter(list_id__in=saved.keys(), is_deleted=False).values_list(
            "list_id", "op_rowid", "position", "inputs_sent"
        )
        for list_id, op_rowid, position, inputs_sent in rows:
            saved[list_id]["positions"][op_rowid] = position
            saved[list_id]["inputs_sent"][op_rowid] = inputs_sent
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
    def mark_inputs_sent(satellite_id, op_rowid, user):
        """Sets inputs_sent on the satellite's active order; False when the OP is not in its saved list."""
        updated = PriorityOrder.objects.filter(
            list__satellite_id=satellite_id, op_rowid=op_rowid, is_deleted=False
        ).update(inputs_sent=True, updated_by=user, updated_at=timezone.now())
        return updated > 0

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
