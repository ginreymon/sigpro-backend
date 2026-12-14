from django.urls import path

from .views.satellite_production_order_view import SatelliteProductionOrderDetailView

urlpatterns = [
    path(
        "<uuid:uuid>/production-orders/<str:doc_type>/<int:number>/",
        SatelliteProductionOrderDetailView.as_view(),
        name="satellite-production-order-detail",
    ),
    # Same view, identity from the query string: ?type=&number=&satellite_id=
    path(
        "production-orders/detail/",
        SatelliteProductionOrderDetailView.as_view(),
        name="satellite-production-order-detail-query",
    ),
]
