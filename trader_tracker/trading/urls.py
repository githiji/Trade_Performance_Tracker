from django.conf import settings
from django.conf.urls.static import static
from django.urls import path

from . import views


urlpatterns = [
    path("", views.home, name="home"),
    path("copier/", views.copier_download, name="copier"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("add/", views.collect_trades, name="add"),
    path("journal/", views.journal, name="journal"),
    path("journal/<int:entry_id>/edit/", views.edit_journal_entry, name="edit_journal_entry"),
    path("journal/<int:entry_id>/delete/", views.delete_journal_entry, name="delete_journal_entry"),
    path("trades/<int:trade_id>/delete/", views.delete_trade, name="delete_trade"),
    path("trades/<int:trade_id>/edit/", views.edit_trade, name="edit_trade"),
    path("strategy/", views.strategy_performance, name="strategy"),
    path("strategy/<int:strategy_id>/edit/", views.edit_strategy, name="edit_strategy"),
    path("strategy/<int:strategy_id>/delete/", views.delete_strategy, name="delete_strategy"),
    path("strategy/assign-unassigned/", views.assign_unassigned_trades, name="assign_unassigned_trades"),
    path("accounts/", views.accounts_list, name="accounts_list"),
    path("accounts/add/", views.create_account, name="create_account"),
    path("accounts/<int:account_id>/edit/", views.edit_account, name="edit_account"),
    path("accounts/<int:account_id>/archive/", views.archive_account, name="archive_account"),
    path("accounts/<int:account_id>/restore/", views.restore_account, name="restore_account"),
    path("accounts/<int:account_id>/mark-breached/", views.mark_account_breached, name="mark_account_breached"),
    path("accounts/<int:account_id>/mark-passed/", views.mark_account_passed, name="mark_account_passed"),
    path("accounts/<int:account_id>/mark-funded/", views.mark_account_funded, name="mark_account_funded"),
    path("accounts/<int:account_id>/delete/", views.delete_account, name="delete_account"),
    path(
    "journal/trade/<int:entry_id>/",
    views.trade_review,
    name="trade_review",
),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
