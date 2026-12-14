from apps.stamping.models.additional_stamping_time import AdditionalStampingTime
from apps.stamping.models.stamping_reference_sam import StampingReferenceSam


class StampingRecordRepository:
    """Lookups the stamping record batch endpoints need to value their records."""

    @staticmethod
    def standard_minutes_by_additional_time(ids) -> dict:
        """{AdditionalStampingTime id: standard_time_minutes}."""
        return dict(
            AdditionalStampingTime.objects.filter(id__in=ids).values_list("id", "standard_time_minutes")
        )

    @staticmethod
    def sam_by_reference_id(ids) -> dict:
        """{StampingReferenceSam id: sam}; None ids are ignored."""
        return dict(
            StampingReferenceSam.objects.filter(id__in=[x for x in ids if x is not None])
            .values_list("id", "sam")
        )
