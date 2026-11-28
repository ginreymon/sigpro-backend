from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend


class EmailOrUsernameBackend(ModelBackend):
    """Username login (unchanged) with an email fallback.

    The username is always tried first, so existing logins behave exactly as before.
    Only when that fails and the value looks like an email is the user looked up by
    email (case-insensitive). An email shared by several users is ambiguous and is
    never accepted. Permission methods are inherited, so Django Admin keeps working.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        user = super().authenticate(request, username=username, password=password, **kwargs)
        if user is not None:
            return user

        if not isinstance(username, str) or not isinstance(password, str) or "@" not in username:
            return None

        User = get_user_model()
        matches = list(User.objects.filter(email__iexact=username.strip())[:2])

        if len(matches) != 1:
            # Hash anyway so the response time does not reveal whether the email exists.
            User().set_password(password)
            return None

        candidate = matches[0]
        if candidate.check_password(password) and self.user_can_authenticate(candidate):
            # The login view requires the email 2FA step for this kind of login.
            candidate._login_via_email = True
            return candidate
        return None
