from django.db import transaction

from trading.models import TradeEvent
from trading.services.trade_builder import build_trade_from_events, event_role, events_match


@transaction.atomic
def create_trades_from_events(user):
    events = list(
        TradeEvent.objects.select_for_update()
        .filter(user=user)
        .order_by("event_time", "id")
    )

    open_events = []
    created_trades = []

    for event in events:
        role = event_role(event)

        if role == "open" or role is None:
            open_events.append(event)
            continue

        if role != "close":
            continue

        open_event = first_matching_open_event(open_events, event)
        if not open_event:
            continue

        trade = build_trade_from_events(open_event, event)
        open_events.remove(open_event)

        if trade:
            created_trades.append(trade)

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
