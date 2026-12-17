from rest_framework import serializers

from apps.satellites.models import PrioritySelectionMode


class PrioritySkuPositionSerializer(serializers.Serializer):
    """One SKU and the order number of the grid column that holds it (SKUs of the same column share it)."""

    sku_rowid = serializers.IntegerField()
    position = serializers.IntegerField(min_value=1)


class PrioritySkuSelectionSerializer(serializers.Serializer):
    """The SKUs picked in the grid of one OP, each with the order number of its column."""

    op_rowid = serializers.IntegerField()
    # Selection mode of the OP; omitted or null persists NULL.
    selection_mode = serializers.ChoiceField(
        choices=[PrioritySelectionMode.COLOR, PrioritySelectionMode.SIZE, PrioritySelectionMode.SKU],
        required=False,
        allow_null=True,
    )
    items = PrioritySkuPositionSerializer(many=True, allow_empty=True)

    def validate_items(self, value):
        sku_rowids = [i["sku_rowid"] for i in value]
        if len(set(sku_rowids)) != len(sku_rowids):
            raise serializers.ValidationError("Hay SKU repetidos.")
        return value


class PickupDaysSerializer(serializers.Serializer):
    """Body of PUT /satellites/priorities/<uuid>/pickup-days/."""

    pickup_weekdays = serializers.ListField(child=serializers.IntegerField(min_value=1, max_value=5), allow_empty=True)


class PriorityOrdersSaveSerializer(serializers.Serializer):
    """Body of PUT /satellites/priorities/<uuid>/orders/."""

    version = serializers.IntegerField(min_value=0)  # draft version the client loaded (optimistic lock)
    order = serializers.ListField(child=serializers.IntegerField(), allow_empty=True)  # op_rowid, first = priority 1
    # Optional: also mark this OP's inputs as sent, in the same transaction as the save.
    inputs_sent_op_rowid = serializers.IntegerField(required=False, allow_null=True)
    # Optional: SKU selection per OP; each listed OP gets its SKU column positions rewritten (empty list clears them).
    skus = PrioritySkuSelectionSerializer(many=True, required=False)

    def validate_skus(self, value):
        op_rowids = [s["op_rowid"] for s in value]
        if len(set(op_rowids)) != len(op_rowids):
            raise serializers.ValidationError("Hay OP repetidas.")
        return value
