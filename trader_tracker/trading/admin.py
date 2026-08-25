from django.contrib import admin

from trading.models import (
    JournalEntry,
    Strategy,
    Tag,
    Trade,
    TradeEvent,
    TradeExecution,
    TradingAccount,
    UserProfile,
)


admin.site.register(UserProfile)
admin.site.register(Trade)
admin.site.register(TradeExecution)
admin.site.register(Tag)
admin.site.register(JournalEntry)
admin.site.register(Strategy)
admin.site.register(TradeEvent)


@admin.register(TradingAccount)
class TradingAccountAdmin(admin.ModelAdmin):
    list_display = (
        "display_name",
        "user",
        "account_number",
        "broker",
        "server",
        "account_type",
        "status",
        "is_active",
        "created_at",
    )
    list_filter = ("status", "account_type", "broker", "is_active")
    search_fields = ("nickname", "account_number", "broker", "server", "user__username")
    readonly_fields = ("created_at",)
