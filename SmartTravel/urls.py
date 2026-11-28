from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("accounts.urls")),
    path("travel/", include("travel.urls")),
    path("recommendations/", include("recommendations.urls")),
    path("bookings/", include("bookings.urls")),
    path("assistant/", include("assistant.urls")),
    path("get_flight_routes/", include("travel.urls", namespace="flight_routes")),
    path("compare/", include("comparison.urls")),
    path("agent/", include("travel_agent.urls")),
    path("feedback/", include("feedback.urls")),

    # Hotel Price Prediction
    path("hotel-predict/", include("hotel_price_ml.urls")),
]