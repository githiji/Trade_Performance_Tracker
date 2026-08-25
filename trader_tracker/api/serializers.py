from rest_framework import serializers

from trading.models import TradeEvent, TradeExecution, TradingAccount


class TradingAccountSerializer(serializers.ModelSerializer):
    display_name = serializers.SerializerMethodField()
    trade_count = serializers.SerializerMethodField()
    event_count = serializers.SerializerMethodField()
    can_delete = serializers.SerializerMethodField()

    class Meta:
        model = TradingAccount
        fields = [
            "id",
            "nickname",
            "account_number",
            "account_type",
            "status",
            "broker",
            "server",
            "currency",
            "leverage",
            "initial_balance",
            "is_active",
            "started_at",
            "passed_at",
            "closed_at",
            "created_at",
            "display_name",
            "trade_count",
            "event_count",
            "can_delete",
        ]
        read_only_fields = ["id", "is_active", "passed_at", "closed_at", "created_at"]

    def get_display_name(self, obj: TradingAccount) -> str:
        return obj.display_name()

    def get_can_delete(self, obj: TradingAccount) -> bool:
        return obj.can_delete()

    def get_trade_count(self, obj: TradingAccount) -> int:
        return getattr(obj, "trade_count", None) or obj.trades.count()

    def get_event_count(self, obj: TradingAccount) -> int:
        return getattr(obj, "event_count", None) or obj.events.count()

    def validate_account_number(self, value: str) -> str:
        account_number = (value or "").strip()
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user and user.is_authenticated:
            queryset = TradingAccount.objects.filter(user=user, account_number=account_number)
            if self.instance:
                queryset = queryset.exclude(pk=self.instance.pk)
            if queryset.exists():
                raise serializers.ValidationError("You already have an account with this account number.")
        return account_number

    def create(self, validated_data):
        request = self.context["request"]
        return TradingAccount.objects.create(user=request.user, **validated_data)


class TradeExecutionSerializer(serializers.ModelSerializer):
    class Meta:
        model = TradeExecution
        fields = [
            "id",
            "trade",
            "account",
            "deal_id",
            "order_id",
            "position_id",
            "execution_type",
            "side",
            "volume",
            "price",
            "pnl",
            "commission",
            "swap",
            "fee",
            "executed_at",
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
            "position_id",
            "deal_id",
            "order_id",
            "event",
            "status",
            "symbol",
            "side",
            "volume",
            "price",
            "profit",
            "message",
            "raw_data",
            "processed",
            "processing_error",
            "event_time",
            "created_at",
            "synced",
        ]
        read_only_fields = ["id", "created_at"]
