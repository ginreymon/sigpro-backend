from django.db import models
from django.utils import timezone
from core.models.audit_model import TimeAuditModel, UserAuditModel
from apps.common.models.op_reference import OpReference


class OpWorkRecord(OpReference, TimeAuditModel, UserAuditModel):
    """Common work data of the records of a production order
    (ProductionRecord and StampingRecord): work session activity, order
    identification and quantities (from OpReference) and times.

    `related_name` uses `app_label` to keep `production_records` /
    `stamping_records` without declaring the FK in each child.

    It must be inherited together with `TepIntegrationRecord` (common/models/tep_integration_record.py), before it:
    `close()` calls `save()`, which resolves to `TepIntegrationRecord.save` (TEP reset).
    """

    work_session_activity = models.ForeignKey(
        "production.WorkSessionActivity",
        on_delete=models.CASCADE,
        related_name="%(app_label)s_records",
    )

    start_time = models.DateTimeField(auto_now_add=True)
    end_time = models.DateTimeField(null=True, blank=True)

    class Meta:
        abstract = True

    def close(self):
        if self.end_time:
            return
        self.end_time = timezone.now()
        self.save(update_fields=["end_time"])
