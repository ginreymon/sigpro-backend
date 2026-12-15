from django.db import models
from apps.common.models.tep_integration_record import TepIntegrationRecord
from apps.common.models.op_work_record import OpWorkRecord
from apps.common.models.sku_quantity_record import SkuQuantityRecord


class ProductionRecord(OpWorkRecord, TepIntegrationRecord, SkuQuantityRecord):
    # sku_rowid and the planned / scrap / rejected quantities come from SkuQuantityRecord.

    # SAM snapshot of the SKU's reference taken when the record was created; never recalculated from the master.
    applied_sam = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)

    class Meta:
        db_table = "production_production_record"
        ordering = [
            "start_time",
            "end_time",
            "sku_rowid",
        ]

    def __str__(self):
        return (
            f"SKU {self.sku_rowid} | "
            f"Session {self.work_session_activity.created_at} | "
            f"Completed {self.completed_quantity}"
        )
