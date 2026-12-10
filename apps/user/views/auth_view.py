from django.conf import settings
from django.middleware.csrf import get_token
from rest_framework import viewsets, status
from rest_framework.authentication import SessionAuthentication
from rest_framework.response import Response
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny,IsAuthenticated
from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError
from django.utils.crypto import get_random_string
from django.utils import timezone
from datetime import timedelta
from apps.user.serializers import (
    RegisterSerializer, ChangePasswordSerializer,
    PasswordResetEmailRequestSerializer, PasswordResetEmailConfirmSerializer,
)
from apps.people.models import AuthUserEmployee, EmployeeLocal
from apps.user.models import PasswordResetToken
from apps.user.services import otp_service, password_reset_service
from core.models.option import Option
from core.exceptions import error_response
from core.models.role_home_view import RoleHomeView
from core.permissions import has_option_access
from core.throttles import (
    ChallengeAttemptThrottle, LoginAttemptThrottle, ResetTokenThrottle, TokenRefreshThrottle,
)


def _set_refresh_cookie(response, refresh_token: str):
    """Stores the refresh token in an HttpOnly cookie scoped to the auth endpoints."""
    response.set_cookie(
        settings.REFRESH_COOKIE_NAME,
        refresh_token,
        max_age=settings.REFRESH_COOKIE_MAX_AGE,
        httponly=True,
        secure=settings.REFRESH_COOKIE_SECURE,
        samesite=settings.REFRESH_COOKIE_SAMESITE,
        path=settings.REFRESH_COOKIE_PATH,
    )


def _delete_refresh_cookie(response):
    response.delete_cookie(
        settings.REFRESH_COOKIE_NAME,
        path=settings.REFRESH_COOKIE_PATH,
        samesite=settings.REFRESH_COOKIE_SAMESITE,
    )


def _enforce_csrf(request):
    """Double-submit CSRF check (csrftoken cookie + X-CSRFToken header); raises 403 on failure."""
    SessionAuthentication().enforce_csrf(request)


def _resolve_home_view(group_ids: list) -> str:
    if not group_ids:
        return ''
    link = RoleHomeView.objects.filter(
        group_id__in=group_ids, is_active=True, home_view__is_active=True
    ).select_related('home_view').first()
    return link.home_view.key if link else ''


def build_refresh_token(user) -> RefreshToken:
    """The refresh token (with SIGPRO's claims) every kind of login hands out."""
    refresh = RefreshToken.for_user(user)

    groups = list(user.groups.values_list("name", flat=True))
    group_ids = list(user.groups.values_list("id", flat=True))
    refresh["username"] = user.username
    refresh["user_id"] = user.id
    refresh["groups"] = groups
    refresh["home_view"] = _resolve_home_view(group_ids)
    return refresh


