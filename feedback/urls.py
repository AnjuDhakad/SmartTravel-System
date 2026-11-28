from django.urls import path

from . import views

app_name = "feedback"

urlpatterns = [
    path("", views.feedback_home, name="home"),
    path("<int:feedback_id>/delete/", views.delete_feedback, name="delete"),
]
