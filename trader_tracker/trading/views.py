from decimal import Decimal
import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST

from .forms import EditTradeForm, JournalEntryForm, StartingBalanceForm, TradeForm, TradingAccountForm
from .models import JournalEntry, Strategy, Tag, Trade, TradingAccount, UserProfile, TradeScreenshot
from .my_funcs import generate_ai_feedback, mt5_auto_collect, readfile
from .services.dashboard_service import DashboardService
from .services.statistics import summarize_trades


def _trade_model_has_field(field_name):
    return any(field.name == field_name for field in Trade._meta.fields)


def _user_journal_form(user, *args, account_id=None, **kwargs):
    form = JournalEntryForm(*args, user=user, **kwargs)
    queryset = Trade.objects.filter(user=user)
    if account_id:
        queryset = queryset.filter(account_id=account_id)
    form.fields["trade"].queryset = queryset
    return form


def _account_management_context(request, form=None):
    user_accounts = TradingAccount.objects.filter(user=request.user)

    status_filter = request.GET.get("status", "").strip()
    type_filter = request.GET.get("type", "").strip()
    broker_filter = request.GET.get("broker", "").strip()
    active_filter = request.GET.get("active", "").strip()
    query = request.GET.get("q", "").strip()

    accounts = user_accounts
    if status_filter:
        accounts = accounts.filter(status=status_filter)
    elif not request.GET.get("show_archived"):
        accounts = accounts.exclude(status=TradingAccount.AccountStatus.ARCHIVED)

    if type_filter:
        accounts = accounts.filter(account_type=type_filter)
    if broker_filter:
        accounts = accounts.filter(broker__icontains=broker_filter)
    if active_filter == "active":
        accounts = accounts.filter(is_active=True)
    elif active_filter == "inactive":
        accounts = accounts.filter(is_active=False)
    if query:
        accounts = accounts.filter(
            Q(nickname__icontains=query)
            | Q(account_number__icontains=query)
            | Q(broker__icontains=query)
            | Q(server__icontains=query)
        )

    accounts = accounts.annotate(
        trade_count=Count("trades", distinct=True),
        event_count=Count("events", distinct=True),
    )

    return {
        "accounts": accounts,
        "form": form or TradingAccountForm(user=request.user),
        "total_count": user_accounts.count(),
        "active_count": user_accounts.filter(is_active=True).count(),
        "inactive_count": user_accounts.filter(is_active=False).count(),
        "challenge_count": user_accounts.filter(account_type=TradingAccount.AccountType.CHALLENGE).count(),
        "funded_count": user_accounts.filter(
            Q(account_type=TradingAccount.AccountType.FUNDED) | Q(status=TradingAccount.AccountStatus.FUNDED)
        ).distinct().count(),
        "breached_count": user_accounts.filter(status=TradingAccount.AccountStatus.BREACHED).count(),
        "archived_count": user_accounts.filter(status=TradingAccount.AccountStatus.ARCHIVED).count(),
        "status_filter": status_filter,
        "type_filter": type_filter,
        "broker_filter": broker_filter,
        "active_filter": active_filter,
        "query": query,
        "status_choices": TradingAccount.AccountStatus.choices,
        "type_choices": TradingAccount.AccountType.choices,
    }


