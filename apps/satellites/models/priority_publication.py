from django.conf import settings
from django.db import models
from core.models.audit_model import TimeAuditModel


class PriorityPublication(TimeAuditModel):
    """Append-only snapshot of the priorities sent to a satellite; never updated or deleted."""

    list = models.ForeignKey(
        "satellites.PriorityList",
        on_delete=models.PROTECT,
        related_name="publications",
    )

    # PriorityList.version at the time of the send; the satellite reads the row matching `published_version`.
    version = models.PositiveIntegerField()

    # JSON of the ordered OPs, each with its ordered SKUs, exactly as sent.
    payload = models.TextField()

    published_at = models.DateTimeField()
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="%(class)s_published",
    )

    class Meta:
        db_table = "satellites_priority_publication"
        ordering = ["list_id", "-version"]
        constraints = [
            models.UniqueConstraint(fields=["list", "version"], name="uq_priority_publication_list_version"),
        ]

    def __str__(self):
        return f"List {self.list_id} | published v{self.version}"
