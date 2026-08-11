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
        self.assertEqual(trades[0].entry_price, Decimal("1.1000"))
        self.assertEqual(trades[0].exit_price, Decimal("1.1050"))
        self.assertEqual(trades[1].entry_price, Decimal("1.1010"))
        self.assertEqual(trades[1].exit_price, Decimal("1.1060"))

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

