from django.db.models import Max, Min, OuterRef, Subquery

from apps.production.models import ReferenceSam, SkuItemLocal


def _reference_sam_subquery(field: str):
    return Subquery(ReferenceSam.objects.filter(rowid_item=OuterRef("rowid_item")).values(field)[:1])


class SkuSamRepository:
    """Data access for SKUs (SkuItemLocal) and their reference SAM (ReferenceSam)."""

    @staticmethod
    def skus_with_sam():
        """Active SKUs annotated with the SAM value/id of their reference."""
        return SkuItemLocal.objects.filter(is_deleted=False).annotate(
            sam_value=_reference_sam_subquery("sam"),
            sam_id=_reference_sam_subquery("id"),
        )

    @staticmethod
    def active_skus():
        return SkuItemLocal.objects.filter(is_deleted=False)

    @staticmethod
    def references_of(skus_queryset):
        """One row per reference (rowid_item) out of a SKU queryset, with its SAM."""
        return (
            skus_queryset
            .order_by()
            .values("rowid_item")
            .annotate(
                id=Min("rowid_item"),
                reference=Max("reference"),
                description=Max("description"),
                inv_type=Max("inv_type"),
                inventory_unit=Max("inventory_unit"),
                order_unit=Max("order_unit"),
                packing_unit=Max("packing_unit"),
                replenishment_time=Max("replenishment_time"),
                lot_size=Max("lot_size"),
                safety_stock=Max("safety_stock"),
                status=Max("status"),
                sku_status=Max("sku_status"),
                cost=Max("cost"),
                suggested_price=Max("suggested_price"),
                brand=Max("brand"),
                line=Max("line"),
                group=Max("group"),
                subgroup=Max("subgroup"),
                classification=Max("classification"),
                sewing=Max("sewing"),
                print_design=Max("print_design"),
                license=Max("license"),
                collection=Max("collection"),
                world=Max("world"),
                channel=Max("channel"),
                promotion=Max("promotion"),
                priority=Max("priority"),
                pieces_per_set=Max("pieces_per_set"),
                sam_value=_reference_sam_subquery("sam"),
                sam_id=_reference_sam_subquery("id"),
            )
            .order_by("rowid_item")
        )

    @staticmethod
    def sam_by_sku_rowid(sku_rowids) -> dict:
        """{sku rowid: reference SAM} for the given SKU rowids (sku -> rowid_item -> ReferenceSam)."""
        rowid_item_by_sku = dict(
            SkuItemLocal.objects.filter(rowid__in=[x for x in sku_rowids if x is not None])
            .values_list("rowid", "rowid_item")
        )
        sam_by_item = dict(
            ReferenceSam.objects.filter(rowid_item__in=set(rowid_item_by_sku.values()))
            .values_list("rowid_item", "sam")
        )
        return {sku: sam_by_item.get(item) for sku, item in rowid_item_by_sku.items()}

    @staticmethod
    def find_sam(sku_rowid):
        """SAM of the SKU's reference as a float, or None when the SKU or its SAM does not exist."""
        sku = SkuItemLocal.objects.filter(rowid=sku_rowid).values("rowid_item").first()
        if not sku:
            return None
        ref_sam = ReferenceSam.objects.filter(rowid_item=sku["rowid_item"]).values("sam").first()
        return float(ref_sam["sam"]) if ref_sam else None

    @staticmethod
    def find_reference_sam(rowid_item):
        return ReferenceSam.objects.filter(rowid_item=rowid_item).first()
