from django.contrib import admin

from trading.models import JournalEntry, Tag, Trade, UserProfile


admin.site.register(UserProfile)
admin.site.register(Trade)
admin.site.register(Tag)
admin.site.register(JournalEntry)
