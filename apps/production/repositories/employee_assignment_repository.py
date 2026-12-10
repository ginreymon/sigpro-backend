from apps.people.models import EmployeeLocal
from apps.production.models import EmployeeContinuousWorkLimit, WorkSessionActivity
from apps.production.models.work_session_activity_employee import WorkSessionActivityEmployee

_OPEN_ACTIVITY = {
    "work_session_activity__is_active": True,
    "work_session_activity__ended_at__isnull": True,
    "work_session_activity__work_session__is_closed": False,
}


class EmployeeAssignmentRepository:
    """Data access for who is working where: employees, open activities and their employee snapshots."""

    @staticmethod
    def active_employee_ids(employee_ids) -> set:
        """Ids among `employee_ids` that are neither deleted nor inactive."""
        return set(
            EmployeeLocal.objects.filter(id__in=employee_ids, is_deleted=False, is_active=True)
            .values_list("id", flat=True)
        )

    @staticmethod
    def find_open_activity_of_module(module, excluding_session=None):
        """An open activity (running, in an open session) on the module, optionally skipping one session."""
        qs = WorkSessionActivity.objects.filter(
            module=module,
            is_active=True,
            ended_at__isnull=True,
            work_session__is_closed=False,
        ).select_related("work_session__user__employee_link__employee_local")
        if excluding_session is not None:
            qs = qs.exclude(work_session=excluding_session)
        return qs.first()

    @staticmethod
    def employee_conflicts(employee_ids, current_activity):
        """Employee snapshots of other open activities that already hold any of `employee_ids`."""
        return (
            WorkSessionActivityEmployee.objects.filter(employee_id__in=employee_ids, **_OPEN_ACTIVITY)
            .exclude(work_session_activity=current_activity)
            .select_related("employee", "work_session_activity__module")
        )

    @staticmethod
    def continuous_work_minutes(employee_ids) -> dict:
        return dict(
            EmployeeContinuousWorkLimit.objects.filter(employee_id__in=employee_ids, is_active=True)
            .values_list("employee_id", "continuous_work_minutes")
        )

    @staticmethod
    def active_employee_weights(activity):
        """(is_apprentice, worked_minutes_per_hour) of the activity's active employees."""
        return WorkSessionActivityEmployee.objects.filter(
            work_session_activity=activity, is_active=True,
        ).values_list("is_apprentice", "worked_minutes_per_hour")

    @staticmethod
    def working_employee_ids(module) -> set:
        """Employees in the module's open activities."""
        return set(
            WorkSessionActivityEmployee.objects.filter(work_session_activity__module=module, **_OPEN_ACTIVITY)
            .values_list("employee_id", flat=True)
        )
