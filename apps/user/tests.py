from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User
from django.test import SimpleTestCase
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.people.models import AuthUserEmployee, EmployeeLocal
from apps.user.views.auth_view import AuthViewSet

VIEW = "apps.user.views.auth_view"


class PasswordResetRequestTests(SimpleTestCase):

    def post(self, data):
        request = APIRequestFactory().post("/api/v1/auth/password-reset-request/", data, format="json")
        # The router applies the action's permission_classes (AllowAny); as_view does not.
        view = AuthViewSet.as_view({"post": "password_reset_request"}, permission_classes=[AllowAny])
        return view(request)

    def test_missing_params_answers_the_error_envelope(self):
        response = self.post({})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "missing_params")
        self.assertEqual(set(("detail", "code", "errors")) - set(response.data), set())

    @patch(f"{VIEW}.EmployeeLocal")
    def test_unknown_employee_gets_the_generic_answer(self, employee_model):
        employee_model.DoesNotExist = EmployeeLocal.DoesNotExist
        employee_model.objects.get.side_effect = EmployeeLocal.DoesNotExist

        response = self.post({"id_number": "1", "username": "x"})

        self.assertEqual((response.status_code, response.data), (200, {"message": "Datos inválidos"}))

    @patch(f"{VIEW}.AuthUserEmployee")
    @patch(f"{VIEW}.EmployeeLocal")
    def test_employee_without_account_gets_the_same_generic_answer_not_a_500(self, employee_model, link_model):
        employee_model.DoesNotExist = EmployeeLocal.DoesNotExist
        employee_model.objects.get.return_value = MagicMock()
        link_model.DoesNotExist = AuthUserEmployee.DoesNotExist
        link_model.objects.get.side_effect = AuthUserEmployee.DoesNotExist

        response = self.post({"id_number": "20586712", "username": "john.doe"})

        self.assertEqual((response.status_code, response.data), (200, {"message": "Datos inválidos"}))


class ChangePasswordTests(SimpleTestCase):
    URL = "/api/v1/auth/change-password/"
    STRONG = "Tr0ub4dor-Horse-77"

    def post(self, data, user="default"):
        if user == "default":
            user = User(username="jdoe", first_name="John", last_name="Doe")
            user.set_password("Current-Pass-123")
        request = APIRequestFactory().post(self.URL, data, format="json")
        if user is not None:
            force_authenticate(request, user=user)
        view = AuthViewSet.as_view({"post": "change_password"}, permission_classes=[IsAuthenticated])
        return view(request)

    def test_success_sets_password_and_saves_only_that_field(self):
        user = User(username="jdoe")
        user.set_password("Current-Pass-123")
        with patch.object(User, "save") as save:
            response = self.post({"old_password": "Current-Pass-123", "new_password": self.STRONG}, user=user)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(user.check_password(self.STRONG))
        save.assert_called_once_with(update_fields=["password"])

    def test_wrong_current_password(self):
        with patch.object(User, "save") as save:
            response = self.post({"old_password": "nope-nope-nope", "new_password": self.STRONG})

        self.assertEqual((response.status_code, response.data["code"]), (400, "wrong_password"))
        save.assert_not_called()

    def test_same_password(self):
        user = User(username="jdoe")
        user.set_password(self.STRONG)
        with patch.object(User, "save") as save:
            response = self.post({"old_password": self.STRONG, "new_password": self.STRONG}, user=user)

        self.assertEqual((response.status_code, response.data["code"]), (400, "same_password"))
        save.assert_not_called()

    def test_policy_violations_are_rejected(self):
        for weak in ("password123", "83920174659", "Ab1!"):
            with self.subTest(new_password=weak), patch.object(User, "save") as save:
                response = self.post({"old_password": "Current-Pass-123", "new_password": weak})

                self.assertEqual((response.status_code, response.data["code"]), (400, "validation_error"))
                save.assert_not_called()

    def test_missing_fields(self):
        response = self.post({})

        self.assertEqual((response.status_code, response.data["code"]), (400, "validation_error"))

    def test_unauthenticated_is_rejected(self):
        response = self.post({"old_password": "a", "new_password": self.STRONG}, user=None)

        self.assertIn(response.status_code, (401, 403))
