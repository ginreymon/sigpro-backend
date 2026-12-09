from django.conf import settings
from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from apps.common.services import id_cipher

INVALID_ID_MESSAGE = "Identificador inválido."


def decode_id_param(resource: str, token) -> int:
    """Decodes an encrypted id received in a URL/body into the real id.

    Raises the project's ValidationError (400, standard envelope) with a generic
    message for any failure. While ID_CIPHER_ACCEPT_LEGACY_IDS is on, a plain
    positive integer (int or digit string) is also accepted (transition period).
    """
    if getattr(settings, "ID_CIPHER_ACCEPT_LEGACY_IDS", False):
        if isinstance(token, int) and not isinstance(token, bool) and id_cipher.is_valid_id(token):
            return token
        if isinstance(token, str) and token.isascii() and token.isdigit() and id_cipher.is_valid_id(int(token)):
            return int(token)
    try:
        return id_cipher.decode_id(resource, token)
    except (id_cipher.InvalidIdToken, id_cipher.UnknownResource):
        raise ValidationError(INVALID_ID_MESSAGE)


class EncodedIdField(serializers.Field):
    """Serializer field: represents an id as an encrypted token and parses it back.

    Usage: EncodedIdField(resource="satellite", source="id")
    """

    default_error_messages = {"invalid": INVALID_ID_MESSAGE}

    def __init__(self, resource: str, **kwargs):
        if resource not in id_cipher.ALLOWED_RESOURCES:
            raise ValueError("Unknown id-cipher resource.")
        self.resource = resource
        super().__init__(**kwargs)

    def to_representation(self, value):
        return id_cipher.encode_id(self.resource, int(value))

    def to_internal_value(self, data):
        try:
            return decode_id_param(self.resource, data)
        except ValidationError:
            self.fail("invalid")
