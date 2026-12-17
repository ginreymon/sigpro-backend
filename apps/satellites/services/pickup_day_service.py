from django.db import transaction

from apps.satellites.repositories.pickup_day_repository import PickupDayRepository


@transaction.atomic
def set_pickup_weekdays(satellite_id, weekdays, user=None):
    """Replaces the weekly pickup days of a satellite, all or nothing."""
    PickupDayRepository.replace(satellite_id, weekdays, user)
