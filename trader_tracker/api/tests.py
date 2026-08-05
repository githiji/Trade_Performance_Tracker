from django.contrib.auth.models import User
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from trading.models import Trade


class UploadEventsTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="api-trader", password="testpass")
        self.token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")

    def test_upload_events_creates_trade_from_event_pair(self):
        response = self.client.post(
            "/api/events/batch/",
            [
                {
                    "id": "api-open-1",
                    "account_login": "123456",
                    "event_type": "OPEN",
                    "status": "FILLED",
                    "symbol": "EURUSD",
                    "side": "BUY",
                    "volume": "0.10",
                    "price": "1.10000",
                    "profit": "0.00",
                    "message": "",
                    "event_time": "2026-05-03T08:00:00Z",
                },
                {
                    "id": "api-close-1",
                    "account_login": "123456",
                    "event_type": "CLOSE",
                    "status": "FILLED",
                    "symbol": "EURUSD",
                    "side": "SELL",
                    "volume": "0.10",
                    "price": "1.10500",
                    "profit": "50.25",
                    "message": "",
                    "event_time": "2026-05-03T09:00:00Z",
                },
            ],
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["created"], 2)
        self.assertEqual(response.data["trades_created"], 1)
        self.assertTrue(
            Trade.objects.filter(
                user=self.user,
                unique_id="events:123456:api-open-1:api-close-1",
            ).exists()
        )
