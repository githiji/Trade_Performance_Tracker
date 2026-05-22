from django.conf import settings
from django.conf.urls.static import static
from django.urls import path

from . import views


urlpatterns = [
    path("", views.home, name="home"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("add/", views.collect_trades, name="add"),
    path("journal/", views.journal, name="journal"),
    path("journal/<int:entry_id>/edit/", views.edit_journal_entry, name="edit_journal_entry"),
    path("journal/<int:entry_id>/delete/", views.delete_journal_entry, name="delete_journal_entry"),
    path("trades/<int:trade_id>/delete/", views.delete_trade, name="delete_trade"),
    path("trades/<int:trade_id>/edit/", views.edit_trade, name="edit_trade"),
    path("strategy/", views.strategy_performance, name="strategy"),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
