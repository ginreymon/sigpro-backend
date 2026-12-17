from apps.user.serializers.satellite_account_serializers import (
    SatelliteRegisterSerializer,
    SatelliteUpdateSerializer,
)
from apps.user.views.user_view import UserViewSet
from core import option_keys as opt


class SatelliteAccountViewSet(UserViewSet):
    """Account management for satellite users only; the role is resolved by the backend."""

    write_options = (opt.SATELLITE_ACCOUNTS,)
    read_options = (opt.SATELLITE_ACCOUNTS,)
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        return (
            super().get_queryset()
            .filter(employee_link__employee_local__is_satellite=True)
            .prefetch_related("employee_link__employee_local__pickup_days")
        )

    def get_serializer_class(self):
        return SatelliteRegisterSerializer if self.action == "create" else SatelliteUpdateSerializer
