import logging
from decimal import Decimal
from django.db import transaction

from trading.models import (
    ExecutionType,
    Trade,
    TradeEvent,
    TradeExecution,
    TradeStatus,
)
from trading.services.account_service import TradingAccountService
from trading.services.trade_builder import (
    build_trade_from_events,
    event_role,
    events_match,
    normalize_event_type,
    normalize_side,
    opposite_side,
    trade_unique_id,
)

logger = logging.getLogger(__name__)


@transaction.atomic
def process_event(event):
    """
    Receives a TradeEvent, matches or creates TradingAccount,
    creates/updates the parent Trade and its individual TradeExecutions,
    and recalculates volume, pricing, P&L, and status idempotently.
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

    # -------------------------------------------------------------
    # Position-based event processing (MT5 position_id lifecycle)
    # -------------------------------------------------------------
    position_id = str(event.position_id or "").strip()
    if position_id:
        return _process_position_event(event, position_id)

    # -------------------------------------------------------------
    # Legacy fallback: Match open and close events without position_id
    # -------------------------------------------------------------
    return _process_legacy_event(event)


def _process_position_event(event, position_id):
    """
    Handles lifecycle events correlating to an MT5 position_id.
    One Position / Logical Trade <-> Multiple Executions (Entry, Partials, Final Close)
    """
    account = event.account
    user = event.user
    direction = normalize_side(event.side) or "BUY"
    role = event_role(event)

    # Find existing trade or create a new one using row locking
    trade = (
        Trade.objects.select_for_update()
        .filter(user=user, account=account, position_id=position_id)
        .first()
    )

    if not trade:
        # Check by unique_id as fallback
        uid = trade_unique_id(account.account_number if account else "DEFAULT", position_id)
        trade = (
            Trade.objects.select_for_update()
            .filter(user=user, account=account, unique_id=uid)
            .first()
        )

    if not trade:
        trade = Trade.objects.create(
            unique_id=trade_unique_id(account.account_number if account else "DEFAULT", position_id),
            position_id=position_id,
            user=user,
            account=account,
            instrument=event.symbol,
            direction=direction,
            date=event.event_time.date(),
            opened_at=event.event_time,
            entry_price=event.price,
            exit_price=event.price,
            initial_volume=event.volume if role == "open" else Decimal("0.00"),
            remaining_volume=event.volume if role == "open" else Decimal("0.00"),
            closed_volume=Decimal("0.00"),
            lot_size=event.volume,
            profit_loss=Decimal("0.00"),
            status=TradeStatus.OPEN,
            notes=f"MT5 Position #{position_id}",
        )

    # Idempotent execution check
    deal_id = str(event.deal_id or event.event_id or "").strip()
    if not deal_id:
        deal_id = f"evt-{event.id}"

    existing_exec = TradeExecution.objects.filter(trade=trade, deal_id=deal_id).first()
    if existing_exec:
        # Already processed this exact deal/execution -> idempotent no-op
        event.processed = True
        event.save(update_fields=["processed"])
        return trade

    # Determine execution type
    profit_val = Decimal(str(event.profit or 0))
    volume_val = Decimal(str(event.volume or 0))

    if role == "open" and profit_val == Decimal("0.00") and not any(k in (event.event or "").lower() for k in ["close", "exit"]):
        execution_type = ExecutionType.ENTRY
    elif any(k in (event.event or "").lower() for k in ["partial"]):
        execution_type = ExecutionType.PARTIAL_CLOSE
    elif "final" in (event.event or "").lower():
        execution_type = ExecutionType.FINAL_CLOSE
    elif role == "close" or profit_val != Decimal("0.00") or any(k in (event.event or "").lower() for k in ["close", "exit"]):
        if trade.remaining_volume > volume_val and trade.remaining_volume > Decimal("0.00"):
            execution_type = ExecutionType.PARTIAL_CLOSE
        else:
            execution_type = ExecutionType.FINAL_CLOSE
    elif "reverse" in (event.event or "").lower():
        execution_type = ExecutionType.REVERSAL
    else:
        execution_type = ExecutionType.ENTRY

    # Create individual execution record
    TradeExecution.objects.create(
        trade=trade,
        account=account,
        deal_id=deal_id,
        order_id=str(event.order_id) if event.order_id else None,
        position_id=position_id,
        execution_type=execution_type,
        side=direction if execution_type == ExecutionType.ENTRY else (opposite_side(trade.direction) or direction),
        volume=volume_val,
        price=event.price,
        pnl=profit_val,
        raw_event=event.raw_data,
        executed_at=event.event_time,
    )

    # Recalculate parent trade state across all executions
    trade.recalculate_from_executions()

    event.processed = True
    event.save(update_fields=["processed"])

    logger.info(
        f"[ACCOUNT {account.account_number if account else 'DEFAULT'}] "
        f"[POSITION {position_id}] [DEAL {deal_id}] [{execution_type}] "
        f"Volume={volume_val} Price={event.price} Profit={profit_val} -> Trade #{trade.id} Status={trade.status}"
    )

    return trade


def _process_legacy_event(event):
    """
    Fallback matching for legacy events without position_id.
    """
    role = event_role(event)
    if role != "close":
        event.processed = True
        event.save(update_fields=["processed"])
        return None

    existing_trade_uids = set(
        Trade.objects.filter(
            user=event.user,
            account=event.account,
            unique_id__startswith="events:",
        ).values_list("unique_id", flat=True)
    )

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
        e
        for e in open_candidates
        if event_role(e) in ("open", None)
        and e.id != event.id
        and str(e.event_id) not in used_open_event_ids
    ]
    open_event = first_matching_open_event(open_events, event)

    if not open_event:
        return None

    trade = build_trade_from_events(open_event, event)
    if trade:
        event.processed = True
        event.save(update_fields=["processed"])
        open_event.processed = True
        open_event.save(update_fields=["processed"])

    return trade


@transaction.atomic
def create_trades_from_events(user):
    """
    Processes all unprocessed events for a user, grouping by position_id
    and creating/updating Trades and TradeExecutions in correct sequence.
    """
    events = list(
        TradeEvent.objects.select_for_update()
        .filter(user=user)
        .select_related("account")
        .order_by("event_time", "id")
    )

    processed_trades = {}

    # 1. Process position-based events
    position_events = [e for e in events if e.position_id]
    for event in position_events:
        trade = process_event(event)
        if trade:
            processed_trades[trade.id] = trade

    # 2. Process legacy events without position_id
    legacy_events = [e for e in events if not e.position_id]
    open_events = []

    existing_trade_uids = set(
        Trade.objects.filter(
            user=user,
            unique_id__startswith="events:",
        ).values_list("unique_id", flat=True)
    )

    used_open_event_ids = set()
    for uid in existing_trade_uids:
        parts = uid.split(":")
        if len(parts) >= 4:
            used_open_event_ids.add(parts[2])

    for event in legacy_events:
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
            processed_trades[trade.id] = trade
            used_open_event_ids.add(str(open_event.event_id))
            event.processed = True
            event.save(update_fields=["processed"])
            open_event.processed = True
            open_event.save(update_fields=["processed"])

    return list(processed_trades.values())


def first_matching_open_event(open_events, close_event):
    return next(
        (
            open_event
            for open_event in open_events
            if events_match(open_event, close_event)
        ),
        None,
    )


