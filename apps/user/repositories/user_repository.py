from django.contrib.auth.models import User

from apps.people.models import AuthUserEmployee, EmployeeLocal
from apps.user.models import PasswordResetToken
from core.models.option import Option
from core.models.role_home_view import RoleHomeView


class UserRepository:
    """Data access for users, their login/recovery records and role-derived lookups."""

    @staticmethod
    def find_active(user_id):
        return User.objects.filter(pk=user_id, is_active=True).first()

    @staticmethod
    def is_active(user_id) -> bool:
        return User.objects.filter(pk=user_id, is_active=True).exists()

    @staticmethod
    def find_active_with_email(user_id):
        return User.objects.filter(pk=user_id, is_active=True).exclude(email="").first()

    @staticmethod
    def find_active_by_email(email, limit=2) -> list:
        return list(User.objects.filter(email__iexact=email, is_active=True)[:limit])

    @staticmethod
    def home_view_key(group_ids) -> str:
        link = RoleHomeView.objects.filter(
            group_id__in=group_ids, is_active=True, home_view__is_active=True
        ).select_related("home_view").first()
        return link.home_view.key if link else ""

    @staticmethod
    def option_granted(user, option_id) -> bool:
        return Option.objects.filter(
            id=option_id,
            state=True,
            module__state=True,
            group_options__group__in=user.groups.all(),
        ).exists()

    @staticmethod
    def get_employee_user(id_number):
        """User linked to the employee. Raises EmployeeLocal/AuthUserEmployee.DoesNotExist."""
        employee = EmployeeLocal.objects.get(id_number=id_number)
        return AuthUserEmployee.objects.get(employee_local=employee).auth_user

    @staticmethod
    def create_reset_token(user, token, expires_at):
        return PasswordResetToken.objects.create(user=user, token=token, expires_at=expires_at)

    @staticmethod
    def get_reset_token(token):
        """Raises PasswordResetToken.DoesNotExist."""
        return PasswordResetToken.objects.get(token=token)
