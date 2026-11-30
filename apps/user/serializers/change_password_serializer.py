from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(required=True)
    new_password = serializers.CharField(required=True)

    def validate_new_password(self, value):
        if len(value) < 8:
            raise serializers.ValidationError(
                "La contraseña debe tener al menos 8 caracteres."
            )
        request = self.context.get("request")
        try:
            # Applies AUTH_PASSWORD_VALIDATORS (common, numeric-only, similarity to user attributes).
            validate_password(value, user=getattr(request, "user", None))
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages))
        return value
