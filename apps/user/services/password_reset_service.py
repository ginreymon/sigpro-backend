"""Password recovery by email, for users that have an email address.

Same storage as ``otp_service``: the shared ``otp`` cache, so no table is needed and every
IIS process sees the same state. The emailed link carries a random token; only its HMAC is
stored (the plain token exists just in the email). A token is single use and expires on its
own. Failed attempts are counted per client IP, since a 256-bit token cannot be guessed per user.
"""
import hashlib
import hmac
import logging
import secrets
from urllib.parse import quote, urlparse

from django.conf import settings
from django.core.cache import caches

from apps.email_service.services import send_email

logger = logging.getLogger(__name__)

_LOCK_SECONDS = 5


def _cache():
    return caches["otp"]


def _digest(value: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), f"pwreset:{value}".encode(), hashlib.sha256).hexdigest()


def _reset_link(token: str, origin: str | None = None) -> str:
    # The browser origin that requested the link wins, but only when it is trusted (CORS list or a
    # host Django already serves): a forged Origin header must never put a foreign host in the email.
    origin = (origin or "").rstrip("/")
    parsed = urlparse(origin)
    trusted = origin in {o.rstrip("/") for o in settings.CORS_ALLOWED_ORIGINS} or (
        parsed.scheme in ("http", "https") and parsed.hostname in settings.ALLOWED_HOSTS
    )
    base = origin if trusted else (settings.PASSWORD_RESET_FRONTEND_URL or settings.OAUTH_FRONTEND_URL).rstrip("/")
    return f"{base}/reset-password?token={quote(token)}"


def send_reset_email(user, origin: str | None = None) -> str:
    """Creates a token (replacing any previous one of the user) and emails the link.

    ``origin`` is the requesting frontend origin; it builds the link when trusted.

    Returns "sent", "cooldown" (a link was sent less than PASSWORD_RESET_RESEND_SECONDS ago)
    or "send_failed".
    """
    cache = _cache()
    if not cache.add(f"pwr_cd:{user.pk}", 1, settings.PASSWORD_RESET_RESEND_SECONDS):
        return "cooldown"

    ttl = settings.PASSWORD_RESET_TTL_SECONDS
    token = secrets.token_urlsafe(32)
    digest = _digest(token)

    previous = cache.get(f"pwr_u:{user.pk}")
    if previous:
        cache.delete(f"pwr:{previous}")  # only the latest link works
    cache.set(f"pwr:{digest}", user.pk, ttl)
    cache.set(f"pwr_u:{user.pk}", digest, ttl)

    result = send_email(
        user.email,
        "Restablecer contraseña SIGPRO",
        template="password_reset",
        context={"link": _reset_link(token, origin), "minutes": max(1, ttl // 60)},
    )
    if not result.success:
        cache.delete_many([f"pwr:{digest}", f"pwr_u:{user.pk}", f"pwr_cd:{user.pk}"])
        return "send_failed"
    return "sent"


def peek_token(token) -> int | None:
    """User id of a live token without consuming it (lets the caller validate the password first)."""
    if not isinstance(token, str) or not token:
        return None
    return _cache().get(f"pwr:{_digest(token)}")


def consume_token(token) -> int | None:
    """Atomically invalidates the token and returns its user id; None if it is no longer valid."""
    if not isinstance(token, str) or not token:
        return None
    cache = _cache()
    digest = _digest(token)
    lock = f"pwr_lock:{digest}"
    if not cache.add(lock, 1, _LOCK_SECONDS):
        return None  # a parallel request is using it
    try:
        user_id = cache.get(f"pwr:{digest}")
        if user_id is None:
            return None
        cache.delete_many([f"pwr:{digest}", f"pwr_u:{user_id}"])
        return user_id
    finally:
        cache.delete(lock)


def is_locked(ip: str) -> bool:
    return (_cache().get(f"pwr_fail:{ip}") or 0) >= settings.PASSWORD_RESET_MAX_ATTEMPTS


def register_failure(ip: str) -> None:
    cache = _cache()
    key = f"pwr_fail:{ip}"
    cache.add(key, 0, settings.PASSWORD_RESET_LOCK_SECONDS)
    try:
        cache.incr(key)
    except ValueError:  # expired between add and incr
        cache.set(key, 1, settings.PASSWORD_RESET_LOCK_SECONDS)
