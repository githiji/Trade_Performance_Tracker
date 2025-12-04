from django.apps import AppConfig


class TradingConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'trading'
    def ready(self):
        # Import signals to ensure they are registered
        try:
            import trading.signals  # noqa: F401
        except Exception:
            pass
