from django.contrib import admin

from trading.models import JournalEntry, Strategy, Tag, Trade, UserProfile, TradeEvent


admin.site.register(UserProfile)
admin.site.register(Trade)
admin.site.register(Tag)
admin.site.register(JournalEntry)
admin.site.register(Strategy)
admin.site.register(TradeEvent)
