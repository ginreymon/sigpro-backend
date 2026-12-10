from django.urls import path

from .views.satellite_priorities_view import SatellitePrioritiesView

urlpatterns = [
    path("priorities/", SatellitePrioritiesView.as_view(), name="satellite-priorities"),
]
