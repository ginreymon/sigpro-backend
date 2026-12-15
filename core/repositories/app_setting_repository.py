from core.models.app_setting import AppSetting


class AppSettingRepository:
    """Data access for application settings."""

    @staticmethod
    def find_active_by_key(key):
        return AppSetting.objects.select_related("data_type").filter(key=key, is_active=True).first()

    @staticmethod
    def active_matching(names=None, ids=None, keys=None, all_keys=False):
        """Active settings filtered by the first criterion given (names, ids, keys, all_keys).
        Returns None when no criterion is given."""
        qs = AppSetting.objects.filter(is_active=True)
        if names:
            qs = qs.filter(name__in=names)
        elif ids:
            qs = qs.filter(id__in=ids)
        elif keys:
            qs = qs.filter(key__in=keys)
        elif all_keys:
            qs = qs.filter(key__isnull=False)
        else:
            return None
        return qs.select_related("data_type")
