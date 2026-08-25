from decimal import Decimal
import re

from trading.models import ExecutionType, Trade, TradeExecution, TradeStatus


CLOSE_KEYWORDS = ("close", "closed", "exit", "exited", "tp", "sl", "partial_close", "final_close")
OPEN_KEYWORDS = ("open", "opened", "entry", "entered", "deal_opened", "order_send_open")
PARTIAL_KEYWORDS = ("partial", "partial_close", "partially_closed")
REVERSAL_KEYWORDS = ("reverse", "reversed", "deal_reversed", "inout")


def normalize_side(side):
    side = str(side or "").upper().strip()
    if side in ("BUY", "LONG", "0"):
        return "BUY"
    if side in ("SELL", "SHORT", "1"):
        return "SELL"
    return None


def opposite_side(side):
    if side == "BUY":
        return "SELL"
    if side == "SELL":
        return "BUY"
    return None


def normalize_event_type(event_name, profit=0, volume=0, remaining_volume=None):
    event_str = str(event_name or "").lower().strip()

    if any(k in event_str for k in REVERSAL_KEYWORDS):
        return ExecutionType.REVERSAL

    if any(k in event_str for k in PARTIAL_KEYWORDS):
        return ExecutionType.PARTIAL_CLOSE

    if "final" in event_str:
        return ExecutionType.FINAL_CLOSE

    if any(k in event_str for k in OPEN_KEYWORDS) or event_str in ("in", "buy", "sell"):
        if Decimal(str(profit or 0)) == 0 and not any(k in event_str for k in CLOSE_KEYWORDS):
            return ExecutionType.ENTRY

    if any(k in event_str for k in CLOSE_KEYWORDS) or event_str in ("out",) or Decimal(str(profit or 0)) != 0:
        if remaining_volume is not None and remaining_volume > 0:
            return ExecutionType.PARTIAL_CLOSE
        return ExecutionType.FINAL_CLOSE

    return ExecutionType.ENTRY


def event_role(event):
    values = [str(value or "").lower() for value in (getattr(event, "event", ""), getattr(event, "status", ""), getattr(event, "message", ""))]
    text = " ".join(values)
    tokens = set(re.split(r"[^a-z0-9]+", text))

    if any(keyword in text for keyword in CLOSE_KEYWORDS) or "out" in tokens:
        return "close"
    if any(keyword in text for keyword in OPEN_KEYWORDS) or "in" in tokens:
        return "open"
    if getattr(event, "profit", 0) and event.profit != 0:
        return "close"
    return None


def trade_unique_id(account_number, position_id):
    account_number = str(account_number or "DEFAULT").strip()
    return f"mt5:{account_number}:{position_id}"


def legacy_trade_unique_id(open_event, close_event):
    return f"events:{open_event.account_number}:{open_event.event_id}:{close_event.event_id}"


def trade_notes(open_event, close_event):
    parts = [
        f"Created from events {open_event.event_id} -> {close_event.event_id}.",
    ]
    messages = [message.strip() for message in (getattr(open_event, "message", ""), getattr(close_event, "message", "")) if message and message.strip()]
    if messages:
        parts.append(" ".join(messages))
    return " ".join(parts)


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


def min_decimal(first, second):
    first = Decimal(str(first or 0))
    second = Decimal(str(second or 0))
    if first and second:
        return min(first, second)
    return first or second


def build_trade_from_events(open_event, close_event):
    account = open_event.account
    unique_id = legacy_trade_unique_id(open_event, close_event)

    existing_trade = Trade.objects.filter(
        user=open_event.user,
        account=account,
        unique_id=unique_id,
    ).first()

    if existing_trade:
        return existing_trade

    direction = normalize_side(open_event.side)
    if direction not in ("BUY", "SELL"):
        direction = opposite_side(normalize_side(close_event.side)) or "BUY"

    trade = Trade.objects.create(
        unique_id=unique_id,
        position_id=open_event.position_id or close_event.position_id or None,
        user=open_event.user,
        account=account,
        date=open_event.event_time.date(),
        opened_at=open_event.event_time,
        closed_at=close_event.event_time,
        instrument=open_event.symbol,
        direction=direction,
        entry_price=open_event.price,
        exit_price=close_event.price,
        initial_volume=open_event.volume,
        closed_volume=close_event.volume,
        remaining_volume=max(Decimal("0.00"), open_event.volume - close_event.volume),
        lot_size=open_event.volume,
        profit_loss=close_event.profit,
        status=TradeStatus.CLOSED if open_event.volume <= close_event.volume else TradeStatus.PARTIALLY_CLOSED,
        notes=trade_notes(open_event, close_event),
    )

    open_deal_id = open_event.deal_id or f"open-{open_event.event_id}"
    close_deal_id = close_event.deal_id or f"close-{close_event.event_id}"

    TradeExecution.objects.get_or_create(
        trade=trade,
        deal_id=open_deal_id,
        defaults={
            "account": account,
            "order_id": open_event.order_id or None,
            "position_id": trade.position_id,
            "execution_type": ExecutionType.ENTRY,
            "side": direction,
            "volume": open_event.volume,
            "price": open_event.price,
            "pnl": Decimal("0.00"),
            "executed_at": open_event.event_time,
            "raw_event": open_event.raw_data,
        }
    )

    TradeExecution.objects.get_or_create(
        trade=trade,
        deal_id=close_deal_id,
        defaults={
            "account": account,
            "order_id": close_event.order_id or None,
            "position_id": trade.position_id,
            "execution_type": ExecutionType.FINAL_CLOSE if trade.status == TradeStatus.CLOSED else ExecutionType.PARTIAL_CLOSE,
            "side": opposite_side(direction) or direction,
            "volume": close_event.volume,
            "price": close_event.price,
            "pnl": close_event.profit,
            "executed_at": close_event.event_time,
            "raw_event": close_event.raw_data,
        }
    )

    trade.recalculate_from_executions()
    return trade

