from rest_framework.exceptions import ValidationError

from apps.user.repositories.user_repository import UserRepository
from core.repositories.app_setting_repository import AppSettingRepository

SATELLITE_ROLE_KEY = "SATELLITE_ROLE_ID"


def get_satellite_group_id() -> int:
    """Role (auth_group id) every satellite account gets, read from the SATELLITE_ROLE_ID setting.

    Raises a 400 with a clear message when the setting is missing, not an integer or points to
    no role, so the account is neither created nor updated.
    """
    setting = AppSettingRepository.find_active_by_key(SATELLITE_ROLE_KEY)
    if setting is None:
        raise ValidationError({"non_field_errors": [f"Falta la configuración {SATELLITE_ROLE_KEY}."]})
    try:
        group_id = int(str(setting.value).strip())
    except (TypeError, ValueError):
        raise ValidationError({"non_field_errors": [f"La configuración {SATELLITE_ROLE_KEY} no es un número entero."]})
    if not UserRepository.group_exists(group_id):
        raise ValidationError({"non_field_errors": [f"El rol configurado en {SATELLITE_ROLE_KEY} no existe."]})
    return group_id
