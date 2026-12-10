from rest_framework.exceptions import ValidationError
from apps.production.repositories.employee_assignment_repository import EmployeeAssignmentRepository
from apps.production.repositories.module_assignee_repository import ModuleAssigneeRepository


def validate_employees_active(employee_ids):
    if not employee_ids:
        return

    valid_ids = EmployeeAssignmentRepository.active_employee_ids(employee_ids)
    invalid_ids = set(employee_ids) - valid_ids

    if invalid_ids:
        raise ValidationError(
            f"Empleado(s) inactivo(s) o eliminado(s): {', '.join(str(i) for i in sorted(invalid_ids))}"
        )


def validate_module_conflict(module, current_session=None):
    conflict = EmployeeAssignmentRepository.find_open_activity_of_module(module, current_session)
    if conflict:
        raise ValidationError(
            f"El módulo '{module.name}' ya está en uso por {_holder_name(conflict.work_session.user)}. "
            "Espera a que finalice su jornada o elige otro módulo."
        )


def _holder_name(user):
    employee_link = getattr(user, "employee_link", None)
    if employee_link:
        employee = employee_link.employee_local
        return f"{employee.first_name} {employee.last_name1}"
    return user.get_full_name() or user.username


def validate_employee_conflicts(employee_ids, current_activity):
    conflicts = EmployeeAssignmentRepository.employee_conflicts(employee_ids, current_activity)

    if not conflicts.exists():
        return

    errors = [
        f"{c.employee.first_name} {c.employee.last_name1} ya está asignado al módulo "
        f"'{c.work_session_activity.module.name}'"
        for c in conflicts
    ]
    raise ValidationError(errors)


def get_continuous_work_minutes_map(employee_ids):
    return EmployeeAssignmentRepository.continuous_work_minutes(employee_ids)


def sync_module_assignees(module, created_by):
    active_employee_ids = EmployeeAssignmentRepository.working_employee_ids(module)

    current_assignee_ids = ModuleAssigneeRepository.employee_ids(module)

    to_add = active_employee_ids - current_assignee_ids
    to_remove = current_assignee_ids - active_employee_ids

    if to_remove:
        ModuleAssigneeRepository.remove(module, to_remove)

    ModuleAssigneeRepository.add(module, to_add, created_by)
