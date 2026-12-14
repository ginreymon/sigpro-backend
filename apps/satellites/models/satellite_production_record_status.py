from django.db import models
from core.models.audit_model import ActiveModel, TimeAuditModel


class SatelliteProductionRecordStatus(TimeAuditModel, ActiveModel):
    """Status catalogue of a satellite production record; rows can be added or
    changed at runtime without touching the code.

    Seed rows (data, not schema): to_send, to_pick_up, in_confection, received.
    """

    code = models.CharField(max_length=30, unique=True)
    name = models.CharField(max_length=60)
    description = models.TextField(null=True, blank=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "satellites_satellite_production_record_status"
        ordering = ["sort_order", "code"]

    def __str__(self):
        return self.name
