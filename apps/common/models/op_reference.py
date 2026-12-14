from django.db import models


class OpReference(models.Model):
    """Production order (OP) a record belongs to: identification and ordered / completed quantities.

    Shared by OpWorkRecord (ProductionRecord, StampingRecord) and
    SatelliteProductionRecord so the OP column names stay identical.
    """

    op_rowid = models.BigIntegerField(null=True, blank=True)
    op_number = models.IntegerField(null=True, blank=True)
    op_type = models.CharField(max_length=10, null=True, blank=True)

    ordered_quantity = models.DecimalField(max_digits=10, decimal_places=2)
    completed_quantity = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        abstract = True
