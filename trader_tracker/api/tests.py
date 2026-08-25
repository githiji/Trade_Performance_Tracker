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

    def test_upload_events_with_mt5_position_and_partial_closes(self):
        # 1. Send open deal and partial close deal in one batch
        response = self.client.post(
            "/api/events/batch/",
            [
                {
                    "id": "mt5-open-1",
                    "account_login": "ACCT-99",
                    "position_ticket": "99901",
                    "deal_ticket": "deal-99901-1",
                    "event_type": "deal_opened",
                    "status": "history",
                    "symbol": "GBPUSD",
                    "side": "BUY",
                    "volume": "1.00",
                    "price": "1.27000",
                    "profit": "0.00",
                    "event_time": "2026-05-03T08:00:00Z",
                },
                {
                    "id": "mt5-part-1",
                    "account_login": "ACCT-99",
                    "position_ticket": "99901",
                    "deal_ticket": "deal-99901-2",
                    "event_type": "deal_closed",
                    "status": "history",
                    "symbol": "GBPUSD",
                    "side": "SELL",
                    "volume": "0.30",
                    "price": "1.27200",
                    "profit": "60.00",
                    "event_time": "2026-05-03T08:30:00Z",
                },
                # Duplicate partial event in same batch
                {
                    "id": "mt5-part-1",
                    "account_login": "ACCT-99",
                    "position_ticket": "99901",
                    "deal_ticket": "deal-99901-2",
                    "event_type": "deal_closed",
                    "status": "history",
                    "symbol": "GBPUSD",
                    "side": "SELL",
                    "volume": "0.30",
                    "price": "1.27200",
                    "profit": "60.00",
                    "event_time": "2026-05-03T08:30:00Z",
                },
            ],
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["created"], 2)
        self.assertEqual(response.data["skipped"], 1)

        trade = Trade.objects.get(user=self.user, position_id="99901")
        self.assertEqual(trade.status, "PARTIALLY_CLOSED")
        self.assertEqual(trade.initial_volume, Decimal("1.00"))
        self.assertEqual(trade.closed_volume, Decimal("0.30"))
        self.assertEqual(trade.remaining_volume, Decimal("0.70"))
        self.assertEqual(trade.profit_loss, Decimal("60.00"))
        self.assertEqual(trade.executions.count(), 2)

        # 2. Send final close in second batch
        response2 = self.client.post(
            "/api/events/batch/",
            [
                {
                    "id": "mt5-final-1",
                    "account_login": "ACCT-99",
                    "position_ticket": "99901",
                    "deal_ticket": "deal-99901-3",
                    "event_type": "deal_closed",
                    "status": "history",
                    "symbol": "GBPUSD",
                    "side": "SELL",
                    "volume": "0.70",
                    "price": "1.27500",
                    "profit": "350.00",
                    "event_time": "2026-05-03T09:00:00Z",
                }
            ],
            format="json",
        )

        self.assertEqual(response2.status_code, 200)
        trade.refresh_from_db()
        self.assertEqual(trade.status, "CLOSED")
        self.assertEqual(trade.closed_volume, Decimal("1.00"))
        self.assertEqual(trade.remaining_volume, Decimal("0.00"))
        self.assertEqual(trade.profit_loss, Decimal("410.00"))
        self.assertEqual(trade.executions.count(), 3)

    def test_api_reconcile_endpoint(self):
        account = TradingAccount.objects.create(user=self.user, account_number="REC-1")
        trade = Trade.objects.create(
            unique_id="rec-trade",
            position_id="rec-101",
            user=self.user,
            account=account,
            date=date(2026, 5, 3),
            instrument="EURUSD",
            direction="BUY",
            entry_price=Decimal("1.10"),
            exit_price=Decimal("1.10"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("0.00"),
        )
        from trading.models import TradeExecution, ExecutionType
        TradeExecution.objects.create(
            trade=trade,
            account=account,
            deal_id="d-rec-1",
            position_id="rec-101",
            execution_type=ExecutionType.ENTRY,
            side="BUY",
            volume=Decimal("1.00"),
            price=Decimal("1.10000"),
            pnl=Decimal("0.00"),
            executed_at="2026-05-03T08:00:00Z",
        )
        TradeExecution.objects.create(
            trade=trade,
            account=account,
            deal_id="d-rec-2",
            position_id="rec-101",
            execution_type=ExecutionType.FINAL_CLOSE,
            side="SELL",
            volume=Decimal("1.00"),
            price=Decimal("1.10500"),
            pnl=Decimal("500.00"),
            executed_at="2026-05-03T09:00:00Z",
        )

        # Before reconcile: trade profit_loss is 0
        self.assertEqual(trade.profit_loss, Decimal("0.00"))

        response = self.client.post("/api/reconcile/", {"account_number": "REC-1"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["reconciled_trades"], 1)

        trade.refresh_from_db()
        self.assertEqual(trade.profit_loss, Decimal("500.00"))
        self.assertEqual(trade.status, "CLOSED")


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