def home(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    return render(request, "trading/landing.html")


def copier_download(request):
    return render(request, "trading/copier.html")


@login_required(login_url="/login")
def collect_trades(request):
    if request.method == "POST":
        form = TradeForm(request.POST, request.FILES, user=request.user)

        if form.is_valid():
            tags = form.cleaned_data.get("tags", [])
            notes = form.cleaned_data.get("notes", "")

            if request.POST.get("mt5") == "collected":
                trades = mt5_auto_collect()
                if not trades:
                    form.add_error(None, "No trades collected from MT5.")
                    return render(request, "trading/add.html", {"form": form})
            else:
                html_file = form.cleaned_data.get("file")
                if not html_file:
                    form.add_error("file", "Please upload an MT4 or MT5 HTML report.")
                    return render(request, "trading/add.html", {"form": form})

                try:
                    trades = readfile(html_file.read())
                except Exception as error:
                    form.add_error("file", f"Error reading file: {error}")
                    return render(request, "trading/add.html", {"form": form})

            has_unique_id = _trade_model_has_field("unique_id")
            account = form.cleaned_data.get("account")
            selected_strategy = form.cleaned_data.get("strategy")
            followed_strategy = form.cleaned_data.get("followed_strategy", False)
            strategy_outcome = form.cleaned_data.get("strategy_outcome") or None
            saved_count = 0

            for index, trade_data in enumerate(trades):
                unique_id = trade_data.get("unique_id") or trade_data.get("ticket")

                if has_unique_id and unique_id:
                    unique_id = str(unique_id)
                    query = Trade.objects.filter(unique_id=unique_id, user=request.user)
                    if account:
                        query = query.filter(account=account)

                    if query.exists():
                        # If trade matching exact price/volume/profit exists, skip as true duplicate
                        profit_val = trade_data.get("profit") or trade_data.get("profit_loss", 0.0)
                        if query.filter(
                            instrument=trade_data["symbol"],
                            lot_size=trade_data["lot_size"],
                            profit_loss=profit_val,
                        ).exists():
                            continue

                        # Disambiguate unique_id for additional trades in the same session sharing ticket number
                        open_ts = trade_data["open_time"].strftime("%Y%m%d%H%M%S") if hasattr(trade_data["open_time"], "strftime") else str(trade_data["open_time"])
                        close_ts = trade_data.get("close_time").strftime("%Y%m%d%H%M%S") if hasattr(trade_data.get("close_time"), "strftime") else index
                        unique_id = f"{unique_id}_{open_ts}_{close_ts}"

                create_kwargs = {
                    "user": request.user,
                    "account": account,
                    "strategy": selected_strategy,
                    "date": trade_data["open_time"],
                    "instrument": trade_data["symbol"],
                    "direction": trade_data["type"],
                    "entry_price": trade_data["entry_price"],
                    "exit_price": trade_data["exit_price"],
                    "lot_size": trade_data["lot_size"],
                    "notes": notes,
                    "profit_loss": trade_data.get("profit") or trade_data.get("profit_loss", 0.0),
                    "followed_strategy": followed_strategy,
                    "strategy_outcome": strategy_outcome,
                }

                if has_unique_id and unique_id:
                    create_kwargs["unique_id"] = str(unique_id)

                trade = Trade.objects.create(**create_kwargs)
                trade.tags.set(tags)
                saved_count += 1

            if saved_count:
                messages.success(request, f"Imported {saved_count} trade(s).")
            else:
                messages.info(request, "No new trades were imported.")
            return redirect("dashboard")

        return render(request, "trading/add.html", {"form": form})

    form = TradeForm(user=request.user)
    return render(request, "trading/add.html", {"form": form})


@login_required(login_url="/login")
def dashboard(request):
    profile, created = UserProfile.objects.get_or_create(user=request.user)

    if request.method == "POST" and "balance_submit" in request.POST:
        balance_form = StartingBalanceForm(request.POST, instance=profile)
        if balance_form.is_valid():
            balance_form.save()
            return redirect("dashboard")
    else:
        balance_form = StartingBalanceForm(instance=profile)

    account_id = request.GET.get("account")
    accounts = TradingAccount.objects.filter(user=request.user).order_by("account_number")
    selected_account = accounts.filter(id=account_id).first() if account_id else None

    trades = Trade.objects.filter(user=request.user).select_related("account", "strategy")
    if selected_account:
        trades = trades.filter(account=selected_account)

    time_filter = request.GET.get("time_preset", "all").strip()
    if time_filter and time_filter != "all":
        trades = DashboardService.apply_time_filter(trades, time_filter)

    tag_id = request.GET.get("tag")
    instrument = request.GET.get("instrument")
    direction = request.GET.get("direction")
    start_date = request.GET.get("start_date")
    end_date = request.GET.get("end_date")
    result = request.GET.get("result")

    if tag_id:
        trades = trades.filter(tags__id=tag_id)
    if instrument:
        trades = trades.filter(instrument__icontains=instrument)
    if direction:
        trades = trades.filter(direction=direction)
    if start_date:
        trades = trades.filter(date__gte=parse_date(start_date))
    if end_date:
        trades = trades.filter(date__lte=parse_date(end_date))
    if result == "profit":
        trades = trades.filter(profit_loss__gt=0)
    elif result == "loss":
        trades = trades.filter(profit_loss__lt=0)

    display_trades = trades.order_by("-date", "-id")
    equity_trades = trades.order_by("date", "id")

    if selected_account:
        starting_balance = selected_account.initial_balance or Decimal("0")
    else:
        accounts_initial = accounts.aggregate(Sum("initial_balance"))["initial_balance__sum"]
        if accounts.exists() and accounts_initial is not None:
            starting_balance = accounts_initial
        else:
            starting_balance = profile.starting_balance or Decimal("0")

    running_total = starting_balance
    equity = []
    labels = []

    for trade in equity_trades:
        running_total += trade.profit_loss or Decimal("0")
        equity.append(float(running_total))
        labels.append(trade.date.strftime("%Y-%m-%d"))

    summary = summarize_trades(trades)
    total_pnl = summary["total_pnl"]
    avg_pnl = summary["avg_pnl"]
    total_trades = summary["total_trades"]
    win_rate = summary["win_rate"]

    dates = [trade.date.strftime("%Y-%m-%d") for trade in equity_trades]
    profits = [float(trade.profit_loss or 0) for trade in equity_trades]

    followed_qs = list(
        trades.filter(followed_strategy=True, strategy_outcome__in=["W", "L"]).order_by("-date")[:10]
    )
    followed_wins = sum(1 for trade in followed_qs if trade.strategy_outcome == "W")
    followed_losses = sum(1 for trade in followed_qs if trade.strategy_outcome == "L")
    strategy_total = followed_wins + followed_losses
    strategy_ratio = round((followed_wins / strategy_total) * 100, 2) if strategy_total else 0

    followed_count = trades.filter(followed_strategy=True).count()
    consistency_score = round((followed_count / total_trades) * 100, 2) if total_trades else 0
    remaining_ratio = 100 - strategy_ratio

    portfolio_summary = DashboardService.get_portfolio_summary(
        request.user, account_id=selected_account.id if selected_account else None
    )
    account_stats = DashboardService.get_account_statistics(request.user)

    # Advanced Analytics
    performance_summary = DashboardService.calculate_performance_summary(trades)
    daily_performance = DashboardService.calculate_daily_performance(trades)
    drawdown_metrics = DashboardService.calculate_drawdown_metrics(starting_balance, trades)
    strategy_breakdown = DashboardService.calculate_strategy_performance(request.user, trades)

    current_balance = portfolio_summary["total_balance"]
    balance_label = "Balance" if selected_account else "Total Balance"
    account_context_name = selected_account.display_name() if selected_account else "All Accounts"

    context = {
        "trades": display_trades,
        "equity": equity,
        "labels": labels,
        "dates_json": json.dumps(dates, cls=DjangoJSONEncoder),
        "profits_json": json.dumps(profits, cls=DjangoJSONEncoder),
        "daily_chart_dates_json": json.dumps(daily_performance["chart_dates"], cls=DjangoJSONEncoder),
        "daily_chart_pnl_json": json.dumps(daily_performance["chart_pnl"], cls=DjangoJSONEncoder),
        "avg_pnl": round(avg_pnl, 2),
        "total_pnl": round(total_pnl, 2),
        "win_rate": win_rate,
        "tags": Tag.objects.filter(user=request.user),
        "selected_tag": int(tag_id) if tag_id else None,
        "balance_form": balance_form,
        "strategy_ratio": strategy_ratio,
        "remaining_ratio": remaining_ratio,
        "consistency_score": consistency_score,
        "accounts": accounts,
        "selected_account": selected_account,
        "portfolio_summary": portfolio_summary,
        "account_stats": account_stats,
        "current_balance": round(current_balance, 2),
        "balance_label": balance_label,
        "account_context_name": account_context_name,
        "time_filter": time_filter,
        "performance_summary": performance_summary,
        "daily_performance": daily_performance,
        "drawdown_metrics": drawdown_metrics,
        "strategy_breakdown": strategy_breakdown,
    }

    return render(request, "trading/dashboard.html", context)


@login_required(login_url="/login")
def journal(request):
    account_id = request.GET.get("account")

    selected_account = None

    if account_id:
        selected_account = TradingAccount.objects.filter(
            user=request.user,
            id=account_id,
        ).first()

    if request.method == "POST":

        form = _user_journal_form(
            request.user,
            request.POST,
            request.FILES,
            account_id=selected_account.id if selected_account else None,
        )

        if form.is_valid():

            followed = form.cleaned_data.get("followed_strategy")
            outcome = form.cleaned_data.get("strategy_outcome")

            if followed and not outcome:
                messages.error(
                    request,
                    "Please select a strategy outcome.",
                )

                entries = JournalEntry.objects.filter(
                    user=request.user
                ).order_by("-date")

                return render(
                    request,
                    "trading/journal.html",
                    {
                        "form": form,
                        "entries": entries,
                        "accounts": TradingAccount.objects.filter(
                            user=request.user
                        ),
                        "selected_account": selected_account,
                    },
                )

            # -------------------------------------------------
            # Save journal entry
            # -------------------------------------------------

            entry = form.save(commit=False)

            entry.user = request.user

            entry.auto_feedback = generate_ai_feedback(
                entry.entry,
                entry.emotion,
                entry.session,
            )

            entry.save()

            selected_strategy = form.cleaned_data.get("strategy")
            if selected_strategy and entry.trade:
                if entry.trade.strategy_id != selected_strategy.id:
                    entry.trade.strategy = selected_strategy
                    entry.trade.save(update_fields=["strategy"])

            # -------------------------------------------------
            # Save screenshots
            # -------------------------------------------------

            screenshot_mapping = {
                "entry_screenshot": "ENTRY",
                "management_screenshot": "MANAGEMENT",
                "exit_screenshot": "EXIT",
                "correlation_screenshot": "CORRELATION",
            }

            for field_name, screenshot_type in screenshot_mapping.items():

                image = form.cleaned_data.get(field_name)

                if image:

                    TradeScreenshot.objects.create(
                        journal_entry=entry,
                        image=image,
                        screenshot_type=screenshot_type,
                    )

            messages.success(
                request,
                "Journal entry added successfully.",
            )

            return redirect("journal")

        messages.error(
            request,
            "There was an error with your entry. Please check the form.",
        )

    else:

        form = _user_journal_form(
            request.user,
            account_id=selected_account.id if selected_account else None,
        )

    # ---------------------------------------------------------
    # Journal entries
    # ---------------------------------------------------------

    entries = JournalEntry.objects.filter(
        user=request.user
    )

    if selected_account:
        entries = entries.filter(
            trade__account=selected_account
        )

    entries = entries.order_by("-date")

    return render(
        request,
        "trading/journal.html",
        {
            "form": form,
            "entries": entries,
            "accounts": TradingAccount.objects.filter(
                user=request.user
            ),
            "selected_account": selected_account,
        },
    )


@login_required(login_url="/login")
def edit_journal_entry(request, entry_id):
    entry = get_object_or_404(JournalEntry, id=entry_id, user=request.user)

    if request.method == "POST":
        form = _user_journal_form(request.user, request.POST, request.FILES, instance=entry)
        if form.is_valid():
            followed = form.cleaned_data.get("followed_strategy")
            outcome = form.cleaned_data.get("strategy_outcome")

            if followed and not outcome:
                messages.error(request, "Please select a strategy outcome.")
            else:
                entry = form.save(commit=False)
                entry.user = request.user
                entry.auto_feedback = generate_ai_feedback(entry.entry, entry.emotion, entry.session)
                entry.save()

            selected_strategy = form.cleaned_data.get("strategy")
            if selected_strategy and entry.trade:
                if entry.trade.strategy_id != selected_strategy.id:
                    entry.trade.strategy = selected_strategy
                    entry.trade.save(update_fields=["strategy"])
                messages.success(request, "Journal entry updated.")
                return redirect("journal")
        else:
            messages.error(request, "There was an error with your entry. Please check the form.")
    else:
        form = _user_journal_form(request.user, instance=entry)

    entries = JournalEntry.objects.filter(user=request.user).order_by("-date")
    return render(
        request,
        "trading/journal.html",
        {"form": form, "entries": entries, "editing_entry": entry},
    )


@login_required(login_url="/login")
@require_POST
def delete_journal_entry(request, entry_id):
    entry = get_object_or_404(JournalEntry, id=entry_id, user=request.user)
    entry.delete()
    messages.success(request, "Journal entry deleted.")
    return redirect("journal")


@login_required(login_url="/login")
@require_POST
def delete_trade(request, trade_id):
    trade = get_object_or_404(Trade, id=trade_id, user=request.user)
    trade.delete()
    messages.success(request, "Trade deleted. Analytics updated.")
    return redirect("dashboard")


@login_required(login_url="/login")
def strategy_performance(request):
    if request.method == "POST":
        action = request.POST.get("action", "").strip()

        if action == "assign_unassigned":
            strategy_id = request.POST.get("target_strategy_id")
            if strategy_id:
                target_strat = get_object_or_404(Strategy, id=strategy_id, user=request.user)
                updated = Trade.objects.filter(user=request.user, strategy__isnull=True).update(strategy=target_strat)
                messages.success(request, f"Assigned {updated} trade(s) to '{target_strat.name}'.")
            else:
                messages.error(request, "Please select a strategy.")
            return redirect("strategy")

        elif action == "edit":
            strategy_id = request.POST.get("strategy_id")
            strategy = get_object_or_404(Strategy, id=strategy_id, user=request.user)
            name = request.POST.get("strategy_name", "").strip()
            description = request.POST.get("description", "").strip()
            is_active = request.POST.get("is_active") in ["on", "true", "1"]
            if name:
                strategy.name = name
                strategy.description = description
                strategy.is_active = is_active
                strategy.save(update_fields=["name", "description", "is_active"])
                messages.success(request, f"Strategy '{name}' updated successfully.")
            else:
                messages.error(request, "Strategy name cannot be empty.")
            return redirect("strategy")

        elif action == "delete":
            strategy_id = request.POST.get("strategy_id")
            strategy = get_object_or_404(Strategy, id=strategy_id, user=request.user)
            name = strategy.name
            Trade.objects.filter(strategy=strategy).update(strategy=None)
            strategy.delete()
            messages.success(request, f"Strategy '{name}' deleted successfully.")
            return redirect("strategy")

        else:
            strategy_name = request.POST.get("strategy_name", "").strip()
            description = request.POST.get("description", "").strip()
            if strategy_name:
                strat, created = Strategy.objects.get_or_create(
                    user=request.user,
                    name=strategy_name,
                    defaults={"description": description}
                )
                if not created:
                    if description:
                        strat.description = description
                        strat.save(update_fields=["description"])
                    messages.info(request, f"Strategy '{strategy_name}' already exists.")
                else:
                    messages.success(request, f"Strategy '{strategy_name}' created successfully.")
            return redirect("strategy")

    strategies = Strategy.objects.filter(user=request.user).order_by("-total_trades", "name")
    user_trades = Trade.objects.filter(user=request.user)
    entries = JournalEntry.objects.filter(user=request.user, followed_strategy=True)
    all_entries = JournalEntry.objects.filter(user=request.user)

    strategy_items = []
    total_wins = 0
    total_losses = 0
    total_trades = 0
    total_pnl = Decimal("0")
    total_gross_profit = Decimal("0")
    total_gross_loss = Decimal("0")

    for strat in strategies:
        strat_trades = user_trades.filter(strategy=strat)
        strat_trade_count = strat_trades.count()

        if (strat.total_trades or 0) > 0:
            s_trades = strat.total_trades or 0
            s_wins = strat.wins or 0
            s_losses = strat.losses or 0
            s_pnl = Decimal(str(strat.total_pnl or 0))
        elif strat_trade_count > 0:
            s_trades = strat_trade_count
            s_wins = strat_trades.filter(profit_loss__gt=0).count()
            s_losses = strat_trades.filter(profit_loss__lt=0).count()
            s_pnl = strat_trades.aggregate(Sum("profit_loss"))["profit_loss__sum"] or Decimal("0")
        else:
            s_trades = 0
            s_wins = strat.wins or 0
            s_losses = strat.losses or 0
            s_pnl = Decimal(str(strat.total_pnl or 0))

        if strat_trade_count > 0:
            gross_profit = strat_trades.filter(profit_loss__gt=0).aggregate(Sum("profit_loss"))["profit_loss__sum"] or Decimal("0")
            gross_loss = abs(strat_trades.filter(profit_loss__lt=0).aggregate(Sum("profit_loss"))["profit_loss__sum"] or Decimal("0"))
        else:
            gross_profit = Decimal(str(s_pnl)) if s_pnl > 0 else Decimal("0")
            gross_loss = abs(Decimal(str(s_pnl))) if s_pnl < 0 else Decimal("0")

        if gross_loss > Decimal("0"):
            pf = round(float(gross_profit / gross_loss), 2)
        elif gross_profit > Decimal("0"):
            pf = round(float(gross_profit), 2)
        else:
            pf = 0.0

        wr = round((s_wins / s_trades) * 100, 1) if s_trades > 0 else (
            round((s_wins / (s_wins + s_losses)) * 100, 1) if (s_wins + s_losses) > 0 else 0.0
        )
        avg_pnl = round(float(s_pnl / s_trades), 2) if s_trades > 0 else 0.0

        total_wins += s_wins
        total_losses += s_losses
        total_trades += s_trades
        total_pnl += s_pnl
        total_gross_profit += gross_profit
        total_gross_loss += gross_loss

        strat.effective_trades = s_trades
        strat.effective_wins = s_wins
        strat.effective_losses = s_losses
        strat.effective_win_rate = wr
        strat.effective_pnl = round(float(s_pnl), 2)
        strat.effective_profit_factor = pf
        strat.effective_avg_pnl = avg_pnl
        strategy_items.append(strat)

    unassigned_count = user_trades.filter(strategy__isnull=True).count()
    total_strategies = strategies.count()
    total_sessions = entries.count()
    total_entries_count = all_entries.count()
    discipline_score = (
        round((total_sessions / total_entries_count) * 100, 1)
        if total_entries_count > 0
        else (100.0 if total_sessions > 0 else 0.0)
    )

    total_win_loss = total_wins + total_losses
    overall_win_rate = (
        round((total_wins / total_win_loss) * 100, 1) if total_win_loss > 0 else 0.0
    )

    if total_gross_loss > Decimal("0"):
        overall_profit_factor = round(float(total_gross_profit / total_gross_loss), 2)
    elif total_gross_profit > Decimal("0"):
        overall_profit_factor = round(float(total_gross_profit), 2)
    else:
        overall_profit_factor = 0.0

    top_strategy = (
        max(strategy_items, key=lambda s: s.effective_pnl)
        if (strategy_items and any(s.effective_trades > 0 for s in strategy_items))
        else strategies.order_by("-total_pnl").first()
    )

    chart_data = {
        "labels": ["Wins", "Losses"],
        "data": [total_wins, total_losses],
        "win_rate": overall_win_rate,
        "total_trades": total_trades,
        "strategies": {
            "names": [s.name for s in strategy_items],
            "pnl": [s.effective_pnl for s in strategy_items],
            "win_rates": [s.effective_win_rate for s in strategy_items],
            "trades": [s.effective_trades for s in strategy_items],
            "wins": [s.effective_wins for s in strategy_items],
            "losses": [s.effective_losses for s in strategy_items],
        },
    }

    return render(
        request,
        "trading/strategy_stats.html",
        {
            "strategies": strategy_items,
            "entries": entries,
            "chart_data": json.dumps(chart_data, cls=DjangoJSONEncoder),
            "chart_data_obj": chart_data,
            "total_strategies": total_strategies,
            "total_trades": total_trades,
            "total_wins": total_wins,
            "total_losses": total_losses,
            "total_win_rate": overall_win_rate,
            "total_pnl": round(float(total_pnl), 2),
            "overall_profit_factor": overall_profit_factor,
            "top_strategy": top_strategy,
            "total_sessions": total_sessions,
            "discipline_score": discipline_score,
            "unassigned_trades_count": unassigned_count,
        },
    )


@login_required(login_url="/login")
@require_POST
def edit_strategy(request, strategy_id):
    strategy = get_object_or_404(Strategy, id=strategy_id, user=request.user)
    name = request.POST.get("strategy_name", "").strip()
    description = request.POST.get("description", "").strip()
    is_active = request.POST.get("is_active") in ["on", "true", "1"]
    if name:
        strategy.name = name
        strategy.description = description
        strategy.is_active = is_active
        strategy.save(update_fields=["name", "description", "is_active"])
        messages.success(request, f"Strategy '{name}' updated successfully.")
    else:
        messages.error(request, "Strategy name cannot be empty.")
    return redirect("strategy")


@login_required(login_url="/login")
@require_POST
def delete_strategy(request, strategy_id):
    strategy = get_object_or_404(Strategy, id=strategy_id, user=request.user)
    name = strategy.name
    Trade.objects.filter(strategy=strategy).update(strategy=None)
    strategy.delete()
    messages.success(request, f"Strategy '{name}' deleted successfully. Associated trades were preserved.")
    return redirect("strategy")


@login_required(login_url="/login")
@require_POST
def assign_unassigned_trades(request):
    strategy_id = request.POST.get("target_strategy_id")
    if not strategy_id:
        messages.error(request, "Please select a strategy.")
        return redirect("strategy")
    target_strat = get_object_or_404(Strategy, id=strategy_id, user=request.user)
    updated = Trade.objects.filter(user=request.user, strategy__isnull=True).update(strategy=target_strat)
    messages.success(request, f"Assigned {updated} trade(s) to '{target_strat.name}'.")
    return redirect("strategy")


@login_required(login_url="/login")
def edit_trade(request, trade_id):
    trade = get_object_or_404(Trade, id=trade_id, user=request.user)

    if request.method == "POST":
        form = EditTradeForm(request.POST, request.FILES, instance=trade, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Trade updated successfully.")
            return redirect("dashboard")
        messages.error(request, "Please correct the errors below.")
    else:
        form = EditTradeForm(instance=trade, user=request.user)

    return render(request, "trading/edit_trade.html", {"form": form, "trade": trade})


@login_required(login_url="/login")
def accounts_list(request):
    return render(request, "trading/accounts.html", _account_management_context(request))


@login_required(login_url="/login")
def create_account(request):
    if request.method == "POST":
        form = TradingAccountForm(request.POST, user=request.user)
        if form.is_valid():
            account = form.save(commit=False)
            account.user = request.user
            account.save()
            messages.success(request, f"Trading Account '{account.display_name()}' created successfully.")
            return redirect("accounts_list")
        else:
            messages.error(request, "Failed to create account. Please check the validation errors.")
            return render(
                request,
                "trading/accounts.html",
                _account_management_context(request, form=form),
                status=400,
            )
    return redirect("accounts_list")


@login_required(login_url="/login")
def edit_account(request, account_id):
    account = get_object_or_404(TradingAccount, id=account_id, user=request.user)

    if request.method == "POST":
        form = TradingAccountForm(request.POST, instance=account, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, f"Account '{account.display_name()}' updated successfully.")
            return redirect("accounts_list")
        else:
            messages.error(request, "Failed to update account. Please correct the errors below.")
    else:
        form = TradingAccountForm(instance=account, user=request.user)

    return render(request, "trading/edit_account.html", {"form": form, "account": account})


@login_required(login_url="/login")
@require_POST
def archive_account(request, account_id):
    account = get_object_or_404(TradingAccount, id=account_id, user=request.user)
    account.archive()
    messages.info(request, f"Account '{account.display_name()}' has been archived.")
    return redirect("accounts_list")


@login_required(login_url="/login")
@require_POST
def restore_account(request, account_id):
    account = get_object_or_404(TradingAccount, id=account_id, user=request.user)
    account.restore()
    messages.success(request, f"Account '{account.display_name()}' has been restored to Active.")
    return redirect("accounts_list")


@login_required(login_url="/login")
@require_POST
def mark_account_breached(request, account_id):
    account = get_object_or_404(TradingAccount, id=account_id, user=request.user)
    account.mark_breached()
    messages.warning(request, f"Account '{account.display_name()}' has been marked as Breached.")
    return redirect("accounts_list")


@login_required(login_url="/login")
@require_POST
def mark_account_passed(request, account_id):
    account = get_object_or_404(TradingAccount, id=account_id, user=request.user)
    account.mark_passed()
    messages.success(request, f"Account '{account.display_name()}' has been marked as Passed!")
    return redirect("accounts_list")


@login_required(login_url="/login")
@require_POST
def mark_account_funded(request, account_id):
    account = get_object_or_404(TradingAccount, id=account_id, user=request.user)
    account.mark_funded()
    messages.success(request, f"Account '{account.display_name()}' has been marked as Funded!")
    return redirect("accounts_list")


@login_required(login_url="/login")
@require_POST
def delete_account(request, account_id):
    account = get_object_or_404(TradingAccount, id=account_id, user=request.user)
    if not account.can_delete():
        messages.error(
            request,
            f"Cannot delete account '{account.display_name()}' because it has associated trades or events. Archive it instead.",
        )
        return redirect("accounts_list")

    try:
        account.delete()
    except ValidationError as error:
        messages.error(request, "; ".join(error.messages))
    else:
        messages.success(request, "Account deleted successfully.")
    return redirect("accounts_list")


@login_required(login_url="/login")
def trade_review(request, entry_id):
    entry = get_object_or_404(
        JournalEntry.objects.select_related(
            "trade",
            "trade__account",
            "trade__strategy",
        ),
        id=entry_id,
        user=request.user,
    )

    return render(
        request,
        "trading/trade_review.html",
        {
            "entry": entry,
            "trade": entry.trade,
        },
    )