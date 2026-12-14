from django.core.cache import caches
from rest_framework.throttling import SimpleRateThrottle


class _SharedCacheThrottle(SimpleRateThrottle):
    """Counts in the shared "otp" DB cache: the default LocMem cache is per IIS worker process.

    shortcut: keys are request fields or REMOTE_ADDR, never X-Forwarded-For (client-controlled);
    behind the proxy REMOTE_ADDR is shared by everyone, so the per-IP rate must stay high.
    """

    cache = caches["otp"]
    field = None  # request field that identifies the target; None = REMOTE_ADDR

    def get_cache_key(self, request, view):
        ident = (
            str(request.data.get(self.field) or "").strip().lower() if self.field
            else request.META.get("REMOTE_ADDR", "")
        )
        if not ident:
            return None  # missing input is rejected by the view without touching the DB
        return self.cache_format % {"scope": self.scope, "ident": ident}


class LoginAttemptThrottle(_SharedCacheThrottle):
    """Password guessing, per account."""
    scope = "login_attempt"
    field = "username"


class ChallengeAttemptThrottle(_SharedCacheThrottle):
    """OTP verification / resend, per login challenge."""
    scope = "challenge_attempt"
    field = "challenge"


class ResetTokenThrottle(_SharedCacheThrottle):
    """Reset token guessing, per token."""
    scope = "reset_token_attempt"
    field = "token"


class TokenRefreshThrottle(_SharedCacheThrottle):
    """Refresh calls per IP (abuse cap; the signed refresh token itself cannot be guessed)."""
    scope = "token_refresh"
