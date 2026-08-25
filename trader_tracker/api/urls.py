from django.urls import path
import api.views as api_views

urlpatterns = [
    path("login/", api_views.login),
    path("me/", api_views.me),
    path("accounts/", api_views.list_accounts),
    path("accounts/<int:account_id>/", api_views.account_detail),
    path("accounts/<int:account_id>/archive/", api_views.archive_account),
    path("accounts/<int:account_id>/restore/", api_views.restore_account),
    path("accounts/<int:account_id>/mark-breached/", api_views.mark_account_breached),
    path("accounts/<int:account_id>/mark-passed/", api_views.mark_account_passed),
    path("accounts/<int:account_id>/mark-funded/", api_views.mark_account_funded),
    path("events/batch/", api_views.upload_events),
    path("reconcile/", api_views.reconcile_trades),
]
