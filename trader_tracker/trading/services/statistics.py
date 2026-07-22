from django.db.models import Avg, Sum


def summarize_trades(trades):
    total_trades = trades.count()
    wins = trades.filter(profit_loss__gt=0).count()

    return {
        "total_pnl": trades.aggregate(Sum("profit_loss"))["profit_loss__sum"] or 0,
        "avg_pnl": trades.aggregate(Avg("profit_loss"))["profit_loss__avg"] or 0,
        "total_trades": total_trades,
        "wins": wins,
        "win_rate": round((wins / total_trades) * 100, 2) if total_trades else 0,
    }
