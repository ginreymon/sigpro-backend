from django.db import models
from core.models import AuditModel

# StampingMachineType.id of CALANDRA (its production is registered in meters).
CALANDRA_MACHINE_TYPE_ID = 4


class StampingMachineType(AuditModel):
    name = models.CharField(max_length=100, unique=True)

    class Meta:
        db_table = "stamping_stamping_machine_type"
        ordering = ['name']

    def __str__(self):
        return self.name
