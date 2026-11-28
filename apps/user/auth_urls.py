from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views.auth_view import AuthViewSet
from .views import oauth_view

router = DefaultRouter()
router.register(r"", AuthViewSet, basename="auth")

urlpatterns = [
    path("oauth/providers/", oauth_view.oauth_providers),
    path("oauth/<str:provider>/start/", oauth_view.oauth_start),
    path("oauth/<str:provider>/callback/", oauth_view.oauth_callback),
    path("", include(router.urls)),
]
