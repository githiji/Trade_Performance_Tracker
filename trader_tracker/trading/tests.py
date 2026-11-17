from datetime import date, datetime, timezone as dt_timezone
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from trading.forms import TradeForm
from trading.my_funcs import readfile
from trading.models import JournalEntry, Strategy, Trade, TradeEvent, TradingAccount
from trading.services.account_service import TradingAccountService
from trading.services.dashboard_service import DashboardService
from trading.services.event_processor import create_trades_from_events


class HtmlImportParserTests(TestCase):
    def test_reads_mt4_html_trade_rows(self):
        content = """
        <table>
            <tr>
                <th>Ticket</th><th>Open Time</th><th>Type</th><th>Size</th>
                <th>Item</th><th>Price</th><th>S / L</th><th>T / P</th>
                <th>Close Time</th><th>Price</th><th>Commission</th><th>Taxes</th>
                <th>Swap</th><th>Profit</th>
            </tr>
            <tr>
                <td>12345</td><td>2026.05.01 09:00:00</td><td>buy</td>
                <td>0.10</td><td>EURUSD</td><td>1.1000</td><td>0</td>
                <td>0</td><td>2026.05.01 10:00:00</td><td>1.1050</td>
                <td>0</td><td>0</td><td>0</td><td>50.25</td>
            </tr>
        </table>
        """

        trades = readfile(content)

        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]["unique_id"], "12345")
        self.assertEqual(trades[0]["type"], "BUY")
        self.assertEqual(trades[0]["symbol"], "EURUSD")
        self.assertEqual(trades[0]["profit"], 50.25)

    def test_readfile_returns_fresh_results_each_call(self):
        first_content = """
        <table><tr><th>Ticket</th><th>Open Time</th><th>Type</th><th>Size</th>
        <th>Item</th><th>Price</th><th>S / L</th><th>T / P</th><th>Close Time</th>
        <th>Price</th><th>Commission</th><th>Taxes</th><th>Swap</th><th>Profit</th></tr>
        <tr><td>first</td><td>2026.05.01 09:00:00</td><td>buy</td><td>0.10</td>
        <td>EURUSD</td><td>1.1000</td><td>0</td><td>0</td>
        <td>2026.05.01 10:00:00</td><td>1.1050</td><td>0</td><td>0</td><td>0</td><td>1</td></tr></table>
        """
        second_content = first_content.replace("first", "second")

        readfile(first_content)
        trades = readfile(second_content)

        self.assertEqual([trade["unique_id"] for trade in trades], ["second"])

    def test_reads_mt5_position_summary_rows(self):
        content = """
        <table>
            <tr>
                <th>Open Time</th><th>Position</th><th>Symbol</th><th>Type</th>
                <th>Volume</th><th>Price</th><th>S / L</th><th>T / P</th>
                <th>Close Time</th><th>Price</th><th>Commission</th><th>Swap</th><th>Profit</th>
            </tr>
            <tr>
                <td>2026.05.02 11:00:00</td><td>7001</td><td>GBPUSD</td>
                <td>sell</td><td>0.20</td><td>1.3000</td><td>0</td><td>0</td>
                <td>2026.05.02 12:15:00</td><td>1.2900</td><td>0</td>
                <td>0</td><td>200.00</td>
            </tr>
        </table>
        """

        trades = readfile(content)

        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]["unique_id"], "7001")
        self.assertEqual(trades[0]["type"], "SELL")
        self.assertEqual(trades[0]["lot_size"], 0.20)
        self.assertEqual(trades[0]["exit_price"], 1.2900)

    def test_reads_utf16_encoded_mt5_html_bytes(self):
        content = """
        <table>
            <tr>
                <th>Open Time</th><th>Position</th><th>Symbol</th><th>Type</th>
                <th>Volume</th><th>Price</th><th>S / L</th><th>T / P</th>
                <th>Close Time</th><th>Price</th><th>Commission</th><th>Swap</th><th>Profit</th>
            </tr>
            <tr>
                <td>2026.05.02 11:00:00</td><td>7002</td><td>GBPUSD</td>
                <td>sell</td><td>0.20</td><td>1.3000</td><td>0</td><td>0</td>
                <td>2026.05.02 12:15:00</td><td>1.2900</td><td>0</td>
                <td>0</td><td>200.00</td>
            </tr>
        </table>
        """.encode("utf-16")

        trades = readfile(content)

        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]["unique_id"], "7002")
        self.assertEqual(trades[0]["type"], "SELL")

    def test_reads_mt5_deal_rows_by_pairing_entry_and_exit(self):
        content = """
        <table>
            <tr>
                <th>Time</th><th>Deal</th><th>Symbol</th><th>Type</th>
                <th>Direction</th><th>Volume</th><th>Price</th><th>Order</th>
                <th>Commission</th><th>Swap</th><th>Profit</th><th>Balance</th><th>Comment</th>
            </tr>
            <tr>
                <td>2026.05.03 08:00:00</td><td>8001</td><td>USDJPY</td>
                <td>buy</td><td>in</td><td>0.30</td><td>155.100</td>
                <td>9001</td><td>0</td><td>0</td><td>0</td><td>1000</td><td></td>
            </tr>
            <tr>
                <td>2026.05.03 09:30:00</td><td>8002</td><td>USDJPY</td>
                <td>sell</td><td>out</td><td>0.30</td><td>155.600</td>
                <td>9002</td><td>0</td><td>0</td><td>150.75</td><td>1150.75</td><td></td>
            </tr>
        </table>
        """

        trades = readfile(content)

        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]["unique_id"], "8001-8002")
        self.assertEqual(trades[0]["type"], "BUY")
        self.assertEqual(trades[0]["entry_price"], 155.100)
        self.assertEqual(trades[0]["exit_price"], 155.600)
        self.assertEqual(trades[0]["profit"], 150.75)


class JournalStrategyStatsSignalTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="trader", password="testpass")
        self.strategy = Strategy.objects.create(user=self.user, name="NY PO3")
        self.trade = Trade.objects.create(
            unique_id="trade-1",
            user=self.user,
            strategy=self.strategy,
            date=date(2026, 5, 3),
            instrument="EURUSD",
            direction="BUY",
            entry_price=Decimal("1.10"),
            exit_price=Decimal("1.20"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("25.50"),
        )

    def test_followed_journal_entry_updates_strategy_stats(self):
        entry = JournalEntry.objects.create(
            user=self.user,
            trade=self.trade,
            entry="Followed the plan.",
            followed_strategy=True,
            strategy_outcome="win",
        )

        self.strategy.refresh_from_db()
        self.trade.refresh_from_db()
        entry.refresh_from_db()

        self.assertEqual(self.strategy.wins, 1)
        self.assertEqual(self.strategy.losses, 0)
        self.assertEqual(self.strategy.total_trades, 1)
        self.assertEqual(self.strategy.total_pnl, Decimal("25.50"))
        self.assertTrue(self.trade.followed_strategy)
        self.assertEqual(self.trade.strategy_outcome, "W")
        self.assertTrue(entry.counted)

    def test_existing_journal_entry_save_does_not_double_count(self):
        entry = JournalEntry.objects.create(
            user=self.user,
            trade=self.trade,
            entry="Followed the plan.",
            followed_strategy=True,
            strategy_outcome="win",
        )

        entry.entry = "Added more notes."
        entry.save()

        self.strategy.refresh_from_db()

        self.assertEqual(self.strategy.wins, 1)
        self.assertEqual(self.strategy.total_trades, 1)
        self.assertEqual(self.strategy.total_pnl, Decimal("25.50"))

    def test_deleted_counted_journal_entry_reverses_strategy_stats(self):
        entry = JournalEntry.objects.create(
            user=self.user,
            trade=self.trade,
            entry="Followed the plan.",
            followed_strategy=True,
            strategy_outcome="win",
        )

        entry.delete()

        self.strategy.refresh_from_db()
        self.trade.refresh_from_db()

        self.assertEqual(self.strategy.wins, 0)
        self.assertEqual(self.strategy.total_trades, 0)
        self.assertEqual(self.strategy.total_pnl, Decimal("0.00"))
        self.assertFalse(self.trade.followed_strategy)
        self.assertIsNone(self.trade.strategy_outcome)

    def test_editing_counted_journal_entry_updates_strategy_stats(self):
        entry = JournalEntry.objects.create(
            user=self.user,
            trade=self.trade,
            entry="Followed the plan.",
            followed_strategy=True,
            strategy_outcome="win",
        )

        entry.strategy_outcome = "loss"
        entry.save()

        self.strategy.refresh_from_db()
        self.trade.refresh_from_db()
        entry.refresh_from_db()

        self.assertEqual(self.strategy.wins, 0)
        self.assertEqual(self.strategy.losses, 1)
        self.assertEqual(self.strategy.total_trades, 1)
        self.assertEqual(self.strategy.total_pnl, Decimal("25.50"))
        self.assertEqual(self.trade.strategy_outcome, "L")
        self.assertTrue(entry.counted)


class TradeDefaultStrategyTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="trader", password="testpass")
        self.first_strategy = Strategy.objects.create(user=self.user, name="First")
        self.second_strategy = Strategy.objects.create(user=self.user, name="Second")

    def test_trade_without_strategy_uses_users_first_strategy(self):
        trade = Trade.objects.create(
            unique_id="default-strategy-trade",
            user=self.user,
            date=date(2026, 5, 3),
            instrument="GBPUSD",
            direction="SELL",
            entry_price=Decimal("1.30"),
            exit_price=Decimal("1.20"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("10.00"),
        )

        self.assertEqual(trade.strategy, self.first_strategy)

    def test_trade_with_strategy_keeps_selected_strategy(self):
        trade = Trade.objects.create(
            unique_id="selected-strategy-trade",
            user=self.user,
            strategy=self.second_strategy,
            date=date(2026, 5, 4),
            instrument="EURUSD",
            direction="BUY",
            entry_price=Decimal("1.10"),
            exit_price=Decimal("1.15"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("15.00"),
        )

        self.assertEqual(trade.strategy, self.second_strategy)


class TradeEventProcessorTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="event-trader", password="testpass")

    def test_sync_service_auto_creates_missing_trading_account(self):
        account, created = TradingAccountService.get_or_create_for_user(
            self.user,
            "1514016661",
            defaults={"nickname": "Account 1514016661"},
        )

        self.assertTrue(created)
        self.assertEqual(account.user, self.user)
        self.assertEqual(account.account_number, "1514016661")
        self.assertEqual(account.nickname, "Account 1514016661")

    def test_create_trade_from_open_and_close_events(self):
        account, _ = TradingAccountService.get_or_create_for_user(self.user, "123456")
        open_event = TradeEvent.objects.create(
            user=self.user,
            event_id="open-1",
            account=account,
            event="OPEN",
            status="FILLED",
            symbol="EURUSD",
            side="BUY",
            volume=Decimal("0.10"),
            price=Decimal("1.10000"),
            profit=Decimal("0.00"),
            event_time=datetime(2026, 5, 3, 8, 0, tzinfo=dt_timezone.utc),
        )
        close_event = TradeEvent.objects.create(
            user=self.user,
            event_id="close-1",
            account=account,
            event="CLOSE",
            status="FILLED",
            symbol="EURUSD",
            side="SELL",
            volume=Decimal("0.10"),
            price=Decimal("1.10500"),
            profit=Decimal("50.25"),
            event_time=datetime(2026, 5, 3, 9, 0, tzinfo=dt_timezone.utc),
        )

        created_trades = create_trades_from_events(self.user)

        self.assertEqual(len(created_trades), 1)
        trade = created_trades[0]
        self.assertEqual(trade.unique_id, f"events:{open_event.account_number}:{open_event.event_id}:{close_event.event_id}")
        self.assertEqual(trade.account, open_event.account)
        self.assertEqual(trade.instrument, "EURUSD")
        self.assertEqual(trade.direction, "BUY")
        self.assertEqual(trade.entry_price, Decimal("1.10000"))
        self.assertEqual(trade.exit_price, Decimal("1.10500"))
        self.assertEqual(trade.lot_size, Decimal("0.10"))
        self.assertEqual(trade.profit_loss, Decimal("50.25"))

    def test_create_trades_from_events_is_idempotent(self):
        account, _ = TradingAccountService.get_or_create_for_user(self.user, "123456")
        TradeEvent.objects.create(
            user=self.user,
            event_id="open-2",
            account=account,
            event="OPEN",
            status="FILLED",
            symbol="GBPUSD",
            side="SELL",
            volume=Decimal("0.20"),
            price=Decimal("1.30000"),
            profit=Decimal("0.00"),
            event_time=datetime(2026, 5, 3, 8, 0, tzinfo=dt_timezone.utc),
        )
        TradeEvent.objects.create(
            user=self.user,
            event_id="close-2",
            account=account,
            event="CLOSE",
            status="FILLED",
            symbol="GBPUSD",
            side="BUY",
            volume=Decimal("0.20"),
            price=Decimal("1.29000"),
            profit=Decimal("200.00"),
            event_time=datetime(2026, 5, 3, 9, 0, tzinfo=dt_timezone.utc),
        )

        first_run = create_trades_from_events(self.user)
        second_run = create_trades_from_events(self.user)

        self.assertEqual(len(first_run), 1)
        self.assertEqual(second_run, [])
        self.assertEqual(Trade.objects.filter(user=self.user, instrument="GBPUSD").count(), 1)


class DeleteViewsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="trader", password="testpass")
        self.strategy = Strategy.objects.create(user=self.user, name="First")
        self.trade = Trade.objects.create(
            unique_id="delete-view-trade",
            user=self.user,
            strategy=self.strategy,
            date=date(2026, 5, 3),
            instrument="GBPUSD",
            direction="SELL",
            entry_price=Decimal("1.30"),
            exit_price=Decimal("1.20"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("10.00"),
        )
        self.client.force_login(self.user)

    def test_delete_journal_entry_view_deletes_entry(self):
        entry = JournalEntry.objects.create(
            user=self.user,
            trade=self.trade,
            entry="Remove this.",
            followed_strategy=True,
            strategy_outcome="loss",
        )

        response = self.client.post(
            reverse("delete_journal_entry", args=[entry.id])
        )

        self.assertRedirects(response, reverse("journal"))
        self.assertFalse(JournalEntry.objects.filter(id=entry.id).exists())

        self.strategy.refresh_from_db()
        self.assertEqual(self.strategy.losses, 0)
        self.assertEqual(self.strategy.total_trades, 0)

    def test_delete_trade_view_deletes_trade_and_cascaded_journal_stats(self):
        JournalEntry.objects.create(
            user=self.user,
            trade=self.trade,
            entry="Trade should go too.",
            followed_strategy=True,
            strategy_outcome="win",
        )

        response = self.client.post(
            reverse("delete_trade", args=[self.trade.id])
        )

        self.assertRedirects(response, reverse("dashboard"))
        self.assertFalse(Trade.objects.filter(id=self.trade.id).exists())
        self.assertFalse(JournalEntry.objects.filter(trade_id=self.trade.id).exists())

        self.strategy.refresh_from_db()
        self.assertEqual(self.strategy.wins, 0)
        self.assertEqual(self.strategy.total_trades, 0)


class EditJournalEntryViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="trader", password="testpass")
        self.strategy = Strategy.objects.create(user=self.user, name="First")
        self.trade = Trade.objects.create(
            unique_id="edit-view-trade",
            user=self.user,
            strategy=self.strategy,
            date=date(2026, 5, 3),
            instrument="GBPUSD",
            direction="SELL",
            entry_price=Decimal("1.30"),
            exit_price=Decimal("1.20"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("10.00"),
        )
        self.entry = JournalEntry.objects.create(
            user=self.user,
            trade=self.trade,
            entry="Original notes.",
            emotion="calm",
            session="London",
            followed_strategy=True,
            strategy_outcome="win",
        )
        self.client.force_login(self.user)

    def test_edit_journal_entry_view_updates_entry(self):
        with patch("trading.views.generate_ai_feedback", return_value="Updated feedback"):
            response = self.client.post(
                reverse("edit_journal_entry", args=[self.entry.id]),
                {
                    "trade": self.trade.id,
                    "entry": "Updated notes.",
                    "emotion": "focused",
                    "session": "NY",
                    "followed_strategy": "on",
                    "strategy_outcome": "loss",
                },
            )

        self.assertRedirects(response, reverse("journal"))

        self.entry.refresh_from_db()
        self.strategy.refresh_from_db()

        self.assertEqual(self.entry.entry, "Updated notes.")
        self.assertEqual(self.entry.emotion, "focused")
        self.assertEqual(self.entry.session, "NY")
        self.assertEqual(self.entry.strategy_outcome, "loss")
        self.assertEqual(self.entry.auto_feedback, "Updated feedback")
        self.assertEqual(self.strategy.wins, 0)
        self.assertEqual(self.strategy.losses, 1)


class SameSessionTradeTrackingTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="session-trader", password="testpass")
        self.account = TradingAccount.objects.create(user=self.user, account_number="ACCT123")

    def test_multiple_trades_in_same_session_event_processor(self):
        # Trade 1 Open & Close
        open1 = TradeEvent.objects.create(
            user=self.user,
            account=self.account,
            event_id="op-1",
            event="OPEN",
            status="FILLED",
            symbol="EURUSD",
            side="BUY",
            volume=Decimal("0.10"),
            price=Decimal("1.1000"),
            event_time=datetime(2026, 5, 3, 10, 0, tzinfo=dt_timezone.utc),
        )
        open2 = TradeEvent.objects.create(
            user=self.user,
            account=self.account,
            event_id="op-2",
            event="OPEN",
            status="FILLED",
            symbol="EURUSD",
            side="BUY",
            volume=Decimal("0.10"),
            price=Decimal("1.1010"),
            event_time=datetime(2026, 5, 3, 10, 5, tzinfo=dt_timezone.utc),
        )
        close1 = TradeEvent.objects.create(
            user=self.user,
            account=self.account,
            event_id="cl-1",
            event="CLOSE",
            status="FILLED",
            symbol="EURUSD",
            side="SELL",
            volume=Decimal("0.10"),
            price=Decimal("1.1050"),
            profit=Decimal("50.00"),
            event_time=datetime(2026, 5, 3, 10, 10, tzinfo=dt_timezone.utc),
        )
        close2 = TradeEvent.objects.create(
            user=self.user,
            account=self.account,
            event_id="cl-2",
            event="CLOSE",
            status="FILLED",
            symbol="EURUSD",
            side="SELL",
            volume=Decimal("0.10"),
            price=Decimal("1.1060"),
            profit=Decimal("60.00"),
            event_time=datetime(2026, 5, 3, 10, 15, tzinfo=dt_timezone.utc),
        )

        from trading.services.event_processor import process_event
        trade1 = process_event(close1)
        trade2 = process_event(close2)

        self.assertIsNotNone(trade1)
        self.assertIsNotNone(trade2)

        trades = list(Trade.objects.filter(user=self.user, account=self.account).order_by("id"))
        self.assertEqual(len(trades), 2)
        self.assertEqual(trades[0].entry_price, Decimal("1.10000"))
        self.assertEqual(trades[0].exit_price, Decimal("1.10500"))
        self.assertEqual(trades[1].entry_price, Decimal("1.10100"))
        self.assertEqual(trades[1].exit_price, Decimal("1.10600"))

    def test_collect_trades_imports_account_and_same_session_trades(self):
        self.client.force_login(self.user)
        html_content = """
        <table>
            <tr>
                <th>Ticket</th><th>Open Time</th><th>Type</th><th>Size</th>
                <th>Item</th><th>Price</th><th>S / L</th><th>T / P</th>
                <th>Close Time</th><th>Price</th><th>Commission</th><th>Taxes</th>
                <th>Swap</th><th>Profit</th>
            </tr>
            <tr>
                <td>1001</td><td>2026.05.01 09:00:00</td><td>buy</td>
                <td>0.10</td><td>EURUSD</td><td>1.1000</td><td>0</td>
                <td>0</td><td>2026.05.01 09:30:00</td><td>1.1050</td>
                <td>0</td><td>0</td><td>0</td><td>50.00</td>
            </tr>
            <tr>
                <td>1001</td><td>2026.05.01 09:00:00</td><td>buy</td>
                <td>0.10</td><td>EURUSD</td><td>1.1000</td><td>0</td>
                <td>0</td><td>2026.05.01 10:00:00</td><td>1.1080</td>
                <td>0</td><td>0</td><td>0</td><td>80.00</td>
            </tr>
        </table>
        """
        from io import BytesIO
        file_data = BytesIO(html_content.encode("utf-8"))
        file_data.name = "report.html"

        response = self.client.post(
            reverse("add"),
            {
                "account": self.account.id,
                "file": file_data,
            },
        )
        self.assertRedirects(response, reverse("dashboard"))

        imported_trades = list(Trade.objects.filter(user=self.user))
        self.assertEqual(len(imported_trades), 2)
        self.assertEqual(imported_trades[0].account, self.account)
        self.assertEqual(imported_trades[1].account, self.account)


class TradingAccountLifecycleTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="account-trader", password="testpass")

    def test_account_defaults_and_normalization_preserve_compatibility(self):
        account = TradingAccount.objects.create(
            user=self.user,
            nickname="  FTMO 100K  ",
            account_number="  1514016661  ",
            currency="usd",
        )

        self.assertEqual(account.nickname, "FTMO 100K")
        self.assertEqual(account.account_number, "1514016661")
        self.assertEqual(account.currency, "USD")
        self.assertEqual(account.account_type, TradingAccount.AccountType.PERSONAL)
        self.assertEqual(account.status, TradingAccount.AccountStatus.ACTIVE)
        self.assertTrue(account.is_active)
        self.assertEqual(account.display_name(), "FTMO 100K")

    def test_account_number_is_unique_per_user(self):
        TradingAccount.objects.create(user=self.user, account_number="ACCT-1")

        with self.assertRaises(ValidationError):
            TradingAccount.objects.create(user=self.user, account_number="ACCT-1")

    def test_archive_restore_breach_and_funding_lifecycle_methods(self):
        account = TradingAccount.objects.create(user=self.user, account_number="ACCT-2")

        account.mark_funded()
        account.refresh_from_db()
        self.assertEqual(account.status, TradingAccount.AccountStatus.FUNDED)
        self.assertEqual(account.account_type, TradingAccount.AccountType.FUNDED)
        self.assertTrue(account.is_active)
        self.assertIsNotNone(account.passed_at)

        account.archive()
        account.refresh_from_db()
        self.assertEqual(account.status, TradingAccount.AccountStatus.ARCHIVED)
        self.assertFalse(account.is_active)
        self.assertIsNotNone(account.closed_at)

        account.restore()
        account.refresh_from_db()
        self.assertEqual(account.status, TradingAccount.AccountStatus.ACTIVE)
        self.assertTrue(account.is_active)
        self.assertIsNone(account.closed_at)

        account.mark_breached()
        account.refresh_from_db()
        self.assertEqual(account.status, TradingAccount.AccountStatus.BREACHED)
        self.assertFalse(account.is_active)

    def test_trade_form_only_lists_active_status_accounts(self):
        active = TradingAccount.objects.create(user=self.user, account_number="ACTIVE")
        breached = TradingAccount.objects.create(user=self.user, account_number="BREACHED")
        funded = TradingAccount.objects.create(user=self.user, account_number="FUNDED")
        breached.mark_breached()
        funded.mark_funded()

        form = TradeForm(user=self.user)

        self.assertIn(active, form.fields["account"].queryset)
        self.assertNotIn(breached, form.fields["account"].queryset)
        self.assertNotIn(funded, form.fields["account"].queryset)

    def test_delete_is_blocked_when_account_has_trade_or_event_history(self):
        account = TradingAccount.objects.create(user=self.user, account_number="LOCKED")
        Trade.objects.create(
            unique_id="locked-trade",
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

        self.assertFalse(account.can_delete())
        with self.assertRaises(ValidationError):
            account.delete()

        account.archive()
        account.refresh_from_db()
        self.assertEqual(account.status, TradingAccount.AccountStatus.ARCHIVED)

    def test_delete_is_allowed_without_trade_or_event_history(self):
        account = TradingAccount.objects.create(user=self.user, account_number="EMPTY")
        account_id = account.id

        account.delete()

        self.assertFalse(TradingAccount.objects.filter(id=account_id).exists())


class TradingAccountViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="account-view-trader", password="testpass")
        self.client.force_login(self.user)

    def test_accounts_list_filters_by_broker_and_active_state(self):
        active = TradingAccount.objects.create(
            user=self.user,
            account_number="FTMO-1",
            broker="FTMO",
        )
        archived = TradingAccount.objects.create(
            user=self.user,
            account_number="E8-1",
            broker="E8",
        )
        archived.archive()

        broker_response = self.client.get(reverse("accounts_list"), {"broker": "FTMO"})
        self.assertContains(broker_response, active.account_number)
        self.assertNotContains(broker_response, archived.account_number)

        inactive_response = self.client.get(
            reverse("accounts_list"),
            {"active": "inactive", "show_archived": "1"},
        )
        self.assertContains(inactive_response, archived.account_number)
        self.assertNotContains(inactive_response, active.account_number)


class DashboardAccountFilterBalanceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="filter-trader", password="testpass")
        self.client.force_login(self.user)

        self.account_a = TradingAccount.objects.create(
            user=self.user,
            account_number="ACCT-A",
            nickname="Account A",
            initial_balance=Decimal("10000.00"),
        )
        self.account_b = TradingAccount.objects.create(
            user=self.user,
            account_number="ACCT-B",
            nickname="Account B",
            initial_balance=Decimal("5000.00"),
        )
        self.account_c = TradingAccount.objects.create(
            user=self.user,
            account_number="ACCT-C",
            nickname="Account C",
            initial_balance=Decimal("20000.00"),
        )

        Trade.objects.create(
            unique_id="trade-a1",
            user=self.user,
            account=self.account_a,
            date=date(2026, 5, 1),
            instrument="EURUSD",
            direction="BUY",
            entry_price=Decimal("1.1000"),
            exit_price=Decimal("1.1050"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("500.00"),
        )
        Trade.objects.create(
            unique_id="trade-b1",
            user=self.user,
            account=self.account_b,
            date=date(2026, 5, 2),
            instrument="GBPUSD",
            direction="SELL",
            entry_price=Decimal("1.3000"),
            exit_price=Decimal("1.3020"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("-200.00"),
        )

    def test_all_accounts_dashboard_displays_combined_balance(self):
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)

        # Total combined balance = 10000 + 500 + 5000 - 200 + 20000 = 35300
        self.assertEqual(response.context["current_balance"], Decimal("35300.00"))
        self.assertEqual(response.context["balance_label"], "Total Balance")
        self.assertEqual(response.context["account_context_name"], "All Accounts")
        self.assertContains(response, "$35300.00")

    def test_single_account_filter_displays_only_selected_account_balance(self):
        response_b = self.client.get(reverse("dashboard"), {"account": self.account_b.id})
        self.assertEqual(response_b.status_code, 200)

        # Account B balance = 5000 - 200 = 4800
        self.assertEqual(response_b.context["current_balance"], Decimal("4800.00"))
        self.assertEqual(response_b.context["balance_label"], "Balance")
        self.assertEqual(response_b.context["selected_account"], self.account_b)
        self.assertEqual(response_b.context["account_context_name"], "Account B")
        self.assertContains(response_b, "$4800.00")

        response_a = self.client.get(reverse("dashboard"), {"account": self.account_a.id})
        self.assertEqual(response_a.status_code, 200)

        # Account A balance = 10000 + 500 = 10500
        self.assertEqual(response_a.context["current_balance"], Decimal("10500.00"))
        self.assertEqual(response_a.context["selected_account"], self.account_a)
        self.assertContains(response_a, "$10500.00")

        response_c = self.client.get(reverse("dashboard"), {"account": self.account_c.id})
        self.assertEqual(response_c.status_code, 200)

        # Account C balance = 20000 + 0 = 20000
        self.assertEqual(response_c.context["current_balance"], Decimal("20000.00"))
        self.assertEqual(response_c.context["selected_account"], self.account_c)
        self.assertContains(response_c, "$20000.00")

    def test_equity_curve_starting_balance_adapts_to_account_filter(self):
        # All accounts equity points: initial 35000 -> +500 = 35500 -> -200 = 35300
        response_all = self.client.get(reverse("dashboard"))
        self.assertEqual(response_all.context["equity"], [35500.0, 35300.0])

        # Account A equity points: initial 10000 -> +500 = 10500
        response_a = self.client.get(reverse("dashboard"), {"account": self.account_a.id})
        self.assertEqual(response_a.context["equity"], [10500.0])

        # Account B equity points: initial 5000 -> -200 = 4800
        response_b = self.client.get(reverse("dashboard"), {"account": self.account_b.id})
        self.assertEqual(response_b.context["equity"], [4800.0])

    def test_dashboard_service_account_statistics_calculates_individual_account_balances(self):
        stats = DashboardService.get_account_statistics(self.user)
        stats_map = {item["account"].account_number: item for item in stats}

        self.assertEqual(stats_map["ACCT-A"]["balance"], Decimal("10500.00"))
        self.assertEqual(stats_map["ACCT-A"]["pnl"], Decimal("500.00"))
        self.assertEqual(stats_map["ACCT-B"]["balance"], Decimal("4800.00"))
        self.assertEqual(stats_map["ACCT-B"]["pnl"], Decimal("-200.00"))
        self.assertEqual(stats_map["ACCT-C"]["balance"], Decimal("20000.00"))
        self.assertEqual(stats_map["ACCT-C"]["pnl"], Decimal("0"))


class DashboardAnalyticsAdvancedTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="analytics-trader", password="testpass")
        self.client.force_login(self.user)

        self.strategy_a = Strategy.objects.create(user=self.user, name="Breakout")
        self.strategy_b = Strategy.objects.create(user=self.user, name="Mean Reversion")

        self.account_main = TradingAccount.objects.create(
            user=self.user,
            account_number="MAIN-100",
            nickname="Main FTMO",
            initial_balance=Decimal("10000.00"),
        )
        self.account_sec = TradingAccount.objects.create(
            user=self.user,
            account_number="SEC-200",
            nickname="Secondary IC",
            initial_balance=Decimal("5000.00"),
        )

    def test_dashboard_empty_state_no_trades(self):
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)

        perf = response.context["performance_summary"]
        daily = response.context["daily_performance"]
        dd = response.context["drawdown_metrics"]

        self.assertEqual(perf["total_trades"], 0)
        self.assertEqual(perf["win_rate"], 0.0)
        self.assertEqual(perf["profit_factor"], 0.0)
        self.assertEqual(perf["total_pnl"], Decimal("0"))

        self.assertEqual(daily["total_trading_days"], 0)
        self.assertEqual(daily["winning_days_count"], 0)
        self.assertEqual(daily["losing_days_count"], 0)
        self.assertEqual(daily["breakeven_days_count"], 0)
        self.assertEqual(daily["best_day"], Decimal("0"))
        self.assertEqual(daily["worst_day"], Decimal("0"))

        self.assertEqual(dd["current_drawdown"], Decimal("0"))
        self.assertEqual(dd["max_drawdown"], Decimal("0"))

    def test_same_day_multiple_trades_aggregated_to_single_day_pnl(self):
        # Monday (2026-06-01): 3 trades (+100, -50, +200) = Net +250 (1 winning day)
        day1 = date(2026, 6, 1)
        Trade.objects.create(
            unique_id="t1",
            user=self.user,
            account=self.account_main,
            strategy=self.strategy_a,
            date=day1,
            instrument="EURUSD",
            direction="BUY",
            entry_price=Decimal("1.1000"),
            exit_price=Decimal("1.1010"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("100.00"),
        )
        Trade.objects.create(
            unique_id="t2",
            user=self.user,
            account=self.account_main,
            strategy=self.strategy_a,
            date=day1,
            instrument="GBPUSD",
            direction="SELL",
            entry_price=Decimal("1.3000"),
            exit_price=Decimal("1.3005"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("-50.00"),
        )
        Trade.objects.create(
            unique_id="t3",
            user=self.user,
            account=self.account_main,
            strategy=self.strategy_b,
            date=day1,
            instrument="US30",
            direction="BUY",
            entry_price=Decimal("38000"),
            exit_price=Decimal("38200"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("200.00"),
        )

        response = self.client.get(reverse("dashboard"), {"account": self.account_main.id})
        self.assertEqual(response.status_code, 200)

        daily = response.context["daily_performance"]
        self.assertEqual(daily["total_trading_days"], 1)
        self.assertEqual(daily["winning_days_count"], 1)
        self.assertEqual(daily["losing_days_count"], 0)
        self.assertEqual(daily["breakeven_days_count"], 0)
        self.assertEqual(daily["best_day"], Decimal("250.00"))
        self.assertEqual(daily["avg_win_day"], Decimal("250.00"))

        perf = response.context["performance_summary"]
        self.assertEqual(perf["total_trades"], 3)
        self.assertEqual(perf["winning_trades"], 2)
        self.assertEqual(perf["losing_trades"], 1)
        self.assertEqual(perf["gross_profit"], Decimal("300.00"))
        self.assertEqual(perf["gross_loss"], Decimal("-50.00"))
        self.assertEqual(perf["profit_factor"], 6.0) # 300 / 50 = 6.0

    def test_winning_losing_and_breakeven_days_and_streaks(self):
        # Day 1 (Win): +$300
        Trade.objects.create(
            unique_id="d1",
            user=self.user,
            account=self.account_main,
            date=date(2026, 6, 1),
            instrument="EURUSD",
            direction="BUY",
            entry_price=Decimal("1.1000"),
            exit_price=Decimal("1.1030"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("300.00"),
        )
        # Day 2 (Win): +$150
        Trade.objects.create(
            unique_id="d2",
            user=self.user,
            account=self.account_main,
            date=date(2026, 6, 2),
            instrument="EURUSD",
            direction="BUY",
            entry_price=Decimal("1.1000"),
            exit_price=Decimal("1.1015"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("150.00"),
        )
        # Day 3 (Loss): -$200
        Trade.objects.create(
            unique_id="d3",
            user=self.user,
            account=self.account_main,
            date=date(2026, 6, 3),
            instrument="GBPUSD",
            direction="SELL",
            entry_price=Decimal("1.3000"),
            exit_price=Decimal("1.3020"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("-200.00"),
        )
        # Day 4 (Breakeven day): +$100 and -$100 = $0 net
        Trade.objects.create(
            unique_id="d4a",
            user=self.user,
            account=self.account_main,
            date=date(2026, 6, 4),
            instrument="NAS100",
            direction="BUY",
            entry_price=Decimal("18000"),
            exit_price=Decimal("18100"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("100.00"),
        )
        Trade.objects.create(
            unique_id="d4b",
            user=self.user,
            account=self.account_main,
            date=date(2026, 6, 4),
            instrument="NAS100",
            direction="SELL",
            entry_price=Decimal("18100"),
            exit_price=Decimal("18200"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("-100.00"),
        )

        response = self.client.get(reverse("dashboard"), {"account": self.account_main.id})
        self.assertEqual(response.status_code, 200)

        daily = response.context["daily_performance"]
        self.assertEqual(daily["total_trading_days"], 4)
        self.assertEqual(daily["winning_days_count"], 2)
        self.assertEqual(daily["losing_days_count"], 1)
        self.assertEqual(daily["breakeven_days_count"], 1)
        self.assertEqual(daily["winning_days_pct"], 50.0)
        self.assertEqual(daily["losing_days_pct"], 25.0)
        self.assertEqual(daily["breakeven_days_pct"], 25.0)
        self.assertEqual(daily["best_day"], Decimal("300.00"))
        self.assertEqual(daily["worst_day"], Decimal("-200.00"))
        self.assertEqual(daily["avg_win_day"], Decimal("225.00")) # (300+150)/2 = 225
        self.assertEqual(daily["avg_loss_day"], Decimal("-200.00"))
        self.assertEqual(daily["max_win_streak"], 2) # Day 1 and Day 2
        self.assertEqual(daily["max_loss_streak"], 1) # Day 3

    def test_drawdown_peak_tracking(self):
        # Initial balance = 10,000
        # Trade 1: +$500 -> Balance = 10,500 (Peak = 10,500, DD = 0)
        # Trade 2: -$700 -> Balance = 9,800 (Peak = 10,500, DD = 700)
        # Trade 3: +$200 -> Balance = 10,000 (Peak = 10,500, Current DD = 500, Max DD = 700)
        Trade.objects.create(
            unique_id="dd1",
            user=self.user,
            account=self.account_main,
            date=date(2026, 6, 1),
            instrument="EURUSD",
            direction="BUY",
            entry_price=Decimal("1.10"),
            exit_price=Decimal("1.15"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("500.00"),
        )
        Trade.objects.create(
            unique_id="dd2",
            user=self.user,
            account=self.account_main,
            date=date(2026, 6, 2),
            instrument="EURUSD",
            direction="BUY",
            entry_price=Decimal("1.15"),
            exit_price=Decimal("1.08"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("-700.00"),
        )
        Trade.objects.create(
            unique_id="dd3",
            user=self.user,
            account=self.account_main,
            date=date(2026, 6, 3),
            instrument="EURUSD",
            direction="BUY",
            entry_price=Decimal("1.08"),
            exit_price=Decimal("1.10"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("200.00"),
        )

        response = self.client.get(reverse("dashboard"), {"account": self.account_main.id})
        self.assertEqual(response.status_code, 200)

        dd = response.context["drawdown_metrics"]
        self.assertEqual(dd["peak_balance"], Decimal("10500.00"))
        self.assertEqual(dd["max_drawdown"], Decimal("700.00"))
        self.assertEqual(dd["current_drawdown"], Decimal("500.00"))

    def test_account_filtering_isolates_daily_analytics_and_totals(self):
        # Trade on Account Main: +$400
        Trade.objects.create(
            unique_id="acc-m",
            user=self.user,
            account=self.account_main,
            date=date(2026, 6, 1),
            instrument="EURUSD",
            direction="BUY",
            entry_price=Decimal("1.10"),
            exit_price=Decimal("1.14"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("400.00"),
        )
        # Trade on Account Secondary: -$150
        Trade.objects.create(
            unique_id="acc-s",
            user=self.user,
            account=self.account_sec,
            date=date(2026, 6, 1),
            instrument="GBPUSD",
            direction="SELL",
            entry_price=Decimal("1.30"),
            exit_price=Decimal("1.315"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("-150.00"),
        )

        # All Accounts
        response_all = self.client.get(reverse("dashboard"))
        self.assertEqual(response_all.context["current_balance"], Decimal("15250.00")) # 10000+5000 + 400 - 150 = 15250
        self.assertEqual(response_all.context["daily_performance"]["best_day"], Decimal("250.00")) # Combined June 1st = +250

        # Account Main only
        response_main = self.client.get(reverse("dashboard"), {"account": self.account_main.id})
        self.assertEqual(response_main.context["current_balance"], Decimal("10400.00"))
        self.assertEqual(response_main.context["daily_performance"]["best_day"], Decimal("400.00"))

        # Account Secondary only
        response_sec = self.client.get(reverse("dashboard"), {"account": self.account_sec.id})
        self.assertEqual(response_sec.context["current_balance"], Decimal("4850.00"))
        self.assertEqual(response_sec.context["daily_performance"]["best_day"], Decimal("-150.00"))
        self.assertEqual(response_sec.context["daily_performance"]["losing_days_count"], 1)
        self.assertEqual(response_sec.context["daily_performance"]["winning_days_count"], 0)


class PartialCloseLifecycleAndSyncTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="partial-trader", password="testpass")
        self.account_a = TradingAccount.objects.create(
            user=self.user, account_number="10001", nickname="Account A"
        )
        self.account_b = TradingAccount.objects.create(
            user=self.user, account_number="10002", nickname="Account B"
        )

    def test_scenario_1_normal_trade(self):
        from trading.services.event_processor import process_event
        from trading.models import TradeStatus

        open_ev = TradeEvent.objects.create(
            user=self.user,
            account=self.account_a,
            event_id="s1-open",
            position_id="7001",
            deal_id="d-7001-1",
            event="deal_opened",
            status="history",
            symbol="GBPUSD",
            side="BUY",
            volume=Decimal("1.00"),
            price=Decimal("1.27000"),
            profit=Decimal("0.00"),
            event_time=datetime(2026, 5, 1, 10, 0, tzinfo=dt_timezone.utc),
        )
        trade = process_event(open_ev)
        self.assertIsNotNone(trade)
        self.assertEqual(trade.status, TradeStatus.OPEN)
        self.assertEqual(trade.initial_volume, Decimal("1.00"))
        self.assertEqual(trade.remaining_volume, Decimal("1.00"))
        self.assertEqual(trade.executions.count(), 1)

        close_ev = TradeEvent.objects.create(
            user=self.user,
            account=self.account_a,
            event_id="s1-close",
            position_id="7001",
            deal_id="d-7001-2",
            event="deal_closed",
            status="history",
            symbol="GBPUSD",
            side="SELL",
            volume=Decimal("1.00"),
            price=Decimal("1.27500"),
            profit=Decimal("500.00"),
            event_time=datetime(2026, 5, 1, 12, 0, tzinfo=dt_timezone.utc),
        )
        trade = process_event(close_ev)
        self.assertEqual(trade.status, TradeStatus.CLOSED)
        self.assertEqual(trade.closed_volume, Decimal("1.00"))
        self.assertEqual(trade.remaining_volume, Decimal("0.00"))
        self.assertEqual(trade.profit_loss, Decimal("500.00"))
        self.assertEqual(trade.executions.count(), 2)
        self.assertEqual(Trade.objects.filter(user=self.user, account=self.account_a).count(), 1)

    def test_scenario_2_one_partial(self):
        from trading.services.event_processor import process_event
        from trading.models import TradeStatus

        # 1. Open 1.00 lot
        open_ev = TradeEvent.objects.create(
            user=self.user,
            account=self.account_a,
            event_id="s2-open",
            position_id="7002",
            deal_id="d-7002-1",
            event="deal_opened",
            status="history",
            symbol="GBPUSD",
            side="BUY",
            volume=Decimal("1.00"),
            price=Decimal("1.27000"),
            profit=Decimal("0.00"),
            event_time=datetime(2026, 5, 1, 10, 0, tzinfo=dt_timezone.utc),
        )
        trade = process_event(open_ev)

        # 2. Partial Close 0.30 lot @ 1.27200 (+60.00)
        part_ev = TradeEvent.objects.create(
            user=self.user,
            account=self.account_a,
            event_id="s2-part1",
            position_id="7002",
            deal_id="d-7002-2",
            event="deal_closed",
            status="history",
            symbol="GBPUSD",
            side="SELL",
            volume=Decimal("0.30"),
            price=Decimal("1.27200"),
            profit=Decimal("60.00"),
            event_time=datetime(2026, 5, 1, 10, 30, tzinfo=dt_timezone.utc),
        )
        trade = process_event(part_ev)
        self.assertEqual(trade.status, TradeStatus.PARTIALLY_CLOSED)
        self.assertEqual(trade.initial_volume, Decimal("1.00"))
        self.assertEqual(trade.closed_volume, Decimal("0.30"))
        self.assertEqual(trade.remaining_volume, Decimal("0.70"))
        self.assertEqual(trade.profit_loss, Decimal("60.00"))
        self.assertEqual(trade.exit_price, Decimal("1.27200"))

        # 3. Final Close 0.70 lot @ 1.27500 (+350.00)
        final_ev = TradeEvent.objects.create(
            user=self.user,
            account=self.account_a,
            event_id="s2-final",
            position_id="7002",
            deal_id="d-7002-3",
            event="deal_closed",
            status="history",
            symbol="GBPUSD",
            side="SELL",
            volume=Decimal("0.70"),
            price=Decimal("1.27500"),
            profit=Decimal("350.00"),
            event_time=datetime(2026, 5, 1, 11, 0, tzinfo=dt_timezone.utc),
        )
        trade = process_event(final_ev)
        self.assertEqual(trade.status, TradeStatus.CLOSED)
        self.assertEqual(trade.closed_volume, Decimal("1.00"))
        self.assertEqual(trade.remaining_volume, Decimal("0.00"))
        self.assertEqual(trade.profit_loss, Decimal("410.00"))
        self.assertEqual(trade.executions.count(), 3)
        self.assertEqual(Trade.objects.filter(user=self.user, account=self.account_a).count(), 1)

    def test_scenario_3_multiple_partials(self):
        from trading.services.event_processor import process_event
        from trading.models import TradeStatus

        # Open 1.00 lot @ 1.27000
        process_event(TradeEvent.objects.create(
            user=self.user, account=self.account_a, event_id="s3-1", position_id="7003",
            deal_id="d-7003-1", event="deal_opened", status="history", symbol="GBPUSD", side="BUY",
            volume=Decimal("1.00"), price=Decimal("1.27000"), profit=Decimal("0.00"),
            event_time=datetime(2026, 5, 1, 10, 0, tzinfo=dt_timezone.utc),
        ))
        # Partial 1: 0.30 @ 1.27200 (+60)
        process_event(TradeEvent.objects.create(
            user=self.user, account=self.account_a, event_id="s3-2", position_id="7003",
            deal_id="d-7003-2", event="deal_closed", status="history", symbol="GBPUSD", side="SELL",
            volume=Decimal("0.30"), price=Decimal("1.27200"), profit=Decimal("60.00"),
            event_time=datetime(2026, 5, 1, 10, 30, tzinfo=dt_timezone.utc),
        ))
        # Partial 2: 0.30 @ 1.27400 (+120)
        process_event(TradeEvent.objects.create(
            user=self.user, account=self.account_a, event_id="s3-3", position_id="7003",
            deal_id="d-7003-3", event="deal_closed", status="history", symbol="GBPUSD", side="SELL",
            volume=Decimal("0.30"), price=Decimal("1.27400"), profit=Decimal("120.00"),
            event_time=datetime(2026, 5, 1, 11, 0, tzinfo=dt_timezone.utc),
        ))
        # Partial 3: 0.20 @ 1.27500 (+100)
        process_event(TradeEvent.objects.create(
            user=self.user, account=self.account_a, event_id="s3-4", position_id="7003",
            deal_id="d-7003-4", event="deal_closed", status="history", symbol="GBPUSD", side="SELL",
            volume=Decimal("0.20"), price=Decimal("1.27500"), profit=Decimal("100.00"),
            event_time=datetime(2026, 5, 1, 11, 30, tzinfo=dt_timezone.utc),
        ))
        # Final: 0.20 @ 1.27600 (+120)
        trade = process_event(TradeEvent.objects.create(
            user=self.user, account=self.account_a, event_id="s3-5", position_id="7003",
            deal_id="d-7003-5", event="deal_closed", status="history", symbol="GBPUSD", side="SELL",
            volume=Decimal("0.20"), price=Decimal("1.27600"), profit=Decimal("120.00"),
            event_time=datetime(2026, 5, 1, 12, 0, tzinfo=dt_timezone.utc),
        ))

        self.assertEqual(trade.status, TradeStatus.CLOSED)
        self.assertEqual(trade.initial_volume, Decimal("1.00"))
        self.assertEqual(trade.closed_volume, Decimal("1.00"))
        self.assertEqual(trade.remaining_volume, Decimal("0.00"))
        self.assertEqual(trade.profit_loss, Decimal("400.00")) # 60 + 120 + 100 + 120 = 400
        # Weighted exit price = (0.3*1.272 + 0.3*1.274 + 0.2*1.275 + 0.2*1.276) / 1.0 = 1.27400
        self.assertEqual(trade.exit_price, Decimal("1.27400"))
        self.assertEqual(trade.executions.count(), 5)
        self.assertEqual(Trade.objects.filter(user=self.user, account=self.account_a).count(), 1)

    def test_scenario_4_duplicate_events(self):
        from trading.services.event_processor import process_event
        from trading.models import TradeStatus

        # Open event
        process_event(TradeEvent.objects.create(
            user=self.user, account=self.account_a, event_id="s4-open", position_id="7004",
            deal_id="d-7004-1", event="deal_opened", status="history", symbol="EURUSD", side="BUY",
            volume=Decimal("1.00"), price=Decimal("1.10000"), profit=Decimal("0.00"),
            event_time=datetime(2026, 5, 1, 10, 0, tzinfo=dt_timezone.utc),
        ))

        # Partial event sent 1st time
        part1 = TradeEvent.objects.create(
            user=self.user, account=self.account_a, event_id="s4-part-1", position_id="7004",
            deal_id="d-7004-2", event="deal_closed", status="history", symbol="EURUSD", side="SELL",
            volume=Decimal("0.30"), price=Decimal("1.10500"), profit=Decimal("150.00"),
            event_time=datetime(2026, 5, 1, 10, 30, tzinfo=dt_timezone.utc),
        )
        trade = process_event(part1)
        self.assertEqual(trade.executions.count(), 2)
        self.assertEqual(trade.profit_loss, Decimal("150.00"))

        # Partial event sent 2nd time (duplicate deal)
        part2 = TradeEvent.objects.create(
            user=self.user, account=self.account_a, event_id="s4-part-2", position_id="7004",
            deal_id="d-7004-2", event="deal_closed", status="history", symbol="EURUSD", side="SELL",
            volume=Decimal("0.30"), price=Decimal("1.10500"), profit=Decimal("150.00"),
            event_time=datetime(2026, 5, 1, 10, 30, tzinfo=dt_timezone.utc),
        )
        trade = process_event(part2)
        self.assertEqual(trade.executions.count(), 2)
        self.assertEqual(trade.profit_loss, Decimal("150.00"))
        self.assertEqual(trade.closed_volume, Decimal("0.30"))
        self.assertEqual(trade.remaining_volume, Decimal("0.70"))

    def test_scenario_5_out_of_order_events(self):
        from trading.services.event_processor import process_event
        from trading.models import TradeStatus

        # 1. Entry arrives (deal 5001, 1.00 lot @ 1.27000)
        open_ev = TradeEvent.objects.create(
            user=self.user, account=self.account_a, event_id="s5-open", position_id="7005",
            deal_id="d-7005-1", event="deal_opened", status="history", symbol="GBPUSD", side="BUY",
            volume=Decimal("1.00"), price=Decimal("1.27000"), profit=Decimal("0.00"),
            event_time=datetime(2026, 5, 1, 10, 0, tzinfo=dt_timezone.utc),
        )
        process_event(open_ev)

        # 2. FINAL close arrives FIRST (deal 5003, 0.40 lot @ 1.27600, pnl=240.00, time 12:00)
        final_ev = TradeEvent.objects.create(
            user=self.user, account=self.account_a, event_id="s5-final", position_id="7005",
            deal_id="d-7005-3", event="deal_closed", status="history", symbol="GBPUSD", side="SELL",
            volume=Decimal("0.40"), price=Decimal("1.27600"), profit=Decimal("240.00"),
            event_time=datetime(2026, 5, 1, 12, 0, tzinfo=dt_timezone.utc),
        )
        trade = process_event(final_ev)
        self.assertEqual(trade.closed_volume, Decimal("0.40"))
        self.assertEqual(trade.remaining_volume, Decimal("0.60"))
        self.assertEqual(trade.status, TradeStatus.PARTIALLY_CLOSED)

        # 3. PARTIAL close arrives LATER (deal 5002, 0.60 lot @ 1.27300, pnl=180.00, time 11:00)
        part_ev = TradeEvent.objects.create(
            user=self.user, account=self.account_a, event_id="s5-part", position_id="7005",
            deal_id="d-7005-2", event="deal_closed", status="history", symbol="GBPUSD", side="SELL",
            volume=Decimal("0.60"), price=Decimal("1.27300"), profit=Decimal("180.00"),
            event_time=datetime(2026, 5, 1, 11, 0, tzinfo=dt_timezone.utc),
        )
        trade = process_event(part_ev)

        self.assertEqual(trade.status, TradeStatus.CLOSED)
        self.assertEqual(trade.initial_volume, Decimal("1.00"))
        self.assertEqual(trade.closed_volume, Decimal("1.00"))
        self.assertEqual(trade.remaining_volume, Decimal("0.00"))
        self.assertEqual(trade.profit_loss, Decimal("420.00"))
        # Weighted exit price = (0.6*1.27300 + 0.4*1.27600) / 1.0 = 1.27420
        self.assertEqual(trade.exit_price, Decimal("1.27420"))

    def test_scenario_6_multiple_accounts(self):
        from trading.services.event_processor import process_event
        from trading.models import TradeStatus

        # Account A opens position 8888
        process_event(TradeEvent.objects.create(
            user=self.user, account=self.account_a, event_id="s6-a-open", position_id="8888",
            deal_id="d-a-1", event="deal_opened", status="history", symbol="EURUSD", side="BUY",
            volume=Decimal("1.00"), price=Decimal("1.10000"), profit=Decimal("0.00"),
            event_time=datetime(2026, 5, 1, 10, 0, tzinfo=dt_timezone.utc),
        ))
        # Account B opens identical position 8888
        process_event(TradeEvent.objects.create(
            user=self.user, account=self.account_b, event_id="s6-b-open", position_id="8888",
            deal_id="d-b-1", event="deal_opened", status="history", symbol="EURUSD", side="BUY",
            volume=Decimal("1.00"), price=Decimal("1.10000"), profit=Decimal("0.00"),
            event_time=datetime(2026, 5, 1, 10, 0, tzinfo=dt_timezone.utc),
        ))

        # Account A partially closes (0.50 @ 1.10500, +250)
        process_event(TradeEvent.objects.create(
            user=self.user, account=self.account_a, event_id="s6-a-part", position_id="8888",
            deal_id="d-a-2", event="deal_closed", status="history", symbol="EURUSD", side="SELL",
            volume=Decimal("0.50"), price=Decimal("1.10500"), profit=Decimal("250.00"),
            event_time=datetime(2026, 5, 1, 11, 0, tzinfo=dt_timezone.utc),
        ))
        # Account B fully closes (1.00 @ 1.11000, +1000)
        process_event(TradeEvent.objects.create(
            user=self.user, account=self.account_b, event_id="s6-b-close", position_id="8888",
            deal_id="d-b-2", event="deal_closed", status="history", symbol="EURUSD", side="SELL",
            volume=Decimal("1.00"), price=Decimal("1.11000"), profit=Decimal("1000.00"),
            event_time=datetime(2026, 5, 1, 11, 30, tzinfo=dt_timezone.utc),
        ))

        trade_a = Trade.objects.get(user=self.user, account=self.account_a, position_id="8888")
        trade_b = Trade.objects.get(user=self.user, account=self.account_b, position_id="8888")

        self.assertEqual(trade_a.status, TradeStatus.PARTIALLY_CLOSED)
        self.assertEqual(trade_a.remaining_volume, Decimal("0.50"))
        self.assertEqual(trade_a.profit_loss, Decimal("250.00"))

        self.assertEqual(trade_b.status, TradeStatus.CLOSED)
        self.assertEqual(trade_b.remaining_volume, Decimal("0.00"))
        self.assertEqual(trade_b.profit_loss, Decimal("1000.00"))

    def test_scenario_7_rapid_partials(self):
        from trading.services.event_processor import process_event
        from trading.models import TradeStatus

        # Open 1.00 lot
        process_event(TradeEvent.objects.create(
            user=self.user, account=self.account_a, event_id="s7-open", position_id="7007",
            deal_id="d-7007-1", event="deal_opened", status="history", symbol="GBPUSD", side="BUY",
            volume=Decimal("1.00"), price=Decimal("1.27000"), profit=Decimal("0.00"),
            event_time=datetime(2026, 5, 1, 10, 0, 0, tzinfo=dt_timezone.utc),
        ))

        # Rapid 4 x 0.25 closes in rapid succession (1 second apart)
        for i in range(1, 5):
            process_event(TradeEvent.objects.create(
                user=self.user, account=self.account_a, event_id=f"s7-p{i}", position_id="7007",
                deal_id=f"d-7007-p{i}", event="deal_closed", status="history", symbol="GBPUSD", side="SELL",
                volume=Decimal("0.25"), price=Decimal("1.27200") + Decimal(f"0.00100") * i,
                profit=Decimal("25.00") * i,
                event_time=datetime(2026, 5, 1, 10, 0, i, tzinfo=dt_timezone.utc),
            ))

        trade = Trade.objects.get(user=self.user, account=self.account_a, position_id="7007")
        self.assertEqual(trade.status, TradeStatus.CLOSED)
        self.assertEqual(trade.initial_volume, Decimal("1.00"))
        self.assertEqual(trade.closed_volume, Decimal("1.00"))
        self.assertEqual(trade.remaining_volume, Decimal("0.00"))
        self.assertEqual(trade.profit_loss, Decimal("250.00")) # 25 + 50 + 75 + 100 = 250
        self.assertEqual(trade.executions.count(), 5)

    def test_scenario_8_restart_reconnect(self):
        from trading.services.event_processor import create_trades_from_events, process_event
        from trading.models import TradeStatus

        # Pre-populate events
        e1 = TradeEvent.objects.create(
            user=self.user, account=self.account_a, event_id="s8-1", position_id="7008",
            deal_id="d-7008-1", event="deal_opened", status="history", symbol="EURUSD", side="BUY",
            volume=Decimal("1.00"), price=Decimal("1.10000"), profit=Decimal("0.00"),
            event_time=datetime(2026, 5, 1, 10, 0, tzinfo=dt_timezone.utc),
        )
        e2 = TradeEvent.objects.create(
            user=self.user, account=self.account_a, event_id="s8-2", position_id="7008",
            deal_id="d-7008-2", event="deal_closed", status="history", symbol="EURUSD", side="SELL",
            volume=Decimal("0.50"), price=Decimal("1.10500"), profit=Decimal("250.00"),
            event_time=datetime(2026, 5, 1, 10, 30, tzinfo=dt_timezone.utc),
        )

        # Run 1
        create_trades_from_events(self.user)
        trade_count_1 = Trade.objects.filter(user=self.user, account=self.account_a, position_id="7008").count()
        self.assertEqual(trade_count_1, 1)

        # Re-run / resume synchronization (simulate restart)
        create_trades_from_events(self.user)
        trade_count_2 = Trade.objects.filter(user=self.user, account=self.account_a, position_id="7008").count()
        self.assertEqual(trade_count_2, 1)

        trade = Trade.objects.get(user=self.user, account=self.account_a, position_id="7008")
        self.assertEqual(trade.closed_volume, Decimal("0.50"))
        self.assertEqual(trade.remaining_volume, Decimal("0.50"))
        self.assertEqual(trade.profit_loss, Decimal("250.00"))
        self.assertEqual(trade.status, TradeStatus.PARTIALLY_CLOSED)


class StrategyPerformanceViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="charttrader", password="testpass123")
        self.client.login(username="charttrader", password="testpass123")

    def test_strategy_performance_page_renders_empty_state(self):
        response = self.client.get(reverse("strategy"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Strategy Performance")
        self.assertContains(response, "id=\"strategyChart\"")
        self.assertContains(response, "id=\"strategyComparisonChart\"")
        self.assertContains(response, "strategy.js")
        self.assertContains(response, "strategy-chart-data")

        self.assertEqual(response.context["total_strategies"], 0)
        self.assertEqual(response.context["total_trades"], 0)
        self.assertEqual(response.context["total_win_rate"], 0.0)
        self.assertEqual(response.context["total_pnl"], 0.0)

    def test_create_strategy_via_post(self):
        response = self.client.post(reverse("strategy"), {
            "strategy_name": "London Breakout",
            "description": "07:00 - 09:00 UTC box breakout",
        })
        self.assertEqual(response.status_code, 302)
        strat = Strategy.objects.get(user=self.user, name="London Breakout")
        self.assertEqual(strat.description, "07:00 - 09:00 UTC box breakout")

    def test_strategy_performance_with_trades_and_stats(self):
        strat = Strategy.objects.create(user=self.user, name="NY Session")
        Trade.objects.create(
            unique_id="t-strat-1",
            user=self.user,
            strategy=strat,
            date=date(2026, 6, 1),
            instrument="EURUSD",
            direction="BUY",
            entry_price=Decimal("1.1000"),
            exit_price=Decimal("1.1050"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("150.00"),
        )
        Trade.objects.create(
            unique_id="t-strat-2",
            user=self.user,
            strategy=strat,
            date=date(2026, 6, 2),
            instrument="EURUSD",
            direction="BUY",
            entry_price=Decimal("1.1000"),
            exit_price=Decimal("1.0950"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("-50.00"),
        )

        response = self.client.get(reverse("strategy"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_strategies"], 1)
        self.assertEqual(response.context["total_trades"], 2)
        self.assertEqual(response.context["total_wins"], 1)
        self.assertEqual(response.context["total_losses"], 1)
        self.assertEqual(response.context["total_win_rate"], 50.0)
        self.assertEqual(response.context["total_pnl"], 100.0)

        chart_data = response.context["chart_data_obj"]
        self.assertEqual(chart_data["data"], [1, 1])
        self.assertEqual(chart_data["strategies"]["names"], ["NY Session"])
        self.assertEqual(chart_data["strategies"]["pnl"], [100.0])

    def test_edit_strategy_via_post(self):
        strat = Strategy.objects.create(user=self.user, name="Old Name", description="Old desc")
        response = self.client.post(reverse("edit_strategy", args=[strat.id]), {
            "strategy_name": "New Name",
            "description": "Updated rules",
            "is_active": "on",
        })
        self.assertEqual(response.status_code, 302)
        strat.refresh_from_db()
        self.assertEqual(strat.name, "New Name")
        self.assertEqual(strat.description, "Updated rules")

    def test_delete_strategy_preserves_trades(self):
        strat = Strategy.objects.create(user=self.user, name="To Delete")
        trade = Trade.objects.create(
            unique_id="preserve-trade",
            user=self.user,
            strategy=strat,
            date=date(2026, 6, 1),
            instrument="GBPUSD",
            direction="BUY",
            entry_price=Decimal("1.2500"),
            exit_price=Decimal("1.2550"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("100.00"),
        )
        response = self.client.post(reverse("delete_strategy", args=[strat.id]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Strategy.objects.filter(id=strat.id).exists())
        trade.refresh_from_db()
        self.assertIsNone(trade.strategy)

    def test_assign_unassigned_trades(self):
        strat = Strategy.objects.create(user=self.user, name="Target Strategy")
        trade = Trade.objects.create(
            unique_id="unassigned-trade",
            user=self.user,
            strategy=None,
            date=date(2026, 6, 1),
            instrument="US30",
            direction="BUY",
            entry_price=Decimal("38000"),
            exit_price=Decimal("38100"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("200.00"),
        )
        response = self.client.post(reverse("assign_unassigned_trades"), {
            "target_strategy_id": strat.id,
        })
        self.assertEqual(response.status_code, 302)
        trade.refresh_from_db()
        self.assertEqual(trade.strategy, strat)

    def test_collect_trades_page_contains_strategy_field(self):
        strat_a = Strategy.objects.create(user=self.user, name="Alpha Strategy")
        strat_b = Strategy.objects.create(user=self.user, name="Beta Strategy")
        response = self.client.get(reverse("add"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Strategy Followed")
        self.assertContains(response, "Alpha Strategy")
        self.assertContains(response, "Beta Strategy")

    def test_collect_trades_with_selected_strategy(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        strat_a = Strategy.objects.create(user=self.user, name="Strategy 1")
        strat_b = Strategy.objects.create(user=self.user, name="Strategy 2")
        html_content = b"""
        <table>
            <tr>
                <th>Ticket</th><th>Open Time</th><th>Type</th><th>Size</th>
                <th>Item</th><th>Price</th><th>S / L</th><th>T / P</th>
                <th>Close Time</th><th>Price</th><th>Commission</th><th>Taxes</th>
                <th>Swap</th><th>Profit</th>
            </tr>
            <tr>
                <td>998811</td><td>2026.05.01 09:00:00</td><td>buy</td>
                <td>0.10</td><td>EURUSD</td><td>1.1000</td><td>0</td>
                <td>0</td><td>2026.05.01 10:00:00</td><td>1.1050</td>
                <td>0</td><td>0</td><td>0</td><td>75.00</td>
            </tr>
        </table>
        """
        uploaded_file = SimpleUploadedFile("report.html", html_content, content_type="text/html")
        response = self.client.post(reverse("add"), {
            "file": uploaded_file,
            "strategy": strat_b.id,
            "followed_strategy": "on",
            "strategy_outcome": "W",
        })
        self.assertEqual(response.status_code, 302)
        trade = Trade.objects.get(user=self.user, unique_id="998811")
        self.assertEqual(trade.strategy, strat_b)
        self.assertTrue(trade.followed_strategy)
        self.assertEqual(trade.strategy_outcome, "W")

    def test_journal_entry_with_selected_strategy(self):
        strat_a = Strategy.objects.create(user=self.user, name="Playbook A")
        strat_b = Strategy.objects.create(user=self.user, name="Playbook B")
        trade = Trade.objects.create(
            unique_id="trade-journal-test",
            user=self.user,
            strategy=strat_a,
            date=date(2026, 6, 1),
            instrument="EURUSD",
            direction="BUY",
            entry_price=Decimal("1.1000"),
            exit_price=Decimal("1.1050"),
            lot_size=Decimal("1.00"),
            profit_loss=Decimal("50.00"),
        )
        response = self.client.post(reverse("journal"), {
            "trade": trade.id,
            "entry": "Strictly adhered to playbook B rules.",
            "strategy": strat_b.id,
            "followed_strategy": "on",
            "strategy_outcome": "win",
        })
        self.assertEqual(response.status_code, 302)
        trade.refresh_from_db()
        self.assertEqual(trade.strategy, strat_b)




