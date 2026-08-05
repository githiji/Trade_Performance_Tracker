from django.urls import path
import api.views as api_views

urlpatterns = [
    path("login/", api_views.login),
    path("me/", api_views.me),
    path("accounts/", api_views.list_accounts),
    path("events/batch/", api_views.upload_events),
]