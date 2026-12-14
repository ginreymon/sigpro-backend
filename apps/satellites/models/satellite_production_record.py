from django.db import models
from apps.common.models.op_reference import OpReference
from apps.common.models.sku_quantity_record import SkuQuantityRecord


class SatelliteProductionRecord(OpReference, SkuQuantityRecord):
    """Production of one SKU of a production order handled by a satellite."""

    satellite = models.ForeignKey(
        "people.EmployeeLocal",
        on_delete=models.PROTECT,
        related_name="satellite_production_records",
    )

    # Quantity still to be collected ("por cobrar").
    pending_collection_quantity = models.DecimalField(max_digits=10, decimal_places=2)

    status = models.ForeignKey(
        "satellites.SatelliteProductionRecordStatus",
        on_delete=models.PROTECT,
        related_name="records",
    )

    class Meta:
        db_table = "satellites_satellite_production_record"
        ordering = ["created_at", "sku_rowid"]

    def __str__(self):
        return f"Satellite {self.satellite_id} | SKU {self.sku_rowid} | status {self.status_id}"
