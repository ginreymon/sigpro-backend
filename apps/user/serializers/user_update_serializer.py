from django.contrib.auth.models import User
from rest_framework import serializers
from rest_framework.validators import UniqueValidator
from apps.people.serializers import EmployeeLocalSerializer
from apps.user.repositories.user_repository import UserRepository
from apps.user.services import user_service


class UserUpdateSerializer(serializers.ModelSerializer):

    username = serializers.CharField(
        required=False,
        validators=[
            UniqueValidator(
                queryset=User.objects.all(), message="El nombre de usuario ya existe"
            )
        ],
    )

    email = serializers.EmailField(required=False, allow_blank=True, allow_null=True)
    password = serializers.CharField(required=False, write_only=True, min_length=8, allow_blank=True)
    group_id = serializers.IntegerField(required=False, write_only=True)
    # Omitted = keep the link, null = remove it, id = (re)link to that employee.
    employee_local_id = serializers.IntegerField(required=False, allow_null=True, write_only=True)
    employee = serializers.SerializerMethodField(read_only=True)
    groups = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = User
        fields = ["id", "username", "email", "password", "group_id", "employee_local_id", "is_active", "employee", "groups",]

    def validate_username(self, value):
        # An "@" would let a username impersonate an email at login.
        if "@" in value:
            raise serializers.ValidationError("El nombre de usuario no puede contener @")
        return value

    def validate(self, attrs):

        # auth_user.email is NOT NULL: store "no email" as an empty string.
        if "email" in attrs and attrs["email"] is None:
            attrs["email"] = ""
        # Normalize so email lookups at login (case-insensitive) stay unambiguous.
        if attrs.get("email"):
            attrs["email"] = attrs["email"].strip().lower()
        email = attrs.get("email")
        group_id = attrs.get("group_id")

        user = self.instance
        employee_id = attrs.get("employee_local_id")

        # Satellite-only managers can only link satellite employees (and never unlink).
        if self.context.get("satellite_only") and "employee_local_id" in attrs:
            if employee_id is None or not UserRepository.employee_is_satellite(employee_id):
                raise serializers.ValidationError({"employee_local_id": "Debe ser un empleado satélite"})

        if employee_id is not None:
            if not UserRepository.employee_exists(employee_id):
                raise serializers.ValidationError({"employee_local_id": "El empleado no existe"})
            if UserRepository.employee_linked_to_other_user(employee_id, user):
                raise serializers.ValidationError({"employee_local_id": "El empleado ya tiene un usuario"})

        if email:
            if UserRepository.email_taken_by_other(email, user):
                raise serializers.ValidationError({"email": "El correo ya existe"})

        if group_id:
            if not UserRepository.group_exists(group_id):
                raise serializers.ValidationError({"group_id": "El rol no existe"})

        return attrs

    def update(self, instance, validated_data):
        relink_employee = "employee_local_id" in validated_data
        employee_id = validated_data.pop("employee_local_id", None)
        password = validated_data.pop("password", None)
        group_id = validated_data.pop("group_id", None)
        return user_service.update_user(
            instance, validated_data, password=password,
            employee_id=employee_id, relink_employee=relink_employee, group_id=group_id,
        )

    def get_employee(self, obj):

        if hasattr(obj, "employee_link"):
            employee = obj.employee_link.employee_local
            return EmployeeLocalSerializer(employee).data

        return None

    def get_groups(self, obj):
        return list(obj.groups.values("id", "name"))
