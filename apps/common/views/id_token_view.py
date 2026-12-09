from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.serializers.id_token_serializer import IdTokenDecodeSerializer, IdTokenEncodeSerializer
from apps.common.services import id_cipher
from core.serializers.encoded_id_field import decode_id_param


class _IdTokenBaseView(APIView):
    # Any authenticated user: these endpoints are not tied to a menu option.
    permission_classes = [IsAuthenticated]


class IdTokenEncodeView(_IdTokenBaseView):
    """POST /api/v1/common/id-tokens/encode/  {"resource", "ids": [...]} -> {"tokens": [...]}"""

    def post(self, request):
        serializer = IdTokenEncodeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        resource = serializer.validated_data["resource"]
        tokens = [id_cipher.encode_id(resource, value) for value in serializer.validated_data["ids"]]
        return Response({"tokens": tokens})


class IdTokenDecodeView(_IdTokenBaseView):
    """POST /api/v1/common/id-tokens/decode/  {"resource", "tokens": [...]} -> {"ids": [...]}"""

    def post(self, request):
        serializer = IdTokenDecodeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        resource = serializer.validated_data["resource"]
        ids = [decode_id_param(resource, token) for token in serializer.validated_data["tokens"]]
        return Response({"ids": ids})
