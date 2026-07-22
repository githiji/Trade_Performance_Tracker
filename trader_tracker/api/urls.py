from django.urls import path
import api.views as api_views

urlpatterns = [
    path("login/", api_views.login),
    path("me/", api_views.me),
    path("events/batch/", api_views.upload_events),
]