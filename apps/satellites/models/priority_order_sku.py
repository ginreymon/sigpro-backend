from django.db import models
from django.db.models import Q
from core.models.audit_model import TimeAuditModel, UserAuditModel


class PriorityOrderSku(TimeAuditModel, UserAuditModel):
    """One SKU (color + size) inside an OP of a priority list (SKU-level ordering, independent of the OP rank)."""

    order = models.ForeignKey(
        "satellites.PriorityOrder",
        on_delete=models.CASCADE,
        related_name="skus",
    )

    # ERP SKU rowid (SkuItemLocal.rowid); it already encodes color and size, so they are not stored here.
    sku_rowid = models.BigIntegerField()

    # How the SKU was selected (COLOR, SIZE or SKU); the default row is looked up by migration/service.
    selection_mode = models.ForeignKey(
        "satellites.PrioritySelectionMode",
        on_delete=models.PROTECT,
        related_name="order_skus",
    )

    # Rank of the SKU inside its OP only (1..M); unrelated to the OP's own position.
    position = models.PositiveIntegerField()

    # Soft delete, same meaning as in PriorityOrder.
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "satellites_priority_order_sku"
        ordering = ["order_id", "position"]
        constraints = [
            models.UniqueConstraint(
                fields=["order", "sku_rowid"],
                condition=Q(is_deleted=False),
                name="uq_priority_order_sku_order_sku",
            ),
            models.UniqueConstraint(
                fields=["order", "position"],
                condition=Q(is_deleted=False),
                name="uq_priority_order_sku_order_position",
            ),
        ]

    def __str__(self):
        return f"SKU {self.sku_rowid} | position {self.position}"
