from django.db import transaction

from apps.user.repositories.user_repository import UserRepository


@transaction.atomic
def register_user(group_id, employee_id=None, **values):
    """Creates the user in the group and links the employee, all or nothing."""
    return UserRepository.create_user(group_id, employee_id, **values)


@transaction.atomic
def update_user(user, values: dict, password=None, employee_id=None, relink_employee=False, group_id=None):
    """Applies `values` and the optional password to the user, then (when asked) replaces its
    employee link and role. Returns the user (reloaded when the employee link changed)."""
    for attr, value in values.items():
        setattr(user, attr, value)
    if password:
        user.set_password(password)
    user.save()

    if relink_employee:
        user = UserRepository.replace_employee_link(user, employee_id)
    if group_id:
        UserRepository.set_group(user, group_id)
    return user
