from rest_framework import serializers


class PrioritiesQuerySerializer(serializers.Serializer):
    """Query string of GET /satellites/priorities/. `satellite` is a satellite public UUID."""

    satellite = serializers.UUIDField(required=False)
