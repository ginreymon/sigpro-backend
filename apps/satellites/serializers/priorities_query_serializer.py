from rest_framework import serializers


class PrioritiesQuerySerializer(serializers.Serializer):
    """Query string of GET /satellites/priorities/. `satellite` is a satellite public UUID;
    `mine` restricts the result to the satellite linked to the logged-in user."""

    satellite = serializers.UUIDField(required=False)
    mine = serializers.BooleanField(required=False, default=False)
