from django.urls import path
from . import views

urlpatterns = [
    path("", views.hotel_price_prediction, name="hotel_price_prediction"),
]