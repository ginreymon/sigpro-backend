from django.urls import path

from apps.common.views.work_session_view import WorkSessionView

urlpatterns = [
    path("work-sessions/", WorkSessionView.as_view(), name="dashboard-work-sessions"),
]
