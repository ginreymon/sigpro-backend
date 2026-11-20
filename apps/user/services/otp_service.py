"""Email OTP for logins made with the email address (second factor).

Everything is kept in the ``otp`` cache (a single SQL Server cache table, see
``CACHES`` in settings), so it is shared by every IIS process. Per user there are at
most three short-lived keys: the code entry, the resend cooldown and a verify lock.
Nothing is written per sent code, and every key expires on its own.
"""
import hashlib
import hmac
import logging
import secrets
import time

from django.conf import settings
from django.core import signing
from django.core.cache import caches
from django.db import connections, router
from django.utils import timezone

from apps.email_service.services import send_email

logger = logging.getLogger(__name__)

CHALLENGE_SALT = "login-2fa"
_VERIFY_LOCK_SECONDS = 5
_PURGE_EVERY_SECONDS = 600


def _cache():
    return caches["otp"]


def _digest(user_id: int, code: str) -> str:
    # Only this HMAC is stored; the plain code exists just in the email.
    return hmac.new(
        settings.SECRET_KEY.encode(), f"{user_id}:{code}".encode(), hashlib.sha256
    ).hexdigest()


def make_challenge(user) -> str:
    return signing.dumps({"uid": user.pk}, salt=CHALLENGE_SALT)


def read_challenge(token) -> int | None:
    """Returns the user id of a valid, unexpired challenge, otherwise None."""
    if not isinstance(token, str):
        return None
    try:
        data = signing.loads(token, salt=CHALLENGE_SALT, max_age=settings.OTP_TTL_SECONDS)
    except signing.BadSignature:  # includes SignatureExpired
        return None
    return data.get("uid")


def _purge_expired():
    """Physically removes expired rows; runs at most once every few minutes."""
    cache = _cache()
    if not cache.add("otp_purge", 1, _PURGE_EVERY_SECONDS):
        return
    try:
        db = router.db_for_write(cache.cache_model_class)
        conn = connections[db]
        now = conn.ops.adapt_datetimefield_value(timezone.now())
        with conn.cursor() as cursor:
            cursor.execute(
                "DELETE FROM %s WHERE expires < %%s" % conn.ops.quote_name(cache._table), [now]
            )
    except Exception:  # noqa: BLE001 - housekeeping must never break a login
        logger.exception("OTP cache purge failed")


def send_code(user) -> str:
    """Creates and emails a new code, replacing any previous one.

    Returns "sent", "cooldown" (a code was sent less than OTP_RESEND_SECONDS ago and is
    still valid) or "send_failed".
    """
    cache = _cache()
    if not cache.add(f"otp_cd:{user.pk}", 1, settings.OTP_RESEND_SECONDS):
        return "cooldown"

    _purge_expired()

    code = f"{secrets.randbelow(10**6):06d}"
    ttl = settings.OTP_TTL_SECONDS
    cache.set(
        f"otp:{user.pk}",
        {"h": _digest(user.pk, code), "a": 0, "exp": time.time() + ttl},
        ttl,
    )

    result = send_email(
        user.email,
        "Código de verificación SIGPRO",
        template="login_code",
        context={"code": code, "minutes": max(1, ttl // 60)},
    )
    if not result.success:
        cache.delete_many([f"otp:{user.pk}", f"otp_cd:{user.pk}"])
        return "send_failed"
    return "sent"


def verify_code(user_id: int, code) -> str:
    """Returns "ok", "invalid", "expired", "locked" or "busy".

    A per-user lock serializes verifications, so parallel requests cannot guess past the
    attempt limit nor use the same code twice.
    """
    cache = _cache()
    lock = f"otp_lock:{user_id}"
    if not cache.add(lock, 1, _VERIFY_LOCK_SECONDS):
        return "busy"
    try:
        key = f"otp:{user_id}"
        entry = cache.get(key)
        if not entry:
            return "expired"

        if isinstance(code, str) and hmac.compare_digest(entry["h"], _digest(user_id, code.strip())):
            cache.delete(key)  # single use
            return "ok"

        entry["a"] += 1
        if entry["a"] >= settings.OTP_MAX_ATTEMPTS:
            cache.delete(key)
            return "locked"
        remaining = int(entry["exp"] - time.time())
        if remaining <= 0:
            cache.delete(key)
            return "expired"
        cache.set(key, entry, remaining)  # keeps the original expiry
        return "invalid"
    finally:
        cache.delete(lock)
