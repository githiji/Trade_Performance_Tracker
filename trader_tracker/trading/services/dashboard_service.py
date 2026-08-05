from django.db.models import Avg, Count, Sum

from trading.models import Trade, TradingAccount


class DashboardService:
    @staticmethod
    def get_account_queryset(user, account_id=None):
        accounts = TradingAccount.objects.filter(user=user)
        if account_id:
            accounts = accounts.filter(id=account_id)
        return accounts

    @staticmethod
    def get_portfolio_summary(user, account_id=None):
        trades = Trade.objects.filter(user=user)
        if account_id:
            trades = trades.filter(account_id=account_id)

        return {
            "total_balance": trades.aggregate(Sum("profit_loss"))["profit_loss__sum"] or 0,
            "total_pnl": trades.aggregate(Sum("profit_loss"))["profit_loss__sum"] or 0,
            "total_trades": trades.count(),
            "win_rate": DashboardService._win_rate(trades),
        }

    @staticmethod
    def get_account_statistics(user, account_id=None):
        accounts = DashboardService.get_account_queryset(user, account_id)
        account_stats = []
        for account in accounts:
            trades = Trade.objects.filter(user=user, account=account)
            account_stats.append(
                {
                    "account": account,
                    "balance": trades.aggregate(Sum("profit_loss"))["profit_loss__sum"] or 0,
                    "pnl": trades.aggregate(Sum("profit_loss"))["profit_loss__sum"] or 0,
                    "win_rate": DashboardService._win_rate(trades),
                    "trade_count": trades.count(),
                }
            )
        return account_stats

    @staticmethod
    def _win_rate(trades):
        total = trades.count()
        if not total:
            return 0
        wins = trades.filter(profit_loss__gt=0).count()
        return round((wins / total) * 100, 2)
