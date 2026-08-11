from datetime import date
from decimal import Decimal

from django.contrib.auth.models import User
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from trading.models import Trade, TradingAccount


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


class TradingAccountApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="account-api-trader", password="testpass")
        self.token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")

    def test_create_and_filter_accounts(self):
        response = self.client.post(
            "/api/accounts/",
            {
                "nickname": "FTMO 100K",
                "account_number": "1514016661",
                "account_type": TradingAccount.AccountType.CHALLENGE,
                "broker": "FTMO",
                "currency": "usd",
                "leverage": "100",
                "initial_balance": "100000.00",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["nickname"], "FTMO 100K")
        self.assertEqual(response.data["currency"], "USD")
        self.assertEqual(response.data["status"], TradingAccount.AccountStatus.ACTIVE)
        self.assertTrue(response.data["is_active"])

        list_response = self.client.get("/api/accounts/", {"broker": "FTMO", "active": "true"})

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(len(list_response.data), 1)
        self.assertEqual(list_response.data[0]["account_number"], "1514016661")

    def test_lifecycle_endpoint_and_guarded_delete(self):
        account = TradingAccount.objects.create(user=self.user, account_number="LOCKED")
        Trade.objects.create(
            unique_id="api-locked-trade",
            user=self.user,
            account=account,
            date=date(2026, 5, 3),
            instrument="EURUSD",
            direction="BUY",
            entry_price=Decimal("1.10"),
            exit_price=Decimal("1.20"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("25.00"),
        )

        breached_response = self.client.post(f"/api/accounts/{account.id}/mark-breached/")
        self.assertEqual(breached_response.status_code, 200)
        self.assertEqual(breached_response.data["status"], TradingAccount.AccountStatus.BREACHED)
        self.assertFalse(breached_response.data["is_active"])

        delete_response = self.client.delete(f"/api/accounts/{account.id}/")
        self.assertEqual(delete_response.status_code, 400)
        self.assertTrue(TradingAccount.objects.filter(id=account.id).exists())
