from apps.production.models import ModuleAssignee


class ModuleAssigneeRepository:
    """Data access for the employees assigned to a module."""

    @staticmethod
    def employee_ids(module) -> set:
        return set(ModuleAssignee.objects.filter(module=module).values_list("employee_id", flat=True))

    @staticmethod
    def remove(module, employee_ids) -> int:
        """Unassigns the employees (single id or iterable) from the module; returns how many were removed."""
        ids = [employee_ids] if isinstance(employee_ids, (int, str)) else list(employee_ids)
        deleted, _ = ModuleAssignee.objects.filter(module=module, employee_id__in=ids).delete()
        return deleted

    @staticmethod
    def add(module, employee_ids, created_by) -> None:
        ModuleAssignee.objects.bulk_create([
            ModuleAssignee(module=module, employee_id=emp_id, created_by=created_by)
            for emp_id in employee_ids
        ])
