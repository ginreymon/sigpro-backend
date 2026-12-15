from django.db import models
from core.models.audit_model import TimeAuditModel, UserAuditModel


class SkuQuantityRecord(TimeAuditModel, UserAuditModel):
    """Common shape of a record of quantities for one SKU: SKU reference,
    planned / scrap / rejected quantities and the standard audit columns.

    New record types should inherit it so these field names stay identical
    across the project. Existing records (ProductionRecord, StampingRecord)
    are intentionally not migrated onto it.
    """

    sku_rowid = models.BigIntegerField()

    planned_quantity = models.DecimalField(max_digits=10, decimal_places=2)
    scrap_quantity = models.DecimalField(max_digits=10, decimal_places=2)
    rejected_quantity = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        abstract = True
