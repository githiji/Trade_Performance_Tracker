import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.serializers.json import DjangoJSONEncoder
from django.db.models import Avg, Count, Q, Sum
from django.shortcuts import redirect, render
from django.utils.dateparse import parse_date

from .forms import JournalEntryForm, StartingBalanceForm, TradeForm
from .models import JournalEntry, Strategy, Tag, Trade, UserProfile
from .my_funcs import generate_ai_feedback, mt5_auto_collect, readfile


def _trade_model_has_field(field_name):
    return any(field.name == field_name for field in Trade._meta.fields)


def _user_journal_form(user, *args, **kwargs):
    form = JournalEntryForm(*args, **kwargs)
    form.fields['trade'].queryset = Trade.objects.filter(user=user)
    return form


@login_required(login_url='/login')
def collect_trades(request):
    if request.method == "POST":
        form = TradeForm(request.POST, request.FILES, user=request.user)

        if form.is_valid():
            tags = form.cleaned_data.get('tags', [])
            trades = []
            notes = form.cleaned_data.get('notes', '')

            if request.POST.get('mt5') == 'collected':
                trades = mt5_auto_collect()
                if not trades:
                    form.add_error(None, "No trades collected from MT5.")
                    return render(request, 'trading/add.html', {"form": form})
            else:
                html_file = form.cleaned_data['file']
                try:
                    trades = readfile(html_file.read())
                except Exception as e:
                    form.add_error('file', f"Error reading file: {e}")
                    return render(request, 'trading/add.html', {"form": form})

            has_unique_id = _trade_model_has_field("unique_id")

            for trade_data in trades:
                unique_id = trade_data.get("unique_id") or trade_data.get("ticket")

                if has_unique_id and unique_id and Trade.objects.filter(
                    unique_id=str(unique_id),
                    user=request.user,
                ).exists():
                    continue

                create_kwargs = {
                    "user": request.user,
                    "date": trade_data["open_time"],
                    "instrument": trade_data["symbol"],
                    "direction": trade_data["type"],
                    "entry_price": trade_data["entry_price"],
                    "exit_price": trade_data["exit_price"],
                    "lot_size": trade_data["lot_size"],
                    "notes": notes,
                    "profit_loss": trade_data.get("profit") or trade_data.get("profit_loss", 0.0),
                    "followed_strategy": form.cleaned_data.get("followed_strategy", False),
                    "strategy_outcome": form.cleaned_data.get("strategy_outcome") or None,
                }

                if has_unique_id and unique_id:
                    create_kwargs["unique_id"] = str(unique_id)

                trade = Trade.objects.create(**create_kwargs)
                trade.tags.set(tags)

            return redirect('dashboard')

        return render(request, 'trading/add.html', {"form": form})

    form = TradeForm(user=request.user)
    return render(request, 'trading/add.html', {"form": form})


@login_required(login_url='/login')
def dashboard(request):
    profile, created = UserProfile.objects.get_or_create(user=request.user)

    if request.method == "POST" and "balance_submit" in request.POST:
        balance_form = StartingBalanceForm(request.POST, instance=profile)
        if balance_form.is_valid():
            balance_form.save()
            return redirect('dashboard')
    else:
        balance_form = StartingBalanceForm(instance=profile)

    trades = Trade.objects.filter(user=request.user)
    tag_id = request.GET.get('tag')
    instrument = request.GET.get('instrument')
    direction = request.GET.get('direction')
    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')
    result = request.GET.get('result')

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
    if result == 'profit':
        trades = trades.filter(profit_loss__gt=0)
    elif result == 'loss':
        trades = trades.filter(profit_loss__lt=0)

    display_trades = trades.order_by('-date')
    equity_trades = trades.order_by('date')

    starting_balance = profile.starting_balance or 0
    running_total = starting_balance
    equity = []
    labels = []

    for trade in equity_trades:
        running_total += trade.profit_loss or 0
        equity.append(float(running_total))
        labels.append(trade.date.strftime('%Y-%m-%d'))

    total_pnl = trades.aggregate(Sum('profit_loss'))['profit_loss__sum'] or 0
    avg_pnl = trades.aggregate(Avg('profit_loss'))['profit_loss__avg'] or 0
    total_trades = trades.count()
    wins = trades.filter(profit_loss__gt=0).count()
    win_rate = round((wins / total_trades) * 100, 2) if total_trades else 0

    dates = [trade.date.strftime('%Y-%m-%d') for trade in equity_trades]
    profits = [float(trade.profit_loss or 0) for trade in equity_trades]

    followed_qs = trades.filter(
        followed_strategy=True,
        strategy_outcome__in=['W', 'L'],
    ).order_by('-date')[:10]
    followed_wins = sum(1 for trade in followed_qs if trade.strategy_outcome == 'W')
    followed_losses = sum(1 for trade in followed_qs if trade.strategy_outcome == 'L')
    strategy_total = followed_wins + followed_losses
    strategy_ratio = round((followed_wins / strategy_total) * 100, 2) if strategy_total else 0

    followed_count = trades.filter(followed_strategy=True).count()
    consistency_score = round((followed_count / total_trades) * 100, 2) if total_trades else 0
    remaining_ratio = 100 - strategy_ratio

    context = {
        'trades': display_trades,
        'equity': equity,
        'labels': labels,
        'dates_json': json.dumps(dates, cls=DjangoJSONEncoder),
        'profits_json': json.dumps(profits, cls=DjangoJSONEncoder),
        'avg_pnl': round(avg_pnl, 2),
        'total_pnl': round(total_pnl, 2),
        'win_rate': win_rate,
        'tags': Tag.objects.filter(user=request.user),
        'selected_tag': int(tag_id) if tag_id else None,
        'balance_form': balance_form,
        'strategy_ratio': strategy_ratio,
        'remaining_ratio': remaining_ratio,
        'consistency_score': consistency_score,
    }

    return render(request, 'trading/dashbaord.html', context)


@login_required(login_url='/login')
def journal(request):
    if request.method == 'POST':
        form = _user_journal_form(request.user, request.POST, request.FILES)
        if form.is_valid():
            entry = form.save(commit=False)
            entry.user = request.user
            entry.auto_feedback = generate_ai_feedback(
                entry.entry,
                entry.emotion,
                entry.session,
            )
            entry.save()
            messages.success(request, "Journal entry added successfully.")
            return redirect('journal')

        messages.error(request, "There was an error with your entry. Please check the form.")
    else:
        form = _user_journal_form(request.user)

    entries = JournalEntry.objects.filter(user=request.user).order_by('-date')
    return render(request, 'trading/journal.html', {
        'form': form,
        'entries': entries,
    })


@login_required(login_url='/login')
def strategy_performance(request):
    if request.method == "POST":
        strategy_name = request.POST.get('strategy_name')
        if strategy_name:
            Strategy.objects.create(user=request.user, name=strategy_name)
        return redirect('strategy')

    entries = JournalEntry.objects.filter(user=request.user, followed_strategy=True)
    strategies = Strategy.objects.filter(user=request.user).order_by('-total_trades')
    total_wins = sum((strategy.wins or 0) for strategy in strategies)
    total_losses = sum((strategy.losses or 0) for strategy in strategies)

    chart_data = {
        'labels': ['Wins', 'Losses'],
        'data': [total_wins, total_losses],
    }

    return render(request, 'trading/strategy_stats.html', {
        'strategies': strategies,
        'chart_data': json.dumps(chart_data),
        'entries': entries,
    })
