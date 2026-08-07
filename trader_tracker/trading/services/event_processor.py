from django.db import transaction

from trading.models import Trade, TradeEvent
from trading.services.account_service import TradingAccountService
from trading.services.trade_builder import build_trade_from_events, event_role, events_match


@transaction.atomic
def process_event(event):
    """
    Receives a TradeEvent, looks up/creates TradingAccount,
    creates/updates Trade and preserves the account relationship.
    """
    if not event.account:
        account_number = str(getattr(event, "account_number", "") or "").strip()
        if not account_number:
            account_number = "DEFAULT"
        account, _ = TradingAccountService.get_or_create_for_user(
            user=event.user,
            account_number=account_number,
        )
        event.account = account
        event.save(update_fields=["account"])

    role = event_role(event)
    if role != "close":
        return None

    existing_trade_uids = Trade.objects.filter(
        user=event.user,
        account=event.account,
        unique_id__startswith="events:",
    ).values_list("unique_id", flat=True)

    used_open_event_ids = set()
    for uid in existing_trade_uids:
        parts = uid.split(":")
        if len(parts) >= 4:
            used_open_event_ids.add(parts[2])

    open_candidates = list(
        TradeEvent.objects.filter(
            user=event.user,
            account=event.account,
            symbol=event.symbol,
            event_time__lte=event.event_time,
        ).order_by("event_time", "id")
    )

    open_events = [
        e for e in open_candidates
        if event_role(e) in ("open", None)
        and e.id != event.id
        and str(e.event_id) not in used_open_event_ids
    ]
    open_event = first_matching_open_event(open_events, event)

    if not open_event:
        return None

    return build_trade_from_events(open_event, event)


@transaction.atomic
def create_trades_from_events(user):
    events = list(
        TradeEvent.objects.select_for_update()
        .filter(user=user)
        .select_related("account")
        .order_by("event_time", "id")
    )

    existing_trade_uids = Trade.objects.filter(
        user=user,
        unique_id__startswith="events:",
    ).values_list("unique_id", flat=True)

    used_open_event_ids = set()
    for uid in existing_trade_uids:
        parts = uid.split(":")
        if len(parts) >= 4:
            used_open_event_ids.add(parts[2])

    open_events = []
    created_trades = []

    for event in events:
        role = event_role(event)

        if role == "open" or role is None:
            if str(event.event_id) not in used_open_event_ids:
                open_events.append(event)
            continue

        if role != "close":
            continue

        open_event = first_matching_open_event(open_events, event)
        if not open_event:
            continue

        trade = build_trade_from_events(open_event, event)
        if open_event in open_events:
            open_events.remove(open_event)

        if trade:
            created_trades.append(trade)
            used_open_event_ids.add(str(open_event.event_id))

    return created_trades


def first_matching_open_event(open_events, close_event):
    return next(
        (
            open_event
            for open_event in open_events
            if events_match(open_event, close_event)
        ),
        None,
    )

