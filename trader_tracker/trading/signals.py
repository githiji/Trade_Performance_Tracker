from django.db.models.signals import post_save, pre_delete, pre_save
from django.dispatch import receiver
from decimal import Decimal

from .models import JournalEntry, Strategy

JOURNAL_OUTCOME_TO_TRADE_OUTCOME = {
    "win": "W",
    "w": "W",
    "loss": "L",
    "l": "L",
}


def _strategy_outcome(instance):
    return JOURNAL_OUTCOME_TO_TRADE_OUTCOME.get(
        (instance.strategy_outcome or "").lower()
    )


def _trade_pnl(trade):
    try:
        return Decimal(trade.profit_loss or 0)
    except Exception:
        return Decimal(0)


def _strategy_impact(instance):
    trade = instance.trade
    if not instance.followed_strategy or not trade or not trade.strategy:
        return None

    outcome = _strategy_outcome(instance)
    if not outcome:
        return None

    return {
        "strategy_id": trade.strategy_id,
        "trade_id": trade.id,
        "outcome": outcome,
        "pnl": _trade_pnl(trade),
    }


def _apply_strategy_impact(impact, direction):
    if not impact:
        return

    strategy = Strategy.objects.get(id=impact["strategy_id"])
    outcome = impact["outcome"]

    win_change = 0
    loss_change = 0
    if outcome == "W":
        win_change = direction
    elif outcome == "L":
        loss_change = direction

    strategy.wins = max((strategy.wins or 0) + win_change, 0)
    strategy.losses = max((strategy.losses or 0) + loss_change, 0)
    strategy.total_trades = max((strategy.total_trades or 0) + direction, 0)
    strategy.total_pnl += impact["pnl"] * direction
    strategy.save()


def _sync_trade_strategy_fields(trade_id, excluded_entry_id=None):
    if not trade_id:
        return

    latest_counted_entry = JournalEntry.objects.filter(
        trade_id=trade_id,
        counted=True,
    ).exclude(
        id=excluded_entry_id
    ).order_by("-date", "-id").first()

    from .models import Trade

    try:
        trade = Trade.objects.get(id=trade_id)
    except Trade.DoesNotExist:
        return

    if latest_counted_entry:
        trade.followed_strategy = True
        trade.strategy_outcome = _strategy_outcome(latest_counted_entry)
    else:
        trade.followed_strategy = False
        trade.strategy_outcome = None

    trade.save(update_fields=["followed_strategy", "strategy_outcome"])


@receiver(pre_save, sender=JournalEntry)
def store_previous_strategy_impact(sender, instance, **kwargs):
    if not instance.pk:
        instance._previous_strategy_impact = None
        instance._previous_trade_id = None
        return

    try:
        previous = JournalEntry.objects.get(pk=instance.pk)
    except JournalEntry.DoesNotExist:
        instance._previous_strategy_impact = None
        instance._previous_trade_id = None
        return

    instance._previous_strategy_impact = (
        _strategy_impact(previous) if previous.counted else None
    )
    instance._previous_trade_id = previous.trade_id


@receiver(post_save, sender=JournalEntry)
def update_strategy_stats(sender, instance, created, **kwargs):
    """
    Keep Strategy performance in sync when a JournalEntry is created or edited.
    """

    previous_impact = getattr(instance, "_previous_strategy_impact", None)
    previous_trade_id = getattr(instance, "_previous_trade_id", None)
    current_impact = _strategy_impact(instance)

    if previous_impact != current_impact:
        _apply_strategy_impact(previous_impact, -1)
        _apply_strategy_impact(current_impact, 1)

    should_be_counted = current_impact is not None
    if instance.counted != should_be_counted:
        JournalEntry.objects.filter(pk=instance.pk).update(
            counted=should_be_counted
        )
        instance.counted = should_be_counted

    affected_trade_ids = {
        trade_id for trade_id in [
            previous_trade_id,
            current_impact["trade_id"] if current_impact else instance.trade_id,
        ] if trade_id
    }

    for trade_id in affected_trade_ids:
        _sync_trade_strategy_fields(trade_id)


@receiver(pre_delete, sender=JournalEntry)
def remove_strategy_stats(sender, instance, **kwargs):
    """
    Reverse Strategy performance when a counted JournalEntry is deleted.
    """

    impact = _strategy_impact(instance) if instance.counted else None
    _apply_strategy_impact(impact, -1)

    if impact:
        _sync_trade_strategy_fields(
            impact["trade_id"],
            excluded_entry_id=instance.pk,
        )
