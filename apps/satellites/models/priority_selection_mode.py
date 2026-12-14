from django.db import models
from django.db.models import Q
from core.models.audit_model import ActiveModel, TimeAuditModel


class PrioritySelectionMode(TimeAuditModel, ActiveModel):
    """How a SKU was picked inside a priority order. Exactly three rows exist
    (COLOR, SIZE, SKU), seeded by migration; the check constraint blocks any other code.
    """

    COLOR = "COLOR"
    SIZE = "SIZE"
    SKU = "SKU"

    code = models.CharField(max_length=30, unique=True)
    name = models.CharField(max_length=60)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "satellites_priority_selection_mode"
        ordering = ["sort_order", "code"]
        constraints = [
            models.CheckConstraint(
                condition=Q(code__in=["COLOR", "SIZE", "SKU"]),
                name="ck_priority_selection_mode_code",
            ),
        ]

    def __str__(self):
        return self.code
