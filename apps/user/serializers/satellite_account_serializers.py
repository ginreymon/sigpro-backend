from django.db import transaction
from rest_framework import serializers

from apps.satellites.models import Weekday
from apps.satellites.services.pickup_day_service import set_pickup_weekdays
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


class _PickupWeekdaysMixin(serializers.Serializer):
    """`pickup_weekdays`: ISO weekdays (1=Monday .. 5=Friday) the satellite is visited on.
    Omitted on write = keep the current days; [] = clear them. Always present on read."""

    pickup_weekdays = serializers.ListField(
        child=serializers.ChoiceField(
            choices=Weekday.choices,
            error_messages={"invalid_choice": "Día de recogida inválido: debe estar entre 1 (lunes) y 5 (viernes)"},
        ),
        required=False,
        allow_empty=True,
        write_only=True,
    )

    def validate_pickup_weekdays(self, value):
        if len(set(value)) != len(value):
            raise serializers.ValidationError("Hay días de recogida repetidos")
        return value

    def _save_pickup_weekdays(self, user, weekdays):
        # Runs inside the caller's transaction: if it fails the account is rolled back too.
        # Satellite accounts always have an employee (validated), so the link exists.
        request = self.context.get("request")
        set_pickup_weekdays(user.employee_link.employee_local_id, weekdays, request.user if request else None)
        # The user may carry prefetched pickup days from the queryset: drop them so the response is fresh.
        getattr(user.employee_link.employee_local, "_prefetched_objects_cache", {}).pop("pickup_days", None)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        link = getattr(instance, "employee_link", None)
        # `.all()` hits the prefetch of the list view; sorted in Python to not break it.
        data["pickup_weekdays"] = (
            sorted(d.weekday for d in link.employee_local.pickup_days.all()) if link else []
        )
        return data


class SatelliteRegisterSerializer(_SatelliteAccountMixin, _PickupWeekdaysMixin, RegisterSerializer):
    email = serializers.EmailField(required=True, allow_blank=False)
    employee_local_id = serializers.IntegerField(write_only=True, required=True)

    class Meta(RegisterSerializer.Meta):
        fields = ["username", "email", "password", "employee_local_id", "is_active", "pickup_weekdays"]

    @transaction.atomic
    def create(self, validated_data):
        weekdays = validated_data.pop("pickup_weekdays", None)
        user = super().create(validated_data)
        if weekdays is not None:
            self._save_pickup_weekdays(user, weekdays)
        return user


class SatelliteUpdateSerializer(_SatelliteAccountMixin, _PickupWeekdaysMixin, UserUpdateSerializer):
    email = serializers.EmailField(required=True, allow_blank=False)
    employee_local_id = serializers.IntegerField(required=True, write_only=True)

    class Meta(UserUpdateSerializer.Meta):
        fields = [
            "id", "username", "email", "password", "employee_local_id", "is_active", "employee", "groups",
            "pickup_weekdays",
        ]

    @transaction.atomic
    def update(self, instance, validated_data):
        weekdays = validated_data.pop("pickup_weekdays", None)
        user = super().update(instance, validated_data)
        if weekdays is not None:
            self._save_pickup_weekdays(user, weekdays)
        return user
