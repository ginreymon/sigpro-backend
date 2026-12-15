from apps.production.models.module_downtime import ModuleDowntime


class ModuleDowntimeRepository:
    """Data access for module downtimes."""

    @staticmethod
    def create(**values) -> ModuleDowntime:
        return ModuleDowntime.objects.create(**values)
