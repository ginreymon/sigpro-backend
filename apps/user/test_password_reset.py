from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User
from django.core.cache import caches
from django.test import SimpleTestCase, override_settings
from rest_framework.permissions import AllowAny
from rest_framework.test import APIRequestFactory

from apps.email_service.providers.base import SendResult
from apps.user.services import password_reset_service as service
from apps.user.views.auth_view import AuthViewSet

VIEW = "apps.user.views.auth_view"
SERVICE = "apps.user.services.password_reset_service"
LOCMEM = {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
STRONG = "Tr0ub4dor-Horse-77"


def make_user(email="jdoe@reymon.com.co", pk=7):
    user = User(id=pk, username="jdoe", email=email, first_name="John", last_name="Doe", is_active=True)
    user.set_password("Old-Pass-123")
    return user


@override_settings(
    CACHES={"default": LOCMEM, "otp": {**LOCMEM, "LOCATION": "pwr-tests"}},
    OAUTH_FRONTEND_URL="https://app.test",
    PASSWORD_RESET_FRONTEND_URL="",
)
class PasswordResetBase(SimpleTestCase):

    def setUp(self):
        caches["otp"].clear()

    def call(self, action, path, data, ip="10.0.0.1"):
        request = APIRequestFactory().post(f"/api/v1/auth/{path}/", data, format="json", REMOTE_ADDR=ip)
        view = AuthViewSet.as_view({"post": action}, permission_classes=[AllowAny])
        return view(request)

    def request_link(self, user, users=None):
        """Runs the request endpoint; returns the response and the send_email mock."""
        with patch(f"{VIEW}.User") as model, patch(f"{SERVICE}.send_email", return_value=SendResult(True)) as sent:
            model.objects.filter.return_value.__getitem__.return_value = [user] if users is None else users
            response = self.call("password_reset_email_request", "password-reset/email/request", {"email": user.email})
        return response, sent

    def issue(self, user=None):
        """Creates a token directly and returns the plain value that the email would carry."""
        user = user or make_user()
        with patch(f"{SERVICE}.send_email", return_value=SendResult(True)) as sent:
            service.send_reset_email(user)
        return sent.call_args.kwargs["context"]["link"].split("token=")[1]

    def confirm(self, token, password=STRONG, confirm=None, user=None, **kwargs):
        user = user or make_user()
        with patch(f"{VIEW}.User") as model, patch.object(User, "save") as save:
            model.objects.filter.return_value.exclude.return_value.first.return_value = user
            response = self.call(
                "password_reset_email_confirm", "password-reset/email/confirm",
                {"token": token, "new_password": password, "confirm_password": confirm or password}, **kwargs,
            )
        return response, user, save


class RequestTests(PasswordResetBase):

    def test_known_email_sends_a_link_with_a_token(self):
        response, sent = self.request_link(make_user())

        self.assertEqual(response.status_code, 200)
        sent.assert_called_once()
        link = sent.call_args.kwargs["context"]["link"]
        self.assertTrue(link.startswith("https://app.test/reset-password?token="))
        self.assertEqual(sent.call_args.kwargs["template"], "password_reset")

    def test_unknown_and_ambiguous_emails_get_the_same_answer_and_no_email(self):
        known, _ = self.request_link(make_user())
        caches["otp"].clear()
        for users in ([], [make_user(pk=1), make_user(pk=2)]):
            response, sent = self.request_link(make_user(), users=users)
            self.assertEqual((response.status_code, response.data), (known.status_code, known.data))
            sent.assert_not_called()

    def test_resend_inside_the_cooldown_sends_nothing_but_answers_the_same(self):
        user = make_user()
        first, _ = self.request_link(user)
        second, sent = self.request_link(user)

        self.assertEqual(second.data, first.data)
        sent.assert_not_called()

    def test_new_link_invalidates_the_previous_one(self):
        user = make_user()
        first = self.issue(user)
        caches["otp"].delete(f"pwr_cd:{user.pk}")
        second = self.issue(user)

        self.assertIsNone(service.peek_token(first))
        self.assertEqual(service.peek_token(second), user.pk)

    def test_send_failure_is_still_a_generic_200_and_leaves_no_token(self):
        user = make_user()
        with patch(f"{VIEW}.User") as model, patch(f"{SERVICE}.send_email", return_value=SendResult(False, "x")):
            model.objects.filter.return_value.__getitem__.return_value = [user]
            response = self.call("password_reset_email_request", "password-reset/email/request", {"email": user.email})

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(caches["otp"].get(f"pwr_u:{user.pk}"))

    def test_invalid_email_format_is_rejected(self):
        response = self.call("password_reset_email_request", "password-reset/email/request", {"email": "nope"})
        self.assertEqual(response.status_code, 400)


class ConfirmTests(PasswordResetBase):

    def test_success_sets_the_password_without_issuing_tokens(self):
        token = self.issue()
        response, user, save = self.confirm(token)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(user.check_password(STRONG))
        save.assert_called_once_with(update_fields=["password"])
        self.assertNotIn("access", response.data)
        self.assertNotIn("refresh", response.data)
        self.assertEqual(len(response.cookies), 0)

    def test_token_cannot_be_reused(self):
        token = self.issue()
        self.confirm(token)
        response, user, _ = self.confirm(token, password="An0ther-Strong-Pass-1")

        self.assertEqual((response.status_code, response.data["code"]), (400, "invalid_token"))
        self.assertFalse(user.check_password("An0ther-Strong-Pass-1"))

    def test_invalid_or_missing_token(self):
        for token in ("garbage", "", None):
            response, _, save = self.confirm(token)
            self.assertEqual(response.status_code, 400)
            save.assert_not_called()

    def test_expired_token(self):
        token = self.issue()
        caches["otp"].delete(f"pwr:{service._digest(token)}")  # what the TTL does

        response, _, save = self.confirm(token)

        self.assertEqual((response.status_code, response.data["code"]), (400, "invalid_token"))
        save.assert_not_called()

    def test_weak_password_is_rejected_and_the_token_survives(self):
        token = self.issue()
        for password in ("short1", "12345678", "password", "password1"):
            response, _, save = self.confirm(token, password=password)
            self.assertEqual(response.status_code, 400, password)
            save.assert_not_called()
        response, _, _ = self.confirm(token)
        self.assertEqual(response.status_code, 200)

    def test_mismatched_confirmation_is_rejected(self):
        token = self.issue()
        response, _, save = self.confirm(token, confirm="Different-Pass-99")

        self.assertEqual(response.status_code, 400)
        save.assert_not_called()

    def test_token_of_an_account_that_lost_its_email_is_rejected(self):
        token = self.issue()
        with patch(f"{VIEW}.User") as model:
            model.objects.filter.return_value.exclude.return_value.first.return_value = None
            response = self.call(
                "password_reset_email_confirm", "password-reset/email/confirm",
                {"token": token, "new_password": STRONG, "confirm_password": STRONG},
            )
        self.assertEqual(response.status_code, 400)

    @override_settings(PASSWORD_RESET_MAX_ATTEMPTS=3)
    def test_repeated_bad_tokens_lock_the_ip_even_for_a_valid_token(self):
        token = self.issue()
        for _ in range(3):
            self.confirm("bad-token", ip="9.9.9.9")
        response, _, save = self.confirm(token, ip="9.9.9.9")

        self.assertEqual((response.status_code, response.data["code"]), (429, "too_many_attempts"))
        save.assert_not_called()
        self.assertEqual(self.confirm(token, ip="8.8.8.8")[0].status_code, 200)  # other IPs unaffected

    def test_plain_token_is_never_stored(self):
        token = self.issue()
        self.assertFalse([key for key in caches["otp"]._cache if token in str(key)])


class LegacyFlowTests(PasswordResetBase):
    """The id-number flow stays for username-only users and is closed for email users."""

    def legacy_request(self, user):
        with patch(f"{VIEW}.EmployeeLocal") as employee, patch(f"{VIEW}.AuthUserEmployee") as links, \
                patch(f"{VIEW}.PasswordResetToken") as tokens:
            employee.DoesNotExist = type("EmployeeMissing", (Exception,), {})
            links.DoesNotExist = type("LinkMissing", (Exception,), {})
            links.objects.get.return_value = MagicMock(auth_user=user)
            response = self.call(
                "password_reset_request", "password-reset-request", {"id_number": "1", "username": user.username}
            )
        return response, tokens

    def test_username_only_user_still_gets_a_token(self):
        response, tokens = self.legacy_request(make_user(email=""))

        self.assertIn("reset_token", response.data)
        tokens.objects.create.assert_called_once()

    def test_user_with_email_gets_the_generic_answer_and_no_token(self):
        response, tokens = self.legacy_request(make_user())

        self.assertEqual(response.data, {"message": "Datos inválidos"})
        tokens.objects.create.assert_not_called()

    def test_legacy_confirm_refuses_tokens_of_users_with_email(self):
        stored = MagicMock()
        stored.is_valid.return_value = True
        stored.user = make_user()
        with patch(f"{VIEW}.PasswordResetToken") as tokens:
            tokens.DoesNotExist = type("TokenMissing", (Exception,), {})
            tokens.objects.get.return_value = stored
            response = self.call(
                "password_reset_confirm", "password-reset-confirm", {"token": "t", "new_password": STRONG}
            )

        self.assertEqual(response.data["code"], "invalid_token")
