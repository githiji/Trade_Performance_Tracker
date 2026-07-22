from rest_framework import serializers
from trading.models import TradeEvent


class TradeEventSerializer(serializers.ModelSerializer):

    class Meta:
        model = TradeEvent
        exclude = ["user" ]