from rest_framework import serializers

from apps.common.services import id_cipher

MAX_BATCH = 200


class _ResourceField(serializers.ChoiceField):
    default_error_messages = {"invalid_choice": "Recurso inválido."}

    def __init__(self, **kwargs):
        super().__init__(choices=sorted(id_cipher.ALLOWED_RESOURCES), **kwargs)


class IdTokenEncodeSerializer(serializers.Serializer):
    resource = _ResourceField()
    ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1, max_value=id_cipher.MAX_ID),
        allow_empty=False,
        max_length=MAX_BATCH,
    )


class IdTokenDecodeSerializer(serializers.Serializer):
    resource = _ResourceField()
    tokens = serializers.ListField(
        child=serializers.CharField(max_length=512),
        allow_empty=False,
        max_length=MAX_BATCH,
    )
