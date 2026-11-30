from core.utils.date_utils import apply_client_offset


class BaseProductivityService:
    """
    Productivity logic shared by production and stamping. Subclasses set the
    repository, the Module model (`common` must not import `production`) and
    whether they serve stamping machines.
    """

    repository = None
    module_model = None
    is_stamping: bool = False

    @classmethod
    def module_ids(cls) -> set:
        # A module is a stamping machine iff it has a StampingModuleMachine
        # assignment — this is the structural, always-true discriminator,
        # unlike core_module_id (client-supplied, can be missing/racy).
        return set(
            cls.module_model.objects.filter(stamping_machine_assignment__isnull=not cls.is_stamping)
            .values_list("id", flat=True)
        )

    @classmethod
    def get_efficiency_period(cls, start_date, end_date, client_now, module_id=None, shift_id=None):
        corrected_start = apply_client_offset(start_date, client_now)
        corrected_end   = apply_client_offset(end_date,   client_now)
        return cls.repository.get_efficiency_period(
            corrected_start, corrected_end, module_id, shift_id
        )

    @classmethod
    def get_module_shift_summary(cls, core_module_id: int | None = None, module_id: int | None = None) -> list[dict]:
        data = cls.repository.get_module_shift_summary(module_id)

        module_ids = cls.module_ids()
        data = [row for row in data if row.get("module_id") in module_ids]

        # One query with joins for every module: location and work center data of each row.
        module_info_by_id = {
            module_id: info
            for module_id, *info in cls.module_model.objects.values_list(
                "id",
                "location__core_module_id",
                "location__name",
                "location__description",
                "work_center_id",
                "work_center__code",
            )
        }
        for row in data:
            core_module_id_, location, description, work_center_id, work_center_code = module_info_by_id.get(
                row.get("module_id"), (None, None, None, None, None)
            )
            row["core_module_id"] = core_module_id_
            row["module_location"] = location
            row["location_description"] = description
            row["work_center_id"] = work_center_id
            row["work_center_code"] = work_center_code.strip() if work_center_code else work_center_code

        if core_module_id is None:
            return data

        return [row for row in data if row["core_module_id"] == core_module_id]

    @classmethod
    def get_module_efficiency(cls, start_date: str, end_date: str, module_id: int | None = None) -> list[dict]:
        data = cls.repository.get_module_efficiency(start_date, end_date, module_id)
        module_ids = cls.module_ids()
        return [row for row in data if row.get("module_id") in module_ids]

    @classmethod
    def get_balance_summary(cls, start_date, end_date, client_now, module_id=None):
        corrected_start = apply_client_offset(start_date, client_now)
        corrected_end   = apply_client_offset(end_date,   client_now)
        return cls.repository.get_balance_summary(corrected_start, corrected_end, module_id)

    @classmethod
    def get_shift_summary(cls, start_date, end_date, client_now, *, module_id, shift_id, employee_id=None):
        corrected_start = apply_client_offset(start_date, client_now)
        corrected_end   = apply_client_offset(end_date,   client_now)
        return cls.repository.get_shift_summary(
            corrected_start, corrected_end,
            module_id=module_id, shift_id=shift_id, employee_id=employee_id,
        )
