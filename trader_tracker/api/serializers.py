from rest_framework import serializers

from trading.models import TradeEvent, TradingAccount


class TradingAccountSerializer(serializers.ModelSerializer):
    class Meta:
        model = TradingAccount
        fields = [
            "id",
            "account_number",
            "broker",
            "server",
            "nickname",
            "currency",
            "leverage",
            "initial_balance",
            "is_active",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]


class TradeEventSerializer(serializers.ModelSerializer):
    account_number = serializers.ReadOnlyField(source="account.account_number")

    class Meta:
        model = TradeEvent
        fields = [
            "id",
            "event_id",
            "account",
            "account_number",
            "event",
            "status",
            "symbol",
            "side",
            "volume",
            "price",
            "profit",
            "message",
            "event_time",
            "created_at",
            "synced",
        ]
        read_only_fields = ["id", "created_at"]