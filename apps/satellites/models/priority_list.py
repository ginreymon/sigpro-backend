from django.db import models
from core.models.audit_model import TimeAuditModel, UserAuditModel


class PriorityList(TimeAuditModel, UserAuditModel):
    """Priority ordering of the production orders (OPs) of one satellite. One row per satellite."""

    satellite = models.OneToOneField(
        "people.EmployeeLocal",
        on_delete=models.PROTECT,
        related_name="priority_list",
    )

    # Draft edit counter, used as an optimistic lock: the client sends the value it loaded and the save is
    # rejected (409) if it no longer matches, so two users cannot silently overwrite each other.
    # +1 on every saved reorder of the OPs. It is NOT changed by a publish.
    version = models.PositiveIntegerField(default=0)

    # The `version` that was last sent to the satellite ("Enviar prioridades"); NULL = never sent.
    # Set to `version` only on publish. `version > published_version` means there are unsent changes.
    published_version = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        db_table = "satellites_priority_list"

    def __str__(self):
        return f"Priority list of satellite {self.satellite_id} (v{self.version})"
