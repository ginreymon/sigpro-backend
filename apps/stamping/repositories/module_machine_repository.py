from apps.stamping.models import StampingModuleMachine


class ModuleMachineRepository:
    """Data access for the stamping machine assigned to a module."""

    @staticmethod
    def find_of_module(module):
        return StampingModuleMachine.objects.filter(module=module).first()

    @staticmethod
    def find_conflict(machine, module):
        """The assignment of `machine` to another module, or None."""
        return StampingModuleMachine.objects.filter(machine=machine).exclude(module=module).first()

    @staticmethod
    def update(assignment, machine, uses_processes_search, updated_by) -> None:
        assignment.machine = machine
        assignment.uses_processes_search = uses_processes_search
        assignment.updated_by = updated_by
        assignment.save(update_fields=["machine", "uses_processes_search", "updated_by"])

    @staticmethod
    def create(module, machine, uses_processes_search, created_by, updated_by):
        return StampingModuleMachine.objects.create(
            module=module,
            machine=machine,
            uses_processes_search=uses_processes_search,
            created_by=created_by,
            updated_by=updated_by,
        )
