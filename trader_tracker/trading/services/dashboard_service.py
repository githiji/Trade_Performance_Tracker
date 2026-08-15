from datetime import date, timedelta
from decimal import Decimal
from django.db.models import Avg, Count, Q, Sum
from django.utils import timezone

from trading.models import Strategy, Trade, TradingAccount, UserProfile


class DashboardService:
    @staticmethod
    def get_account_queryset(user, account_id=None):
        accounts = TradingAccount.objects.filter(user=user)
        if account_id:
            accounts = accounts.filter(id=account_id)
        return accounts

    @staticmethod
    def get_portfolio_summary(user, account_id=None):
        if account_id:
            account = TradingAccount.objects.filter(user=user, id=account_id).first()
            if account:
                trades = Trade.objects.filter(user=user, account=account)
                pnl = trades.aggregate(Sum("profit_loss"))["profit_loss__sum"] or Decimal("0")
                initial = account.initial_balance or Decimal("0")
                return {
                    "total_balance": initial + pnl,
                    "total_pnl": pnl,
                    "total_trades": trades.count(),
                    "win_rate": DashboardService._win_rate(trades),
                }

        user_accounts = TradingAccount.objects.filter(user=user)
        trades = Trade.objects.filter(user=user)
        total_pnl = trades.aggregate(Sum("profit_loss"))["profit_loss__sum"] or Decimal("0")

        if user_accounts.exists():
            total_initial = user_accounts.aggregate(Sum("initial_balance"))["initial_balance__sum"] or Decimal("0")
            account_trades_pnl = (
                Trade.objects.filter(user=user, account__in=user_accounts).aggregate(Sum("profit_loss"))[
                    "profit_loss__sum"
                ]
                or Decimal("0")
            )
            total_balance = total_initial + account_trades_pnl
        else:
            profile = UserProfile.objects.filter(user=user).first()
            initial = (profile.starting_balance if profile else Decimal("0")) or Decimal("0")
            total_balance = initial + total_pnl

        return {
            "total_balance": total_balance,
            "total_pnl": total_pnl,
            "total_trades": trades.count(),
            "win_rate": DashboardService._win_rate(trades),
        }

    @staticmethod
    def get_account_statistics(user, account_id=None):
        accounts = DashboardService.get_account_queryset(user, account_id)
        account_stats = []
        for account in accounts:
            trades = Trade.objects.filter(user=user, account=account)
            pnl = trades.aggregate(Sum("profit_loss"))["profit_loss__sum"] or Decimal("0")
            initial = account.initial_balance or Decimal("0")
            account_stats.append(
                {
                    "account": account,
                    "balance": initial + pnl,
                    "pnl": pnl,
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

    @staticmethod
    def apply_time_filter(queryset, time_preset):
        if not time_preset or time_preset == "all":
            return queryset

        today = timezone.localdate() if hasattr(timezone, "localdate") else date.today()

        if time_preset == "today":
            return queryset.filter(date=today)
        elif time_preset == "7d":
            return queryset.filter(date__gte=today - timedelta(days=7))
        elif time_preset == "30d":
            return queryset.filter(date__gte=today - timedelta(days=30))
        elif time_preset == "this_month":
            return queryset.filter(date__gte=today.replace(day=1))
        elif time_preset == "3m":
            return queryset.filter(date__gte=today - timedelta(days=90))

        return queryset

    @staticmethod
    def calculate_performance_summary(trades):
        total_trades = trades.count()
        wins_qs = trades.filter(profit_loss__gt=0)
        losses_qs = trades.filter(profit_loss__lt=0)
        be_qs = trades.filter(profit_loss=0)

        winning_trades = wins_qs.count()
        losing_trades = losses_qs.count()
        breakeven_trades = be_qs.count()

        gross_profit = wins_qs.aggregate(Sum("profit_loss"))["profit_loss__sum"] or Decimal("0")
        gross_loss = losses_qs.aggregate(Sum("profit_loss"))["profit_loss__sum"] or Decimal("0")
        total_pnl = trades.aggregate(Sum("profit_loss"))["profit_loss__sum"] or Decimal("0")

        win_rate = round((winning_trades / total_trades) * 100, 1) if total_trades else 0.0
        loss_rate = round((losing_trades / total_trades) * 100, 1) if total_trades else 0.0

        avg_trade = (total_pnl / total_trades) if total_trades else Decimal("0")
        avg_winner = (gross_profit / winning_trades) if winning_trades else Decimal("0")
        avg_loser = (gross_loss / losing_trades) if losing_trades else Decimal("0")

        abs_loss = abs(gross_loss)
        if abs_loss > Decimal("0"):
            profit_factor = round(float(gross_profit / abs_loss), 2)
        elif gross_profit > Decimal("0"):
            profit_factor = round(float(gross_profit), 2)
        else:
            profit_factor = 0.0

        largest_win = wins_qs.order_by("-profit_loss").values_list("profit_loss", flat=True).first() or Decimal("0")
        largest_loss = losses_qs.order_by("profit_loss").values_list("profit_loss", flat=True).first() or Decimal("0")

        expectancy = avg_trade

        return {
            "total_trades": total_trades,
            "winning_trades": winning_trades,
            "losing_trades": losing_trades,
            "breakeven_trades": breakeven_trades,
            "win_rate": win_rate,
            "loss_rate": loss_rate,
            "gross_profit": gross_profit,
            "gross_loss": gross_loss,
            "total_pnl": total_pnl,
            "avg_trade": avg_trade,
            "avg_winner": avg_winner,
            "avg_loser": avg_loser,
            "profit_factor": profit_factor,
            "largest_win": largest_win,
            "largest_loss": largest_loss,
            "expectancy": expectancy,
        }

    @staticmethod
    def calculate_daily_performance(trades):
        daily_records = list(
            trades.values("date")
            .annotate(
                daily_pnl=Sum("profit_loss"),
                trade_count=Count("id")
            )
            .order_by("date")
        )

        total_trading_days = len(daily_records)
        winning_days = [r for r in daily_records if r["daily_pnl"] > Decimal("0")]
        losing_days = [r for r in daily_records if r["daily_pnl"] < Decimal("0")]
        breakeven_days = [r for r in daily_records if r["daily_pnl"] == Decimal("0")]

        winning_days_count = len(winning_days)
        losing_days_count = len(losing_days)
        breakeven_days_count = len(breakeven_days)

        winning_days_pct = round((winning_days_count / total_trading_days) * 100, 1) if total_trading_days else 0.0
        losing_days_pct = round((losing_days_count / total_trading_days) * 100, 1) if total_trading_days else 0.0
        breakeven_days_pct = round((breakeven_days_count / total_trading_days) * 100, 1) if total_trading_days else 0.0

        best_day = max((r["daily_pnl"] for r in daily_records), default=Decimal("0"))
        worst_day = min((r["daily_pnl"] for r in daily_records), default=Decimal("0"))

        sum_win_days = sum((r["daily_pnl"] for r in winning_days), Decimal("0"))
        avg_win_day = (sum_win_days / winning_days_count) if winning_days_count else Decimal("0")

        sum_loss_days = sum((r["daily_pnl"] for r in losing_days), Decimal("0"))
        avg_loss_day = (sum_loss_days / losing_days_count) if losing_days_count else Decimal("0")

        total_daily_pnl = sum((r["daily_pnl"] for r in daily_records), Decimal("0"))
        avg_daily_pnl = (total_daily_pnl / total_trading_days) if total_trading_days else Decimal("0")

        max_win_streak = 0
        current_win_streak = 0
        max_loss_streak = 0
        current_loss_streak = 0

        for r in daily_records:
            pnl = r["daily_pnl"]
            if pnl > Decimal("0"):
                current_win_streak += 1
                current_loss_streak = 0
                if current_win_streak > max_win_streak:
                    max_win_streak = current_win_streak
            elif pnl < Decimal("0"):
                current_loss_streak += 1
                current_win_streak = 0
                if current_loss_streak > max_loss_streak:
                    max_loss_streak = current_loss_streak
            else:
                current_win_streak = 0
                current_loss_streak = 0

        chart_dates = [r["date"].strftime("%Y-%m-%d") for r in daily_records]
        chart_pnl = [float(r["daily_pnl"]) for r in daily_records]

        return {
            "total_trading_days": total_trading_days,
            "winning_days_count": winning_days_count,
            "losing_days_count": losing_days_count,
            "breakeven_days_count": breakeven_days_count,
            "winning_days_pct": winning_days_pct,
            "losing_days_pct": losing_days_pct,
            "breakeven_days_pct": breakeven_days_pct,
            "best_day": best_day,
            "worst_day": worst_day,
            "avg_win_day": avg_win_day,
            "avg_loss_day": avg_loss_day,
            "avg_daily_pnl": avg_daily_pnl,
            "max_win_streak": max_win_streak,
            "max_loss_streak": max_loss_streak,
            "chart_dates": chart_dates,
            "chart_pnl": chart_pnl,
        }

    @staticmethod
    def calculate_drawdown_metrics(starting_balance, trades):
        equity_trades = trades.order_by("date", "id")
        running_balance = starting_balance
        peak_balance = starting_balance
        max_drawdown = Decimal("0")
        max_drawdown_pct = 0.0

        for trade in equity_trades:
            running_balance += (trade.profit_loss or Decimal("0"))
            if running_balance > peak_balance:
                peak_balance = running_balance
            dd = peak_balance - running_balance
            if dd > max_drawdown:
                max_drawdown = dd
                if peak_balance > Decimal("0"):
                    max_drawdown_pct = float(round((dd / peak_balance) * 100, 2))

        current_drawdown = peak_balance - running_balance
        current_drawdown_pct = (
            float(round((current_drawdown / peak_balance) * 100, 2))
            if peak_balance > Decimal("0")
            else 0.0
        )

        return {
            "current_drawdown": current_drawdown,
            "current_drawdown_pct": current_drawdown_pct,
            "max_drawdown": max_drawdown,
            "max_drawdown_pct": max_drawdown_pct,
            "peak_balance": peak_balance,
        }

    @staticmethod
    def calculate_strategy_performance(user, trades):
        user_strategies = Strategy.objects.filter(user=user)
        strategy_stats = []

        for strat in user_strategies:
            strat_trades = trades.filter(strategy=strat)
            count = strat_trades.count()
            if count == 0:
                continue

            wins = strat_trades.filter(profit_loss__gt=0).count()
            pnl = strat_trades.aggregate(Sum("profit_loss"))["profit_loss__sum"] or Decimal("0")
            win_rate = round((wins / count) * 100, 1) if count else 0.0

            gross_profit = strat_trades.filter(profit_loss__gt=0).aggregate(Sum("profit_loss"))["profit_loss__sum"] or Decimal("0")
            gross_loss = strat_trades.filter(profit_loss__lt=0).aggregate(Sum("profit_loss"))["profit_loss__sum"] or Decimal("0")
            abs_loss = abs(gross_loss)
            if abs_loss > Decimal("0"):
                pf = round(float(gross_profit / abs_loss), 2)
            elif gross_profit > Decimal("0"):
                pf = round(float(gross_profit), 2)
            else:
                pf = 0.0

            strategy_stats.append({
                "strategy": strat,
                "name": strat.name,
                "trades": count,
                "wins": wins,
                "win_rate": win_rate,
                "pnl": pnl,
                "profit_factor": pf,
            })

        unassigned_trades = trades.filter(strategy__isnull=True)
        unassigned_count = unassigned_trades.count()
        if unassigned_count > 0:
            unassigned_wins = unassigned_trades.filter(profit_loss__gt=0).count()
            unassigned_pnl = unassigned_trades.aggregate(Sum("profit_loss"))["profit_loss__sum"] or Decimal("0")
            unassigned_wr = round((unassigned_wins / unassigned_count) * 100, 1) if unassigned_count else 0.0
            gross_profit = unassigned_trades.filter(profit_loss__gt=0).aggregate(Sum("profit_loss"))["profit_loss__sum"] or Decimal("0")
            gross_loss = unassigned_trades.filter(profit_loss__lt=0).aggregate(Sum("profit_loss"))["profit_loss__sum"] or Decimal("0")
            abs_loss = abs(gross_loss)
            if abs_loss > Decimal("0"):
                pf = round(float(gross_profit / abs_loss), 2)
            elif gross_profit > Decimal("0"):
                pf = round(float(gross_profit), 2)
            else:
                pf = 0.0

            strategy_stats.append({
                "strategy": None,
                "name": "General / Unassigned",
                "trades": unassigned_count,
                "wins": unassigned_wins,
                "win_rate": unassigned_wr,
                "pnl": unassigned_pnl,
                "profit_factor": pf,
            })

        strategy_stats.sort(key=lambda s: s["pnl"], reverse=True)
        return strategy_stats