class AuthViewSet(viewsets.ViewSet):

    @action(detail=False, methods=["post"], permission_classes=[IsAuthenticated], url_path='register')
    def register(self, request):

        if not has_option_access(request.user, "users"):
            return error_response(
                "No tiene permisos para realizar esta acción.", status_code=status.HTTP_403_FORBIDDEN,
                code="permission_denied", legacy={"message": "No tiene permisos para realizar esta acción."},
            )

        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        return Response(
            {
                "user": serializer.data,
                "user_id":user.id,
                "rol": list(user.groups.values_list("name", flat=True))
            },
            status=status.HTTP_201_CREATED,
        )

    @action(detail=False, methods=["post"], permission_classes=[AllowAny], url_path='login',
            throttle_classes=[LoginAttemptThrottle])
    def login(self, request):

        username = request.data.get("username")
        password = request.data.get("password")

        if not password or not username:
            return error_response(
                "Usuario y contraseña requeridos", code="missing_credentials",
                legacy={"message": "Usuario y contraseña requeridos"},
            )

        user = authenticate(username=username, password=password)

        if user is None:
            return error_response(
                "Credenciales inválidas", status_code=status.HTTP_401_UNAUTHORIZED,
                code="invalid_credentials", legacy={"error": "Credenciales inválidas"},
            )

        if getattr(user, "_login_via_email", False):
            # Logins made with the email address need the second factor before any JWT.
            if otp_service.send_code(user) == "send_failed":
                return error_response(
                    "No se pudo enviar el código de verificación", status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    code="otp_send_failed",
                )
            # "cooldown" means a still-valid code was sent moments ago; just ask for it.
            return Response(self._challenge_payload(user))

        if user.email:
            # Users with an email must log in with it (and the 2FA); their username cannot
            # skip the second factor. Answered only after the password is verified, so it
            # reveals nothing to anyone but the account owner.
            return error_response(
                "Este usuario debe ingresar con su correo electrónico.",
                status_code=status.HTTP_403_FORBIDDEN, code="email_login_required",
            )

        return self._issue_tokens(request, user)

    def _challenge_payload(self, user) -> dict:
        return {
            "two_factor_required": True,
            "challenge": otp_service.make_challenge(user),
            "expires_in": settings.OTP_TTL_SECONDS,
            "resend_in": settings.OTP_RESEND_SECONDS,
        }

    def _issue_tokens(self, request, user):
        refresh = build_refresh_token(user)

        # DUAL MODE: the refresh token is also returned in the body for clients that still
        # keep it in localStorage. Remove "refresh" from the body once they are migrated.
        response = Response(
            {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
            }
        )
        _set_refresh_cookie(response, str(refresh))
        get_token(request._request)  # makes the CSRF middleware set the csrftoken cookie
        return response

    @action(detail=False, methods=["post"], permission_classes=[AllowAny], url_path='login/verify',
            throttle_classes=[ChallengeAttemptThrottle])
    def login_verify(self, request):

        user_id = otp_service.read_challenge(request.data.get("challenge"))
        code = request.data.get("code")
        if user_id is None:
            return error_response(
                "La sesión de verificación expiró. Inicie sesión de nuevo.",
                status_code=status.HTTP_401_UNAUTHORIZED, code="invalid_challenge",
            )
        if not code:
            return error_response("Código requerido", code="missing_code")

        result = otp_service.verify_code(user_id, code)
        if result == "ok":
            user = User.objects.filter(pk=user_id, is_active=True).first()
            if user is not None:
                return self._issue_tokens(request, user)
            result = "expired"

        messages = {
            "invalid": ("Código incorrecto", status.HTTP_401_UNAUTHORIZED, "invalid_code"),
            "expired": ("El código venció. Solicite uno nuevo.", status.HTTP_401_UNAUTHORIZED, "code_expired"),
            "locked": ("Demasiados intentos. Solicite un código nuevo.", status.HTTP_429_TOO_MANY_REQUESTS, "too_many_attempts"),
            "busy": ("Intente de nuevo en unos segundos.", status.HTTP_429_TOO_MANY_REQUESTS, "busy"),
        }
        detail, status_code, error_code = messages[result]
        return error_response(detail, status_code=status_code, code=error_code)

    @action(detail=False, methods=["post"], permission_classes=[AllowAny], url_path='login/resend',
            throttle_classes=[ChallengeAttemptThrottle])
    def login_resend(self, request):

        user_id = otp_service.read_challenge(request.data.get("challenge"))
        user = User.objects.filter(pk=user_id, is_active=True).first() if user_id else None
        if user is None or not user.email:
            return error_response(
                "La sesión de verificación expiró. Inicie sesión de nuevo.",
                status_code=status.HTTP_401_UNAUTHORIZED, code="invalid_challenge",
            )

        result = otp_service.send_code(user)
        if result == "cooldown":
            return error_response(
                "Espere un momento antes de solicitar otro código.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS, code="resend_wait",
            )
        if result == "send_failed":
            return error_response(
                "No se pudo enviar el código de verificación", status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                code="otp_send_failed",
            )
        # New challenge: its lifetime restarts with the new code.
        return Response(self._challenge_payload(user))

    @action(detail=False, methods=["get"], permission_classes=[AllowAny], url_path='my-network')
    def my_network(self, request):
        # TEMPORARY diagnostic (remove once the internal-network rule is designed): echoes only
        # what the caller's own request carries, so nothing sensitive is exposed.
        meta = request.META
        return Response({
            "remote_addr": meta.get("REMOTE_ADDR"),
            "x_forwarded_for": meta.get("HTTP_X_FORWARDED_FOR"),
            "host": meta.get("HTTP_HOST"),
            "server_addr": meta.get("SERVER_NAME"),
        })

    @action(detail=False, methods=["post"], permission_classes=[AllowAny], url_path='token/refresh',
            throttle_classes=[TokenRefreshThrottle])
    def refresh_token(self, request):

        # The cookie takes precedence; the body is the DUAL MODE fallback for legacy clients.
        cookie_token = request.COOKIES.get(settings.REFRESH_COOKIE_NAME)
        from_cookie = bool(cookie_token)
        refresh_token = cookie_token or request.data.get("refresh")

        if not refresh_token:
            return error_response(
                "Refresh token requerido", code="missing_refresh_token",
                legacy={"error": "Refresh token requerido"},
            )

        # Only a cookie is sent automatically by the browser, so only it needs CSRF protection.
        if from_cookie:
            _enforce_csrf(request)

        try:
            refresh = RefreshToken(refresh_token)
            # A deactivated user must not keep renewing tokens until the refresh token expires.
            if not User.objects.filter(pk=refresh["user_id"], is_active=True).exists():
                raise TokenError("Usuario inactivo")
            access = str(refresh.access_token)

            # ROTATE_REFRESH_TOKENS: issue a new refresh token on every refresh.
            refresh.set_jti()
            refresh.set_exp()
            refresh.set_iat()

            data = {"access": access}
            if not from_cookie:
                data["refresh"] = str(refresh)  # legacy clients store it themselves

            response = Response(data)
            _set_refresh_cookie(response, str(refresh))  # also migrates legacy clients to the cookie
            get_token(request._request)
            return response

        except TokenError:
            response = error_response(
                "Refresh token inválido o expirado", status_code=status.HTTP_401_UNAUTHORIZED,
                code="invalid_refresh_token", legacy={"error": "Refresh token inválido o expirado"},
            )
            _delete_refresh_cookie(response)
            return response

    @action(detail=False, methods=["post"], permission_classes=[AllowAny], url_path='logout')
    def logout(self, request):
        # Only clears the cookie, so it needs neither authentication nor CSRF protection.
        response = Response(status=status.HTTP_204_NO_CONTENT)
        _delete_refresh_cookie(response)
        return response

    @action(detail=False, methods=["post"], permission_classes=[IsAuthenticated], url_path="change-password")
    def change_password(self, request):

        serializer = ChangePasswordSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)

        user = request.user

        old_password = serializer.validated_data["old_password"]
        new_password = serializer.validated_data["new_password"]

        if not user.check_password(old_password):
            return error_response(
                "Contraseña actual incorrecta", code="wrong_password",
                legacy={"message": "Contraseña actual incorrecta"},
            )

        if old_password == new_password:
            return error_response(
                "La nueva contraseña no puede ser igual a la anterior", code="same_password",
                legacy={"message": "La nueva contraseña no puede ser igual a la anterior"},
            )

        user.set_password(new_password)
        user.save(update_fields=["password"])

        return Response({"message": "Contraseña actualizada correctamente"})

    @action(detail=False, methods=["post"], permission_classes=[AllowAny], url_path="password-reset-request",
            throttle_classes=[LoginAttemptThrottle])
    def password_reset_request(self, request):

        id_number = request.data.get("id_number")
        username = request.data.get("username")

        if not id_number or not username:
            return error_response(
                "Usuario y número de identificación requeridos", code="missing_params",
                legacy={"message": "Usuario y número de identificación requeridos"},
            )

        try:
            employee = EmployeeLocal.objects.get(id_number=id_number)
            link = AuthUserEmployee.objects.get(employee_local=employee)
            user = link.auth_user

            if user.username != username:
                raise EmployeeLocal.DoesNotExist()

            if user.email:
                # Users with an email recover through the emailed link only; this flow has no
                # email proof, so it would bypass the email login's second factor.
                raise EmployeeLocal.DoesNotExist()

            token_string = get_random_string(64)

            PasswordResetToken.objects.create(
                user=user,
                token=token_string,
                expires_at=timezone.now() + timedelta(minutes=15)
            )

            return Response({
                "reset_token": token_string,
                "expires_in_minutes": 15
            })

        except (EmployeeLocal.DoesNotExist, AuthUserEmployee.DoesNotExist):
            # Same answer whether the employee does not exist or has no account, so the
            # endpoint does not reveal which employees have one (and never answers 500).
            return Response({
                "message": "Datos inválidos"
            })

    @action(detail=False, methods=["post"], permission_classes=[AllowAny], url_path="password-reset-confirm",
            throttle_classes=[ResetTokenThrottle])
    def password_reset_confirm(self, request):

        token = request.data.get("token")
        new_password = request.data.get("new_password")

        if not token or not new_password:
            return error_response(
                "Token y contraseña requeridos", code="missing_params",
                legacy={"message": "Token y contraseña requeridos"},
            )

        try:
            reset_token = PasswordResetToken.objects.get(token=token)

            if not reset_token.is_valid():
                return error_response(
                    "Token expirado o usado", code="token_expired",
                    legacy={"message": "Token expirado o usado"},
                )

            user = reset_token.user
            if user.email:
                return error_response(
                    "Token inválido", code="invalid_token",
                    legacy={"message": "Token inválido"},
                )
            user.set_password(new_password)
            user.save()

            reset_token.is_used = True
            reset_token.save()

            return Response({"message": "Contraseña actualizada correctamente"})

        except PasswordResetToken.DoesNotExist:
            return error_response(
                "Token inválido", code="invalid_token",
                legacy={"message": "Token inválido"},
            )

    @action(detail=False, methods=["post"], permission_classes=[AllowAny], url_path="password-reset/email/request")
    def password_reset_email_request(self, request):

        serializer = PasswordResetEmailRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].strip()

        # Only an active account that is the sole owner of the email gets a link (same rule as
        # the email login). The answer is identical in every case, so nothing is revealed.
        matches = list(User.objects.filter(email__iexact=email, is_active=True)[:2])
        if len(matches) == 1:
            password_reset_service.send_reset_email(matches[0])

        return Response({"message": "Si el correo está registrado, recibirá las instrucciones."})

    @action(detail=False, methods=["post"], permission_classes=[AllowAny], url_path="password-reset/email/confirm")
    def password_reset_email_confirm(self, request):

        ip = request.META.get("REMOTE_ADDR", "-")
        if password_reset_service.is_locked(ip):
            return error_response(
                "Demasiados intentos. Intente más tarde.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS, code="too_many_attempts",
            )

        invalid = lambda: error_response(  # noqa: E731
            "El enlace es inválido o venció. Solicite uno nuevo.", code="invalid_token",
        )

        token = request.data.get("token")
        user_id = password_reset_service.peek_token(token)
        user = User.objects.filter(pk=user_id, is_active=True).exclude(email="").first() if user_id else None
        if user is None:
            password_reset_service.register_failure(ip)
            return invalid()

        # Password errors do not consume the token, so the user can fix them and retry.
        serializer = PasswordResetEmailConfirmSerializer(data=request.data, context={"user": user})
        serializer.is_valid(raise_exception=True)

        if password_reset_service.consume_token(token) != user.pk:
            password_reset_service.register_failure(ip)
            return invalid()

        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password"])

        # Deliberately no JWT or cookie: the user must log in (with the email 2FA) afterwards.
        return Response({"message": "Contraseña actualizada correctamente"})

    @action(detail=False, methods=["get"], permission_classes=[IsAuthenticated], url_path="has-access")
    def has_access(self, request):
        user = request.user
        option_id = request.query_params.get("optionId")

        if not option_id:
            return error_response(
                "optionId is required", code="missing_params",
                legacy={"message": "optionId is required"},
            )

        try:
            option_id = int(option_id)
        except ValueError:
            return error_response(
                "optionId must be an integer", code="invalid_param",
                legacy={"message": "optionId must be an integer"},
            )

        has_access = Option.objects.filter(
            id=option_id,
            state=True,
            module__state=True,
            group_options__group__in=user.groups.all(),
        ).exists()

        return Response({"optionId": option_id, "hasAccess": has_access})
