from decimal import Decimal, InvalidOperation

from apps.production.models import ProductionRecord
from apps.production.repositories.sku_sam_repository import SkuSamRepository
from apps.production.serializers import ProductionRecordSerializer
from apps.production.views.op_record_view import OpRecordViewSet
from core import option_keys as opt


class ProductionRecordViewSet(OpRecordViewSet):
    write_options = (opt.PROD_SHIFT_CYCLES, *opt.SESSION_EDITORS_ADMIN)

    queryset = ProductionRecord.objects.all()
    serializer_class = ProductionRecordSerializer
    module_type = 'production'

    def get_batch_efficiency_lines(self, records) -> list:
        """SAM per record: sku_rowid -> SkuItemLocal.rowid_item -> ReferenceSam."""
        def dec(value):
            try:
                return float(Decimal(str(value or 0)))
            except InvalidOperation:
                return 0.0

        sku_rowids = {r.get('sku_rowid') for r in records if isinstance(r, dict)}
        sam_by_sku = SkuSamRepository.sam_by_sku_rowid(sku_rowids)
        lines = []
        for r in records:
            completed = dec(r.get('completed_quantity'))
            sam = sam_by_sku.get(r.get('sku_rowid'))
            lines.append({
                'sam': float(sam or 0),
                'completed': completed,
                'total': completed + dec(r.get('scrap_quantity')) + dec(r.get('rejected_quantity')),
            })
        return lines
