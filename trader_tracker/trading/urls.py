from django.conf import settings
from django.conf.urls.static import static
from django.urls import path

from . import views


urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('add/', views.collect_trades, name='add'),
    path('journal/', views.journal, name='journal'),
    path('strategy/', views.strategy_performance, name='strategy'),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
