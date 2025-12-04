from django.db.models.signals import post_save
from django.dispatch import receiver
from decimal import Decimal

from .models import JournalEntry, Strategy


@receiver(post_save, sender=JournalEntry)
def update_strategy_stats(sender, instance, created, **kwargs):
    """
    When a new JournalEntry is created and it indicates the strategy was followed,
    update the related Strategy counters (wins, losses, total_trades, total_pnl).

    Notes:
    - Only runs on creation to avoid double-counting when editing.
    - Requires the JournalEntry to be linked to a Trade that has a Strategy.
    """
    if not created:
        return

    if not instance.followed_strategy:
        return

    trade = instance.trade
    if not trade or not trade.strategy:
        return

    strategy = trade.strategy

    outcome = (instance.strategy_outcome or '').lower()

    if outcome == 'win':
        strategy.wins = (strategy.wins or 0) + 1
    elif outcome == 'loss':
        strategy.losses = (strategy.losses or 0) + 1

    strategy.total_trades = (strategy.total_trades or 0) + 1

    try:
        pnl = Decimal(trade.profit_loss or 0)
    except Exception:
        pnl = Decimal(0)

    strategy.total_pnl = (strategy.total_pnl or Decimal(0)) + pnl

    strategy.save()
