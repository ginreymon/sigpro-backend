from rest_framework.decorators import action
from rest_framework.response import Response
from apps.production.repositories.sku_sam_repository import SkuSamRepository
from apps.production.serializers import SkuItemLocalSerializer, SkuItemReferenceSerializer
from .local_base_model_view import LocalBaseModelViewSet
from core import option_keys as opt


class SkuItemLocalViewSet(LocalBaseModelViewSet):
    write_options = (opt.SEWING_CONFIG,)

    queryset = SkuSamRepository.skus_with_sam()
    serializer_class = SkuItemLocalSerializer

    search_fields = [
        "reference",
        "description",
        "barcode",
        "size",
        "color",
        "sewing",
    ]

    @action(detail=False, methods=["get"], url_path="references")
    def references(self, request):
        base_qs = self.filter_queryset(SkuSamRepository.active_skus())

        queryset = SkuSamRepository.references_of(base_qs)

        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = SkuItemReferenceSerializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = SkuItemReferenceSerializer(queryset, many=True)
        return Response(serializer.data)
