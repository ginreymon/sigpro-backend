from django.db import models
from apps.common.models.op_reference import OpReference
from apps.common.models.sku_quantity_record import SkuQuantityRecord


class SatelliteRecord(OpReference, SkuQuantityRecord):
    """Production of one SKU of a production order handled by a satellite."""

    satellite = models.ForeignKey(
        "people.EmployeeLocal",
        on_delete=models.PROTECT,
        related_name="satellite_records",
    )

    # Quantity whose payment is still pending to be collected from the company ("por cobrar": money, not pick-up).
    pending_to_collect_quantity = models.DecimalField(max_digits=10, decimal_places=2)

    status = models.ForeignKey(
        "satellites.SatelliteRecordStatus",
        on_delete=models.PROTECT,
        related_name="records",
    )

    class Meta:
        db_table = "satellites_satellite_record"
        ordering = ["created_at", "sku_rowid"]

    def __str__(self):
        return f"Satellite {self.satellite_id} | SKU {self.sku_rowid} | status {self.status_id}"
