from django.urls import path

from . import views

app_name = "comparison"

urlpatterns = [
    path("", views.compare_transport, name="compare"),
    path("api/", views.compare_api, name="api"),
    path("train-vs-flight/", views.compare_train_flight, name="train_flight"),
    path("train-vs-flight/api/", views.compare_train_flight_api, name="train_flight_api"),
]
