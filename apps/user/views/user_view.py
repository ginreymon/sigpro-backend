from django.contrib.auth.models import User
from core.views.base_model_view import BaseModelViewSet
from apps.user.serializers.user_update_serializer import UserUpdateSerializer
from rest_framework.response import Response
from rest_framework import status
from django_filters import rest_framework as filters
from core import option_keys as opt
from core.permissions import is_satellite_scoped


class UserFilter(filters.FilterSet):
    """All direct User fields (as before) plus the satellite flag of the linked employee."""

    is_satellite = filters.BooleanFilter(field_name="employee_link__employee_local__is_satellite")

    class Meta:
        model = User
        fields = "__all__"


class UserViewSet(BaseModelViewSet):
    write_options = (opt.USERS, opt.SATELLITE_ACCOUNTS)
    read_options = (opt.USERS, opt.SATELLITE_ACCOUNTS)

    filterset_class = UserFilter
    filterset_fields = None

    queryset = User.objects.select_related("employee_link__employee_local").prefetch_related("groups").order_by("username")
    search_fields = [
        "username",
        "email",
        "employee_link__employee_local__first_name",
        "employee_link__employee_local__last_name1",
        "employee_link__employee_local__id_number",
    ]
    serializer_class = UserUpdateSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        if is_satellite_scoped(self.request.user, self.request):
            queryset = queryset.filter(employee_link__employee_local__is_satellite=True)
        return queryset

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "satellite_only": is_satellite_scoped(self.request.user, self.request)}

    def destroy(self, request, *args, **kwargs):
        user = self.get_object()
        user.is_active = False
        user.save(update_fields=["is_active"])
        return Response(status=status.HTTP_204_NO_CONTENT)
