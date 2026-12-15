from django.contrib.auth.models import Group

from core.models.group_option import GroupOption
from core.models.option import Option
from core.models.role_home_view import RoleHomeView


class GroupRepository:
    """Data access for roles (groups), their options and their home view."""

    @staticmethod
    def active_option_ids(ids) -> set:
        return set(
            Option.objects.filter(id__in=ids, state=True, module__state=True).values_list("id", flat=True)
        )

    @staticmethod
    def assigned_option_ids(group, ids) -> set:
        return set(GroupOption.objects.filter(group=group, option_id__in=ids).values_list("option_id", flat=True))

    @staticmethod
    def holds_any_option(group, option_ids) -> bool:
        return GroupOption.objects.filter(group=group, option_id__in=option_ids).exists()

    @staticmethod
    def user_belongs_to(user, group) -> bool:
        return user.groups.filter(pk=group.pk).exists()

    @staticmethod
    def create(**values) -> Group:
        return Group.objects.create(**values)

    @staticmethod
    def add_options(group, option_ids) -> None:
        GroupOption.objects.bulk_create([GroupOption(group=group, option_id=i) for i in option_ids])

    @staticmethod
    def replace_options(group, option_ids) -> None:
        GroupOption.objects.filter(group=group).delete()
        GroupRepository.add_options(group, option_ids)

    @staticmethod
    def replace_home_view(group, home_view_id) -> None:
        """Sets the role's home view; a falsy id leaves it without one."""
        RoleHomeView.objects.filter(group=group).delete()
        if home_view_id:
            RoleHomeView.objects.create(group=group, home_view_id=home_view_id)
