from django.apps import apps as django_apps

from apps.integration.models import TepDetail, TepDetailRecord, TepSubmission

# origin_id (production_production_area.id) -> record model ("app.Model"). Resolved through the app
# registry so `integration` does not import `production` or `stamping`.
RECORD_MODELS = {1: "production.ProductionRecord", 2: "stamping.StampingRecord"}


def record_model(origin_id: int):
    return django_apps.get_model(RECORD_MODELS[origin_id])


class TepRepository:
    """Data access for TEP submissions and the production/stamping records they cover."""

    @staticmethod
    def lock_records(origin_id: int, ids, fields) -> dict:
        """{id: row} of the records, locked (select_for_update) for the caller's transaction."""
        return {
            record["id"]: record
            for record in record_model(origin_id).objects.select_for_update().filter(id__in=ids).values(*fields)
        }

    @staticmethod
    def records_by_id_order(origin_id: int, ids, fields):
        return record_model(origin_id).objects.filter(id__in=ids).order_by("id").values(*fields)

    @staticmethod
    def mark_records(origin_id: int, ids, submission) -> None:
        """Marks the records with the submission they were sent in and as processed.
        `update()` skips `TepIntegrationRecord.save`, which would reset both fields."""
        record_model(origin_id).objects.filter(id__in=ids).update(tep_submission=submission, tep_processed=True)

    @staticmethod
    def release_records(origin_id: int, ids) -> None:
        """Returns the records to pending (no submission, not processed)."""
        record_model(origin_id).objects.filter(id__in=ids).update(tep_submission=None, tep_processed=False)

    @staticmethod
    def last_document_number(header: dict):
        """Highest document number of the header's document type / company / operation center,
        read with select_for_update inside the caller's transaction."""
        return (
            TepSubmission.objects.select_for_update()
            .filter(
                document_type_id=header["document_type_id"],
                company_id=header["company_id"],
                operation_center_id=header["operation_center_id"],
            )
            .order_by("-document_number")
            .values_list("document_number", flat=True)
            .first()
        )

    @staticmethod
    def create_submission(**values) -> TepSubmission:
        return TepSubmission.objects.create(**values)

    @staticmethod
    def create_detail(**values) -> TepDetail:
        return TepDetail.objects.create(**values)

    @staticmethod
    def add_detail_records(detail, origin_id: int, record_ids) -> None:
        TepDetailRecord.objects.bulk_create(
            [TepDetailRecord(detail=detail, origin_id=origin_id, record_id=i) for i in record_ids]
        )

    @staticmethod
    def record_ids_by_origin(submission) -> dict:
        ids: dict = {}
        for origin_id, record_id in TepDetailRecord.objects.filter(detail__submission=submission).values_list(
            "origin_id", "record_id"
        ):
            ids.setdefault(origin_id, []).append(record_id)
        return ids
