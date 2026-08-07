from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from django.contrib.auth import authenticate
from .serializers import TradeEventSerializer, TradingAccountSerializer
from trading.models import TradeEvent, TradingAccount
from trading.services.account_service import TradingAccountService
from trading.services.event_processor import create_trades_from_events, process_event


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


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def list_accounts(request):
    accounts = TradingAccount.objects.filter(user=request.user).order_by("account_number")
    serializer = TradingAccountSerializer(accounts, many=True)
    return Response(serializer.data)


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
    trades_created = 0
    errors = []

    for event_data in request.data:

        event_id = str(event_data.get("id") or event_data.get("event_id") or "")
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

        mapped_data = {
            "event_id": event_id,
            "account": account.id if account else None,
            "event": event_data.get("event_type") or event_data.get("event", ""),
            "status": event_data.get("status", ""),
            "symbol": event_data.get("symbol", ""),
            "side": event_data.get("side", ""),
            "volume": event_data.get("volume", 0),
            "price": event_data.get("price", 0),
            "profit": event_data.get("profit") or 0,
            "message": event_data.get("message", ""),
            "event_time": event_data.get("event_time"),
        }

        if TradeEvent.objects.filter(
            user=request.user,
            account=account,
            event_id=event_id,
        ).exists():
            skipped += 1
            continue

        serializer = TradeEventSerializer(data=mapped_data)

        if serializer.is_valid():
            event_obj = serializer.save(user=request.user)
            created += 1
            processed_trade = process_event(event_obj)
            if processed_trade:
                trades_created += 1
        else:
            errors.append(serializer.errors)

    if created:
        additional_trades = create_trades_from_events(request.user)
        trades_created += len(additional_trades)

    return Response({
        "created": created,
        "skipped": skipped,
        "trades_created": trades_created,
        "errors": errors
    })

