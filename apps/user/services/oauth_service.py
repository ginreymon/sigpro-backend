"""Google / Microsoft login (OpenID Connect, Authorization Code flow with PKCE).

Django runs the whole flow and issues SIGPRO's own JWT; the provider only proves who the
person is. The ID token is fully validated (signature, issuer, audience, expiry, nonce) and
the user is matched through the *verified* email to an already registered, active SIGPRO
user. Users are never created here and no credential is touched.

Per-login state (state, nonce, PKCE verifier) lives for a few minutes in the shared ``otp``
cache and is single use, so no table is needed.
"""
import base64
import hashlib
import hmac
import logging
import secrets
from urllib.parse import urlencode

import jwt
import requests
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import caches

logger = logging.getLogger(__name__)

STATE_TTL_SECONDS = 600
HTTP_TIMEOUT = 15
# Microsoft tenants that accept accounts from outside the company: never allowed.
_OPEN_TENANTS = {"", "common", "organizations", "consumers"}

_jwks_clients: dict[str, jwt.PyJWKClient] = {}


class OAuthError(Exception):
    """``code`` is shown to the frontend as ?oauth_error=<code>; never include details."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _provider_config(provider: str) -> dict | None:
    if provider == "google":
        return {
            "enabled": settings.GOOGLE_LOGIN_ENABLED,
            "client_id": settings.GOOGLE_CLIENT_ID,
            "client_secret": settings.GOOGLE_CLIENT_SECRET,
            "authorize_url": "https://accounts.google.com/o/oauth2/v2/auth",
            "token_url": "https://oauth2.googleapis.com/token",
            "jwks_url": "https://www.googleapis.com/oauth2/v3/certs",
            "issuer": ["https://accounts.google.com", "accounts.google.com"],
            "scope": "openid email",
        }
    if provider == "microsoft":
        tenant = settings.MICROSOFT_TENANT_ID
        base = f"https://login.microsoftonline.com/{tenant}"
        return {
            "enabled": settings.MICROSOFT_LOGIN_ENABLED and tenant.lower() not in _OPEN_TENANTS,
            "client_id": settings.MICROSOFT_LOGIN_CLIENT_ID,
            "client_secret": settings.MICROSOFT_LOGIN_CLIENT_SECRET,
            "authorize_url": f"{base}/oauth2/v2.0/authorize",
            "token_url": f"{base}/oauth2/v2.0/token",
            "jwks_url": f"{base}/discovery/v2.0/keys",
            "issuer": f"{base}/v2.0",
            "tenant": tenant,
            "scope": "openid email profile",
        }
    return None


def is_enabled(provider: str) -> bool:
    cfg = _provider_config(provider)
    return bool(
        cfg
        and cfg["enabled"]
        and cfg["client_id"]
        and cfg["client_secret"]
        and settings.OAUTH_REDIRECT_BASE
        and settings.OAUTH_FRONTEND_URL
    )


def enabled_providers() -> dict:
    return {p: is_enabled(p) for p in ("google", "microsoft")}


def redirect_uri(provider: str) -> str:
    return f"{settings.OAUTH_REDIRECT_BASE.rstrip('/')}/api/v1/auth/oauth/{provider}/callback/"


def frontend_login_url(**params) -> str:
    base = f"{settings.OAUTH_FRONTEND_URL.rstrip('/')}/login"
    return f"{base}?{urlencode(params)}" if params else base


def _cache():
    return caches["otp"]


def begin(provider: str) -> tuple[str, str]:
    """Returns (provider authorization url, state). The caller binds ``state`` to the browser."""
    cfg = _provider_config(provider)
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    _cache().set(f"oauth:{state}", {"p": provider, "n": nonce, "v": verifier}, STATE_TTL_SECONDS)

    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    query = urlencode(
        {
            "client_id": cfg["client_id"],
            "redirect_uri": redirect_uri(provider),
            "response_type": "code",
            "scope": cfg["scope"],
            "state": state,
            "nonce": nonce,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "prompt": "select_account",
        }
    )
    return f"{cfg['authorize_url']}?{query}", state


def _validate_id_token(cfg: dict, id_token: str, nonce: str) -> dict:
    client = _jwks_clients.setdefault(cfg["jwks_url"], jwt.PyJWKClient(cfg["jwks_url"], timeout=HTTP_TIMEOUT))
    try:
        key = client.get_signing_key_from_jwt(id_token)
        claims = jwt.decode(
            id_token,
            key.key,
            algorithms=["RS256"],
            audience=cfg["client_id"],
            issuer=cfg["issuer"],
            options={"require": ["exp", "iat", "iss", "aud", "sub"]},
        )
    except jwt.PyJWTError:
        logger.warning("OAuth ID token rejected", exc_info=True)
        raise OAuthError("invalid_token")

    if not hmac.compare_digest(str(claims.get("nonce", "")), nonce):
        raise OAuthError("invalid_token")
    # Only the company directory is accepted, whatever the issuer says.
    if "tenant" in cfg and claims.get("tid") != cfg["tenant"]:
        raise OAuthError("invalid_token")
    return claims


def _verified_email(provider: str, claims: dict) -> str:
    if provider == "google":
        if claims.get("email_verified") not in (True, "true"):
            raise OAuthError("email_not_verified")
        email = claims.get("email")
    else:
        # Microsoft does not flag emails as verified: the tenant check above is what makes
        # the directory address trustworthy.
        email = claims.get("email") or claims.get("preferred_username")
    if not isinstance(email, str) or "@" not in email:
        raise OAuthError("email_not_verified")
    return email.strip()


def complete(provider: str, code: str, state: str, browser_state: str):
    """Validates the callback and returns the registered, active SIGPRO user."""
    cfg = _provider_config(provider)
    if not code or not state or not browser_state or not hmac.compare_digest(state, browser_state):
        raise OAuthError("invalid_state")

    key = f"oauth:{state}"
    entry = _cache().get(key)
    # delete() reports whether this request removed the key: only one callback can win.
    if not entry or entry["p"] != provider or not _cache().delete(key):
        raise OAuthError("invalid_state")

    try:
        resp = requests.post(
            cfg["token_url"],
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri(provider),
                "client_id": cfg["client_id"],
                "client_secret": cfg["client_secret"],
                "code_verifier": entry["v"],
            },
            timeout=HTTP_TIMEOUT,
        )
        resp.raise_for_status()
        id_token = resp.json().get("id_token")
    except (requests.RequestException, ValueError):
        logger.warning("OAuth token exchange failed for %s", provider, exc_info=True)
        raise OAuthError("provider_error")
    if not id_token:
        raise OAuthError("provider_error")

    claims = _validate_id_token(cfg, id_token, entry["n"])
    email = _verified_email(provider, claims)

    users = list(get_user_model().objects.filter(email__iexact=email, is_active=True)[:2])
    if len(users) != 1:  # unknown, inactive or ambiguous: never guess
        raise OAuthError("not_registered")
    return users[0]
