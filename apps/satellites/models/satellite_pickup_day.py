from django.db import models
from django.db.models import Q
from core.models.audit_model import TimeAuditModel, UserAuditModel


class Weekday(models.IntegerChoices):
    """ISO weekdays a satellite can be visited on (Monday to Friday only)."""

    MONDAY = 1, "Lunes"
    TUESDAY = 2, "Martes"
    WEDNESDAY = 3, "Miércoles"
    THURSDAY = 4, "Jueves"
    FRIDAY = 5, "Viernes"


class SatellitePickupDay(TimeAuditModel, UserAuditModel):
    """One weekday on which a satellite (people.EmployeeLocal with is_satellite=True) is visited each week."""

    satellite = models.ForeignKey(
        "people.EmployeeLocal",
        on_delete=models.CASCADE,
        related_name="pickup_days",
    )
    weekday = models.PositiveSmallIntegerField(choices=Weekday.choices)

    class Meta:
        db_table = "satellites_pickup_day"
        ordering = ["satellite_id", "weekday"]
        constraints = [
            models.UniqueConstraint(fields=["satellite", "weekday"], name="uq_satellite_pickup_day"),
            models.CheckConstraint(
                condition=Q(weekday__gte=1, weekday__lte=5),
                name="ck_satellite_pickup_day_weekday",
            ),
        ]

    def __str__(self):
        return f"satellite {self.satellite_id} | weekday {self.weekday}"
