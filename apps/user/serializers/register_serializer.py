from rest_framework import serializers
from django.contrib.auth.models import User
from rest_framework.validators import UniqueValidator
from apps.user.repositories.user_repository import UserRepository
from apps.user.services import user_service


class RegisterSerializer(serializers.ModelSerializer):

    username = serializers.CharField(
        validators=[
            UniqueValidator(queryset=User.objects.all(), message="El nombre de usuario ya existe")
        ]
    )

    email = serializers.EmailField(required=False, allow_blank=True, allow_null=True)
    employee_local_id = serializers.IntegerField(write_only=True, required=False, allow_null=True)
    group_id = serializers.IntegerField(write_only=True, required=True)

    class Meta:
        model = User
        fields = ["username", "email", "password", "employee_local_id", "group_id", "is_active"]
        extra_kwargs = {"password": {"write_only": True}}

    def validate_username(self, value):
        # An "@" would let a username impersonate an email at login.
        if "@" in value:
            raise serializers.ValidationError("El nombre de usuario no puede contener @")
        return value

    def validate(self, attrs):

        employee_id = attrs.get("employee_local_id")
        group_id = attrs.get("group_id")
        # auth_user.email is NOT NULL: store "no email" as an empty string.
        if "email" in attrs and attrs["email"] is None:
            attrs["email"] = ""
        # Normalize so email lookups at login (case-insensitive) stay unambiguous.
        if attrs.get("email"):
            attrs["email"] = attrs["email"].strip().lower()
        email = attrs.get("email")

        if email and UserRepository.email_taken(email):
            raise serializers.ValidationError({"email": "El correo ya existe"})

        if self.context.get("satellite_only"):
            if employee_id is None or not UserRepository.employee_is_satellite(employee_id):
                raise serializers.ValidationError({"employee_local_id": "Debe ser un empleado satélite"})

        if employee_id is not None:
            if not UserRepository.employee_exists(employee_id):
                raise serializers.ValidationError(
                    {"employee_local_id": "El empleado no existe"}
                )

            if UserRepository.employee_has_user(employee_id):
                raise serializers.ValidationError(
                    {"employee_local_id": "El empleado ya tiene un usuario"}
                )

        if not UserRepository.group_exists(group_id):
            raise serializers.ValidationError({"group_id": "El rol no existe"})

        return attrs

    def create(self, validated_data):
        employee_id = validated_data.pop("employee_local_id", None)
        group_id = validated_data.pop("group_id")
        return user_service.register_user(group_id, employee_id, **validated_data)
