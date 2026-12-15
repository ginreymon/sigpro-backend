from django.urls import path

from .views.satellite_priorities_view import SatellitePrioritiesView
from .views.satellite_priority_orders_view import SatellitePriorityOrdersView, SatellitePriorityPublishView

urlpatterns = [
    path("priorities/", SatellitePrioritiesView.as_view(), name="satellite-priorities"),
    path("priorities/<uuid:satellite_uuid>/orders/", SatellitePriorityOrdersView.as_view(), name="satellite-priority-orders"),
    path("priorities/<uuid:satellite_uuid>/publish/", SatellitePriorityPublishView.as_view(), name="satellite-priority-publish"),
]
