from django.urls import path

from apps.common.views.id_token_view import IdTokenDecodeView, IdTokenEncodeView

urlpatterns = [
    path("id-tokens/encode/", IdTokenEncodeView.as_view(), name="id-tokens-encode"),
    path("id-tokens/decode/", IdTokenDecodeView.as_view(), name="id-tokens-decode"),
]
