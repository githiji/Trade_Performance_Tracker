from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework import status as drf_status
from django.contrib.auth import authenticate
from django.core.exceptions import ValidationError
from django.db.models import Count
from django.shortcuts import get_object_or_404
from .serializers import TradeEventSerializer, TradingAccountSerializer
from trading.models import TradeEvent, TradingAccount
from trading.services.account_service import TradingAccountService
from trading.services.event_processor import create_trades_from_events, process_event
from trading.services.reconciliation_service import ReconciliationService


def _accounts_queryset(user):
    return TradingAccount.objects.filter(user=user).annotate(
        trade_count=Count("trades", distinct=True),
        event_count=Count("events", distinct=True),
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def login(request):

    username = request.data.get("username")
    password = request.data.get("password")

    user = authenticate(username=username, password=password)

    if user is None:
        return Response(
            {"error": "Invalid credentials"},
            status=400
        )

    token, created = Token.objects.get_or_create(user=user)

    return Response({
        "token": token.key,
        "username": user.username
    })


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def me(request):
    return Response({
        "username": request.user.username,
        "email": request.user.email,
    })


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def list_accounts(request):
    if request.method == "POST":
        serializer = TradingAccountSerializer(data=request.data, context={"request": request})
        if serializer.is_valid():
            account = serializer.save()
            return Response(
                TradingAccountSerializer(account, context={"request": request}).data,
                status=drf_status.HTTP_201_CREATED,
            )
        return Response(serializer.errors, status=drf_status.HTTP_400_BAD_REQUEST)

    accounts = _accounts_queryset(request.user)
    status_filter = request.query_params.get("status")
    account_type = request.query_params.get("account_type")
    broker = request.query_params.get("broker")
    active = request.query_params.get("active")

    if status_filter:
        accounts = accounts.filter(status=status_filter)
    if account_type:
        accounts = accounts.filter(account_type=account_type)
    if broker:
        accounts = accounts.filter(broker__icontains=broker)
    if active in ("true", "1"):
        accounts = accounts.filter(is_active=True)
    elif active in ("false", "0"):
        accounts = accounts.filter(is_active=False)

    serializer = TradingAccountSerializer(accounts.order_by("account_number"), many=True, context={"request": request})
    return Response(serializer.data)


@api_view(["GET", "PATCH", "PUT", "DELETE"])
@permission_classes([IsAuthenticated])
def account_detail(request, account_id):
    account = get_object_or_404(_accounts_queryset(request.user), id=account_id)

    if request.method == "GET":
        serializer = TradingAccountSerializer(account, context={"request": request})
        return Response(serializer.data)

    if request.method in ("PATCH", "PUT"):
        serializer = TradingAccountSerializer(
            account,
            data=request.data,
            partial=request.method == "PATCH",
            context={"request": request},
        )
        if serializer.is_valid():
            account = serializer.save()
            return Response(TradingAccountSerializer(account, context={"request": request}).data)
        return Response(serializer.errors, status=drf_status.HTTP_400_BAD_REQUEST)

    if not account.can_delete():
        return Response(
            {"detail": "Cannot delete an account with associated trades or trade events. Archive it instead."},
            status=drf_status.HTTP_400_BAD_REQUEST,
        )
    try:
        account.delete()
    except ValidationError as error:
        return Response({"detail": "; ".join(error.messages)}, status=drf_status.HTTP_400_BAD_REQUEST)
    return Response(status=drf_status.HTTP_204_NO_CONTENT)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def archive_account(request, account_id):
    account = get_object_or_404(TradingAccount, user=request.user, id=account_id)
    account.archive()
    return Response(TradingAccountSerializer(account, context={"request": request}).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def restore_account(request, account_id):
    account = get_object_or_404(TradingAccount, user=request.user, id=account_id)
    account.restore()
    return Response(TradingAccountSerializer(account, context={"request": request}).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def mark_account_breached(request, account_id):
    account = get_object_or_404(TradingAccount, user=request.user, id=account_id)
    account.mark_breached()
    return Response(TradingAccountSerializer(account, context={"request": request}).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def mark_account_passed(request, account_id):
    account = get_object_or_404(TradingAccount, user=request.user, id=account_id)
    account.mark_passed()
    return Response(TradingAccountSerializer(account, context={"request": request}).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def mark_account_funded(request, account_id):
    account = get_object_or_404(TradingAccount, user=request.user, id=account_id)
    account.mark_funded()
    return Response(TradingAccountSerializer(account, context={"request": request}).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def upload_events(request):
    if not isinstance(request.data, list):
        return Response(
            {"error": "Expected a list of events."},
            status=400
        )

    created = 0
    skipped = 0
    trades_created = set()
    errors = []

    for event_data in request.data:
        event_id = str(
            event_data.get("id")
            or event_data.get("event_id")
            or event_data.get("deal_id")
            or event_data.get("deal_ticket")
            or ""
        ).strip()

        account_number = str(
            event_data.get("account_login")
            or event_data.get("account_number")
            or event_data.get("account")
            or ""
        ).strip()

        if not account_number:
            account_number = "DEFAULT"

        account, _ = TradingAccountService.sync_event_account(
            user=request.user,
            account_number=account_number,
            payload=event_data,
        )

        position_id = str(
            event_data.get("position_ticket")
            or event_data.get("position_id")
            or event_data.get("broker_ticket")
            or ""
        ).strip() or None

        deal_id = str(
            event_data.get("deal_ticket")
            or event_data.get("deal_id")
            or event_data.get("source_ticket")
            or ""
        ).strip() or None

        order_id = str(
            event_data.get("order_ticket")
            or event_data.get("order_id")
            or ""
        ).strip() or None

        raw_data = event_data.get("raw_json") or event_data.get("raw") or event_data

        mapped_data = {
            "event_id": event_id or f"evt-{deal_id or position_id or 'unknown'}",
            "account": account.id if account else None,
            "position_id": position_id,
            "deal_id": deal_id,
            "order_id": order_id,
            "event": event_data.get("event_type") or event_data.get("event", ""),
            "status": event_data.get("status", ""),
            "symbol": event_data.get("symbol", ""),
            "side": event_data.get("side", ""),
            "volume": event_data.get("volume", 0),
            "price": event_data.get("price", 0),
            "profit": event_data.get("profit") if event_data.get("profit") is not None else (event_data.get("pnl") or 0),
            "message": event_data.get("message", ""),
            "event_time": event_data.get("event_time") or event_data.get("timestamp"),
            "raw_data": raw_data if isinstance(raw_data, (dict, list)) else None,
        }

        existing_event = None
        if event_id:
            existing_event = TradeEvent.objects.filter(
                user=request.user,
                account=account,
                event_id=event_id,
            ).first()

        if existing_event:
            skipped += 1
            processed_trade = process_event(existing_event)
            if processed_trade:
                trades_created.add(processed_trade.id)
            continue

        serializer = TradeEventSerializer(data=mapped_data)

        if serializer.is_valid():
            event_obj = serializer.save(user=request.user)
            created += 1
            processed_trade = process_event(event_obj)
            if processed_trade:
                trades_created.add(processed_trade.id)
        else:
            errors.append(serializer.errors)

    if created:
        additional_trades = create_trades_from_events(request.user)
        for t in additional_trades:
            trades_created.add(t.id)

    return Response({
        "created": created,
        "skipped": skipped,
        "trades_created": len(trades_created),
        "errors": errors
    })


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def reconcile_trades(request):
    account_id = request.data.get("account_id")
    account_number = request.data.get("account_number") or request.data.get("account_login")

    accounts = TradingAccount.objects.filter(user=request.user)
    if account_id:
        accounts = accounts.filter(id=account_id)
    elif account_number:
        accounts = accounts.filter(account_number=account_number)

    results = []
    for account in accounts:
        res = ReconciliationService.reconcile_account(request.user, account)
        results.extend(res)

    return Response({
        "reconciled_trades": len(results),
        "results": results
    })
