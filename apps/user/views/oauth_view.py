from django.conf import settings
from django.contrib.auth.models import update_last_login
from django.http import HttpResponseRedirect
from django.middleware.csrf import get_token
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from apps.user.services import oauth_service
from apps.user.views.auth_view import _set_refresh_cookie, build_refresh_token

# Binds the flow to the browser that started it (the state alone could be replayed by another).
_STATE_COOKIE = "oauth_state"
_STATE_COOKIE_PATH = "/api/v1/auth/oauth/"


def _require_enabled(provider: str):
    if not oauth_service.is_enabled(provider):
        raise NotFound()


def _back_to_login(**params):
    response = HttpResponseRedirect(oauth_service.frontend_login_url(**params))
    response.delete_cookie(_STATE_COOKIE, path=_STATE_COOKIE_PATH)
    return response


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def oauth_providers(request):
    """Which social logins are enabled; the login page shows only those buttons."""
    return Response(oauth_service.enabled_providers())


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def oauth_start(request, provider):
    _require_enabled(provider)
    url, state = oauth_service.begin(provider)
    response = HttpResponseRedirect(url)
    response.set_cookie(
        _STATE_COOKIE,
        state,
        max_age=oauth_service.STATE_TTL_SECONDS,
        httponly=True,
        secure=settings.REFRESH_COOKIE_SECURE,
        samesite="Lax",  # the provider sends the browser back with a top-level GET
        path=_STATE_COOKIE_PATH,
    )
    return response


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def oauth_callback(request, provider):
    _require_enabled(provider)
    if request.query_params.get("error"):
        return _back_to_login(oauth_error="access_denied")

    try:
        user = oauth_service.complete(
            provider,
            request.query_params.get("code", ""),
            request.query_params.get("state", ""),
            request.COOKIES.get(_STATE_COOKIE, ""),
        )
    except oauth_service.OAuthError as exc:
        return _back_to_login(oauth_error=exc.code)

    # Same refresh cookie as the password login. The page then calls token/refresh to get
    # the access token, so no token ever travels in a URL.
    update_last_login(None, user)  # only a successful OAuth login reaches this point
    response = _back_to_login(oauth="ok")
    _set_refresh_cookie(response, str(build_refresh_token(user)))
    get_token(request._request)  # makes the CSRF middleware set the csrftoken cookie
    return response
