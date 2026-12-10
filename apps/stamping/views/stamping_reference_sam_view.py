from django.db import IntegrityError
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from core.views.base_model_view import BaseModelViewSet
from apps.production.models import SkuItemLocal
from apps.stamping.models import StampingReferenceSam
from apps.stamping.serializers import StampingReferenceSamSerializer
from core import option_keys as opt


class StampingReferenceSamViewSet(BaseModelViewSet):
    write_options = (opt.MACHINES_CONFIG,)

    queryset = StampingReferenceSam.objects.annotate(
        reference=SkuItemLocal.reference_subquery(),
    )
    serializer_class = StampingReferenceSamSerializer
    search_fields = ["reference_code", "reference"]

    def perform_create(self, serializer):
        try:
            super().perform_create(serializer)
        except IntegrityError:
            raise self._duplicate_reference_error()

    def perform_update(self, serializer):
        try:
            super().perform_update(serializer)
        except IntegrityError:
            raise self._duplicate_reference_error()

    @staticmethod
    def _duplicate_reference_error():
        # Race on the unique reference_code: the serializer check passed but the DB rejected it.
        # The DRF exception handler wraps this in the {detail, code, errors} envelope (400).
        return ValidationError({'reference_code': ['Ya existe una referencia con este código.']})

    def _serializer_context_with_skus(self, objs):
        rowid_items = {obj.rowid_item for obj in objs}
        context = self.get_serializer_context()
        context['sku_map'] = SkuItemLocal.map_by_rowid_item(rowid_items)
        return context

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        objs = page if page is not None else queryset
        serializer = self.get_serializer(
            objs, many=True, context=self._serializer_context_with_skus(objs)
        )
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return Response(serializer.data)

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(
            instance, context=self._serializer_context_with_skus([instance])
        )
        return Response(serializer.data)
