from rest_framework import serializers


class PriorityOrdersSaveSerializer(serializers.Serializer):
    """Body of PUT /satellites/priorities/<uuid>/orders/."""

    version = serializers.IntegerField(min_value=0)  # draft version the client loaded (optimistic lock)
    order = serializers.ListField(child=serializers.IntegerField(), allow_empty=True)  # op_rowid, first = priority 1
