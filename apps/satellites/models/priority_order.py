from django.db import models
from django.db.models import Q
from core.models.audit_model import TimeAuditModel, UserAuditModel


class PriorityOrder(TimeAuditModel, UserAuditModel):
    """One OP inside the priority list of a satellite (OP-level ordering)."""

    list = models.ForeignKey(
        "satellites.PriorityList",
        on_delete=models.CASCADE,
        related_name="orders",
    )

    op_rowid = models.BigIntegerField()  # unique ERP key of the OP (document_id repeats across OPs)
    op_type = models.CharField(max_length=10, null=True, blank=True)
    op_number = models.IntegerField(null=True, blank=True)

    # Rank of the OP in the satellite's list: 1 = highest priority, N = lowest.
    # The save rewrites all positions from the received array, so they always stay 1..N without gaps.
    position = models.PositiveIntegerField()

    # Same optimistic lock as PriorityList.version, but only for the SKU ordering of THIS OP, so reordering
    # the SKUs of one OP never conflicts with the OP ordering or with the SKUs of another OP.
    sku_version = models.PositiveIntegerField(default=0)

    # How the SKUs of this OP were selected in the grid (COLOR, SIZE or SKU); NULL when none was chosen.
    selection_mode = models.ForeignKey(
        "satellites.PrioritySelectionMode",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="orders",
    )

    # Set once the supplies (inputs) of this OP were sent to the satellite; kept while the row is revived.
    inputs_sent = models.BooleanField(default=False)
    # When the supplies were first sent (UTC); kept on repeated sends. Null for OPs flagged before this column existed.
    inputs_sent_at = models.DateTimeField(null=True, blank=True)

    # Soft delete: set when the OP leaves the satellite's open orders (status 0-2). The unique constraints
    # ignore deleted rows, so their position is freed and the OP can come back later.
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "satellites_priority_order"
        ordering = ["list_id", "position"]
        constraints = [
            models.UniqueConstraint(
                fields=["list", "op_rowid"],
                condition=Q(is_deleted=False),
                name="uq_priority_order_list_op",
            ),
            models.UniqueConstraint(
                fields=["list", "position"],
                condition=Q(is_deleted=False),
                name="uq_priority_order_list_position",
            ),
        ]

    def __str__(self):
        return f"OP {self.op_type} {self.op_number} | position {self.position}"
