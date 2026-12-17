from apps.satellites.models import SatellitePickupDay


class PickupDayRepository:

    @staticmethod
    def replace(satellite_id, weekdays, user=None):
        """Makes the satellite's pickup days exactly `weekdays`: removes the others, adds the missing ones.

        Rows are plain assignments without history, so removed days are deleted for good (the unique
        (satellite, weekday) constraint would otherwise block re-adding them)."""
        wanted = set(weekdays)
        rows = SatellitePickupDay.objects.filter(satellite_id=satellite_id)
        current = set(rows.values_list("weekday", flat=True))
        rows.exclude(weekday__in=wanted).delete()
        SatellitePickupDay.objects.bulk_create(
            SatellitePickupDay(satellite_id=satellite_id, weekday=day, created_by=user, updated_by=user)
            for day in sorted(wanted - current)
        )
