from django.urls import path

from .views.satellite_order_detail_view import SatelliteOrderDetailView
from .views.satellite_priorities_view import SatellitePrioritiesView
from .views.satellite_priority_orders_view import (
    SatelliteInputsSentView, SatellitePickupDaysView, SatellitePriorityOrdersView, SatellitePriorityPublishView,
)

urlpatterns = [
    path("production-orders/detail/", SatelliteOrderDetailView.as_view(), name="satellite-order-detail-query"),
    path(
        "<uuid:satellite_uuid>/production-orders/<str:doc_type>/<int:number>/",
        SatelliteOrderDetailView.as_view(),
        name="satellite-order-detail",
    ),
    path("priorities/", SatellitePrioritiesView.as_view(), name="satellite-priorities"),
    path("priorities/<uuid:satellite_uuid>/orders/", SatellitePriorityOrdersView.as_view(), name="satellite-priority-orders"),
    path(
        "priorities/<uuid:satellite_uuid>/orders/<int:op_rowid>/inputs-sent/",
        SatelliteInputsSentView.as_view(),
        name="satellite-priority-inputs-sent",
    ),
    path("priorities/<uuid:satellite_uuid>/pickup-days/", SatellitePickupDaysView.as_view(), name="satellite-pickup-days"),
    path("priorities/<uuid:satellite_uuid>/publish/", SatellitePriorityPublishView.as_view(), name="satellite-priority-publish"),
]
