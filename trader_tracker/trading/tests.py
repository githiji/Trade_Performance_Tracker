from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from trading.models import JournalEntry, Strategy, Trade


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
