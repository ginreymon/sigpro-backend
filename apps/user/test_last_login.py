from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User
from django.test import SimpleTestCase, override_settings
from rest_framework.permissions import AllowAny
from rest_framework.test import APIRequestFactory
from rest_framework_simplejwt.tokens import RefreshToken

from apps.user.services import oauth_service
from apps.user.views import oauth_view
from apps.user.views.auth_view import AuthViewSet

VIEW = "apps.user.views.auth_view"


def make_user(email=""):
    return User(id=7, username="jdoe", email=email, is_active=True)


class LastLoginBase(SimpleTestCase):
    """`User.save` is mocked, so no database is touched; `update_last_login` itself runs for real."""

    def setUp(self):
        patcher = patch.object(User, "save", autospec=True)
        self.save = patcher.start()
        self.addCleanup(patcher.stop)

    def assert_updated(self, user):
        self.save.assert_called_once()
        self.assertEqual(self.save.call_args.kwargs, {"update_fields": ["last_login"]})
        self.assertIsNotNone(user.last_login)

    def assert_untouched(self, user):
        self.save.assert_not_called()
        self.assertIsNone(user.last_login)

    def call(self, action, path, data):
        request = APIRequestFactory().post(f"/api/v1/auth/{path}/", data, format="json")
        view = AuthViewSet.as_view({"post": action}, permission_classes=[AllowAny])
        return view(request)


@patch(f"{VIEW}.build_refresh_token")
class PasswordLoginTests(LastLoginBase):

    def login(self):
        return self.call("login", "login", {"username": "jdoe", "password": "x"})

    def test_successful_login_updates_last_login(self, _token):
        user = make_user()
        with patch(f"{VIEW}.authenticate", return_value=user):
            response = self.login()

        self.assertEqual(response.status_code, 200)
        self.assert_updated(user)

    def test_failed_login_does_not_update_last_login(self, _token):
        with patch(f"{VIEW}.authenticate", return_value=None):
            response = self.login()

        self.assertEqual(response.status_code, 401)
        self.save.assert_not_called()

    def test_email_login_only_sends_the_code_and_does_not_update_last_login(self, _token):
        user = make_user(email="jdoe@reymon.com.co")
        user._login_via_email = True
        with patch(f"{VIEW}.authenticate", return_value=user), patch(f"{VIEW}.otp_service") as otp:
            otp.send_code.return_value = "sent"
            otp.make_challenge.return_value = "challenge"
            response = self.login()

        self.assertEqual(response.status_code, 200)
        self.assert_untouched(user)


@patch(f"{VIEW}.build_refresh_token")
class EmailOtpLoginTests(LastLoginBase):

    def verify(self, result, user):
        with patch(f"{VIEW}.otp_service") as otp, patch(f"{VIEW}.UserRepository") as repo:
            otp.read_challenge.return_value = user.id
            otp.verify_code.return_value = result
            repo.find_active.return_value = user
            return self.call("login_verify", "login/verify", {"challenge": "c", "code": "123456"})

    def test_valid_code_updates_last_login(self, _token):
        user = make_user(email="jdoe@reymon.com.co")
        response = self.verify("ok", user)

        self.assertEqual(response.status_code, 200)
        self.assert_updated(user)

    def test_invalid_code_does_not_update_last_login(self, _token):
        user = make_user(email="jdoe@reymon.com.co")
        response = self.verify("invalid", user)

        self.assertEqual(response.status_code, 401)
        self.assert_untouched(user)


@override_settings(OAUTH_FRONTEND_URL="https://app.test")
@patch("apps.user.views.oauth_view.build_refresh_token")
class OAuthLoginTests(LastLoginBase):

    def callback(self, provider, **complete):
        request = APIRequestFactory().get(f"/api/v1/auth/oauth/{provider}/callback/", {"code": "c", "state": "s"})
        with patch.object(oauth_service, "is_enabled", return_value=True), \
                patch.object(oauth_service, "complete", **complete):
            return oauth_view.oauth_callback(request, provider)

    def test_successful_callback_updates_last_login(self, _token):
        for provider in ("google", "microsoft"):
            with self.subTest(provider=provider):
                self.save.reset_mock()
                user = make_user()
                response = self.callback(provider, return_value=user)

                self.assertIn("oauth=ok", response["Location"])
                self.assert_updated(user)

    def test_failed_callback_does_not_update_last_login(self, _token):
        for provider in ("google", "microsoft"):
            with self.subTest(provider=provider):
                response = self.callback(provider, side_effect=oauth_service.OAuthError("invalid_state"))

                self.assertIn("oauth_error=invalid_state", response["Location"])
                self.save.assert_not_called()


class TokenRefreshTests(LastLoginBase):

    def test_refresh_does_not_update_last_login(self):
        user = make_user()
        request = APIRequestFactory().post(
            "/api/v1/auth/token/refresh/", {"refresh": str(RefreshToken.for_user(user))}, format="json",
        )
        view = AuthViewSet.as_view({"post": "refresh_token"}, permission_classes=[AllowAny])
        with patch(f"{VIEW}.UserRepository") as repo:
            repo.is_active.return_value = True
            response = view(request)

        self.assertEqual(response.status_code, 200)
        self.assert_untouched(user)
