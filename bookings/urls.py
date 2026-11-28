from django.urls import path
from . import views

app_name = "bookings"

urlpatterns = [
    path("bookings_home/", views.bookings_home, name="home"),
]