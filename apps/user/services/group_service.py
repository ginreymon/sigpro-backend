from django.db import transaction

from apps.user.repositories.group_repository import GroupRepository

UNSET = object()  # "home view not sent": leave it untouched (None means "remove it")


@transaction.atomic
def create_group(values: dict, option_ids=(), home_view_id=None):
    group = GroupRepository.create(**values)
    if option_ids:
        GroupRepository.add_options(group, option_ids)
    if home_view_id:
        GroupRepository.replace_home_view(group, home_view_id)
    return group


@transaction.atomic
def update_group(group, name=None, option_ids=None, home_view_id=UNSET):
    """Renames the role (when `name` is given) and replaces its options / home view when sent."""
    if name is not None:
        group.name = name
    group.save()
    if option_ids is not None:
        GroupRepository.replace_options(group, option_ids)
    if home_view_id is not UNSET:
        GroupRepository.replace_home_view(group, home_view_id)
    return group
