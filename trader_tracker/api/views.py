from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from django.contrib.auth import authenticate
from .serializers import TradeEventSerializer
from trading.models import TradeEvent
from trading.services.event_processor import create_trades_from_events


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

        mapped_data = {
            "event_id": str(event_data["id"]),
            "account": event_data["account_login"],
            "event": event_data["event_type"],
            "status": event_data["status"],
            "symbol": event_data["symbol"],
            "side": event_data["side"],
            "volume": event_data["volume"],
            "price": event_data.get("price"),
            "profit": event_data.get("profit") or 0,
            "message": event_data.get("message", ""),
            "event_time": event_data["event_time"],
        }

        event_id = str(event_data.get("id"))

        if TradeEvent.objects.filter(event_id=event_id).exists():
            skipped += 1
            continue

        serializer = TradeEventSerializer(data=mapped_data)

        if serializer.is_valid():
            serializer.save(user=request.user)
            created += 1
        else:
            errors.append(serializer.errors)

    if created:
        trades_created = len(create_trades_from_events(request.user))

    return Response({
        "created": created,
        "skipped": skipped,
        "trades_created": trades_created,
        "errors": errors
    })
