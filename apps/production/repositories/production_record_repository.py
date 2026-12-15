from apps.production.models.production_record import ProductionRecord


class ProductionRecordRepository:
    """Data access for production records."""

    @staticmethod
    def records_of_op_sku(sku_rowid, op_number, op_type) -> list:
        """Every record of the OP and SKU (ProductionRecord has no soft-delete/cancel flag),
        with their module and employees loaded: 2 queries in total."""
        return list(
            ProductionRecord.objects.filter(sku_rowid=sku_rowid, op_number=op_number, op_type=op_type)
            .select_related("work_session_activity__module")
            .prefetch_related("work_session_activity__employee_snapshots__employee")
            .order_by("start_time", "id")
        )
