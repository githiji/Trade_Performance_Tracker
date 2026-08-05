from decimal import Decimal
import re

from trading.models import Trade


CLOSE_KEYWORDS = ("close", "closed", "exit", "exited", "tp", "sl")
OPEN_KEYWORDS = ("open", "opened", "entry", "entered")


def build_trade_from_events(open_event, close_event):
    account = open_event.account
    unique_id = trade_unique_id(open_event, close_event)
    if Trade.objects.filter(
        user=open_event.user,
        account=account,
        unique_id=unique_id,
    ).exists():
        return None

    direction = normalize_side(open_event.side)
    if direction not in ("BUY", "SELL"):
        direction = opposite_side(normalize_side(close_event.side)) or "BUY"

    return Trade.objects.create(
        unique_id=unique_id,
        user=open_event.user,
        account=account,
        date=open_event.event_time.date(),
        instrument=open_event.symbol,
        direction=direction,
        entry_price=open_event.price,
        exit_price=close_event.price,
        lot_size=min_decimal(open_event.volume, close_event.volume),
        profit_loss=close_event.profit,
        notes=trade_notes(open_event, close_event),
    )


def trade_unique_id(open_event, close_event):
    return f"events:{open_event.account_number}:{open_event.event_id}:{close_event.event_id}"


def trade_notes(open_event, close_event):
    parts = [
        f"Created from events {open_event.event_id} -> {close_event.event_id}.",
    ]

    messages = [message.strip() for message in (open_event.message, close_event.message) if message.strip()]
    if messages:
        parts.append(" ".join(messages))

    return " ".join(parts)


def event_role(event):
    values = [str(value or "").lower() for value in (event.event, event.status, event.message)]
    text = " ".join(values)
    tokens = set(re.split(r"[^a-z0-9]+", text))

    if any(keyword in text for keyword in CLOSE_KEYWORDS) or "out" in tokens:
        return "close"
    if any(keyword in text for keyword in OPEN_KEYWORDS) or "in" in tokens:
        return "open"
    if event.profit and event.profit != 0:
        return "close"
    return None


def events_match(open_event, close_event):
    if open_event.user_id != close_event.user_id:
        return False
    if open_event.account != close_event.account:
        return False
    if open_event.symbol != close_event.symbol:
        return False
    if open_event.event_time > close_event.event_time:
        return False

    open_side = normalize_side(open_event.side)
    close_side = normalize_side(close_event.side)
    if open_side and close_side and close_side not in (open_side, opposite_side(open_side)):
        return False

    return True


def normalize_side(side):
    side = str(side or "").upper()
    if side in ("BUY", "LONG"):
        return "BUY"
    if side in ("SELL", "SHORT"):
        return "SELL"
    return None


def opposite_side(side):
    if side == "BUY":
        return "SELL"
    if side == "SELL":
        return "BUY"
    return None


def min_decimal(first, second):
    first = Decimal(first or 0)
    second = Decimal(second or 0)
    if first and second:
        return min(first, second)
    return first or second
