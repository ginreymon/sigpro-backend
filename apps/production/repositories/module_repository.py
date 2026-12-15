from django.db.models import Max

from apps.production.models.module import Module
from apps.production.models.module_user_account import ModuleUserAccount


class ModuleRepository:
    """Data access for modules and the user accounts assigned to them."""

    @staticmethod
    def next_number() -> int:
        last_number = Module.objects.aggregate(max_number=Max("number"))["max_number"]
        return (last_number or 0) + 1

    @staticmethod
    def find_account_conflict(module, users):
        """A ModuleUserAccount of another module that already holds one of `users`, or None."""
        return (
            ModuleUserAccount.objects.filter(user__in=users)
            .exclude(module=module)
            .select_related("user", "module")
            .first()
        )

    @staticmethod
    def replace_accounts(module, users) -> None:
        """Leaves exactly `users` assigned to the module (removes the rest, adds the missing)."""
        ModuleUserAccount.objects.filter(module=module).exclude(user__in=users).delete()
        existing_user_ids = set(
            ModuleUserAccount.objects.filter(module=module).values_list("user_id", flat=True)
        )
        for user in users:
            if user.id in existing_user_ids:
                continue
            ModuleUserAccount.objects.create(
                module=module,
                user=user,
                created_by=module.created_by,
                updated_by=module.updated_by,
            )
