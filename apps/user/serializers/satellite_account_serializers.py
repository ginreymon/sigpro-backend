from rest_framework import serializers

from apps.user.serializers.register_serializer import RegisterSerializer
from apps.user.serializers.user_update_serializer import UserUpdateSerializer
from apps.user.services.satellite_account_service import get_satellite_group_id


class _SatelliteAccountMixin:
    """Satellite accounts: required email and satellite employee; the role is never taken from
    the request, it is always resolved from the SATELLITE_ROLE_ID setting."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.context["satellite_only"] = True

    def validate(self, attrs):
        attrs["group_id"] = get_satellite_group_id()
        return super().validate(attrs)


class SatelliteRegisterSerializer(_SatelliteAccountMixin, RegisterSerializer):
    email = serializers.EmailField(required=True, allow_blank=False)
    employee_local_id = serializers.IntegerField(write_only=True, required=True)

    class Meta(RegisterSerializer.Meta):
        fields = ["username", "email", "password", "employee_local_id", "is_active"]


class SatelliteUpdateSerializer(_SatelliteAccountMixin, UserUpdateSerializer):
    email = serializers.EmailField(required=True, allow_blank=False)
    employee_local_id = serializers.IntegerField(required=True, write_only=True)

    class Meta(UserUpdateSerializer.Meta):
        fields = ["id", "username", "email", "password", "employee_local_id", "is_active", "employee", "groups"]
