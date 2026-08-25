from decimal import Decimal
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class TradeStatus(models.TextChoices):
    OPEN = "OPEN", "Open"
    PARTIALLY_CLOSED = "PARTIALLY_CLOSED", "Partially Closed"
    CLOSED = "CLOSED", "Closed"


class Tag(models.Model):
    name = models.CharField(max_length=50)
    user = models.ForeignKey(User, on_delete=models.CASCADE)

    def __str__(self):
        return self.name


class Strategy(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)
    wins = models.IntegerField(default=0)
    losses = models.IntegerField(default=0)
    total_trades = models.IntegerField(default=0)
    total_pnl = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    def __str__(self):
        return self.name


class AccountType(models.TextChoices):
    PERSONAL = "PERSONAL", "Personal"
    CHALLENGE = "CHALLENGE", "Challenge"
    FUNDED = "FUNDED", "Funded"
    INSTANT = "INSTANT", "Instant Funding"
    DEMO = "DEMO", "Demo"


class AccountStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    PASSED = "PASSED", "Passed"
    FUNDED = "FUNDED", "Funded"
    BREACHED = "BREACHED", "Breached"
    ARCHIVED = "ARCHIVED", "Archived"


class TradingAccount(models.Model):
    AccountType = AccountType
    AccountStatus = AccountStatus
    ACTIVE_STATUSES = (
        AccountStatus.ACTIVE,
        AccountStatus.PASSED,
        AccountStatus.FUNDED,
    )

    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="trading_accounts", verbose_name="User"
    )
    account_number = models.CharField(
        max_length=50, verbose_name="Account Number", help_text="Unique account identifier or login ID"
    )
    broker = models.CharField(
        max_length=100, blank=True, verbose_name="Broker", help_text="Broker name (e.g., FTMO, IC Markets)"
    )
    server = models.CharField(
        max_length=100, blank=True, verbose_name="Server", help_text="Trading server (e.g., FTMO-Demo)"
    )
    nickname = models.CharField(
        max_length=100, blank=True, verbose_name="Account Nickname", help_text="Friendly display name (e.g., FTMO 100K, Personal Scalping)"
    )
    currency = models.CharField(max_length=10, blank=True, default="USD", verbose_name="Currency")
    leverage = models.DecimalField(max_digits=8, decimal_places=2, default=1, verbose_name="Leverage")
    initial_balance = models.DecimalField(max_digits=12, decimal_places=2, default=0, verbose_name="Initial Balance")
    account_type = models.CharField(
        max_length=20,
        choices=AccountType.choices,
        default=AccountType.PERSONAL,
        verbose_name="Account Type",
        help_text="Classification of trading account",
    )
    status = models.CharField(
        max_length=20,
        choices=AccountStatus.choices,
        default=AccountStatus.ACTIVE,
        verbose_name="Account Status",
        help_text="Current lifecycle state of the account",
    )
    is_active = models.BooleanField(default=True, verbose_name="Is Active")
    started_at = models.DateTimeField(null=True, blank=True, verbose_name="Started At", help_text="When trading or challenge began")
    passed_at = models.DateTimeField(null=True, blank=True, verbose_name="Passed At", help_text="When evaluation was passed")
    closed_at = models.DateTimeField(null=True, blank=True, verbose_name="Closed At", help_text="When account was closed or breached")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Created At")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "account_number"],
                name="unique_account_number_per_user",
            )
        ]
        ordering = ["-is_active", "account_number"]
        verbose_name = "Trading Account"
        verbose_name_plural = "Trading Accounts"

    def display_name(self) -> str:
        if self.nickname:
            return self.nickname
        return self.account_number

    def can_delete(self) -> bool:
        return not self.trades.exists() and not self.events.exists()

    def is_available_for_new_trades(self) -> bool:
        return self.status == AccountStatus.ACTIVE

    def mark_breached(self) -> None:
        self.status = AccountStatus.BREACHED
        self.is_active = False
        if not self.closed_at:
            self.closed_at = timezone.now()
        self.save(update_fields=["status", "is_active", "closed_at"])

    def mark_passed(self) -> None:
        self.status = AccountStatus.PASSED
        if not self.passed_at:
            self.passed_at = timezone.now()
        self.save(update_fields=["status", "is_active", "passed_at"])

    def mark_funded(self) -> None:
        self.status = AccountStatus.FUNDED
        self.account_type = AccountType.FUNDED
        if not self.passed_at:
            self.passed_at = timezone.now()
        self.save(update_fields=["status", "account_type", "is_active", "passed_at"])

    def archive(self) -> None:
        self.status = AccountStatus.ARCHIVED
        self.is_active = False
        if not self.closed_at:
            self.closed_at = timezone.now()
        self.save(update_fields=["status", "is_active", "closed_at"])

    def restore(self) -> None:
        self.status = AccountStatus.ACTIVE
        self.is_active = True
        self.closed_at = None
        self.save(update_fields=["status", "is_active", "closed_at"])

    def clean(self) -> None:
        super().clean()
        errors = {}

        self.account_number = (self.account_number or "").strip()
        self.nickname = (self.nickname or "").strip()
        self.broker = (self.broker or "").strip()
        self.server = (self.server or "").strip()
        self.currency = (self.currency or "USD").strip().upper()

        if not self.account_number:
            errors["account_number"] = "Account number is required."

        if self.user_id and self.account_number:
            duplicate_accounts = TradingAccount.objects.filter(
                user_id=self.user_id,
                account_number=self.account_number,
            )
            if self.pk:
                duplicate_accounts = duplicate_accounts.exclude(pk=self.pk)
            if duplicate_accounts.exists():
                errors["account_number"] = "Account number must be unique per user."

        if self.status == AccountStatus.PASSED and not self.passed_at:
            self.passed_at = timezone.now()

        if self.status in (AccountStatus.BREACHED, AccountStatus.ARCHIVED) and not self.closed_at:
            self.closed_at = timezone.now()

        if errors:
            raise ValidationError(errors)

    def delete(self, *args, **kwargs):
        if not self.can_delete():
            raise ValidationError(
                "Cannot delete an account with associated trades or trade events. Archive it instead."
            )
        super().delete(*args, **kwargs)

    def save(self, *args, **kwargs):
        self.full_clean()
        self.is_active = self.status in self.ACTIVE_STATUSES
        super().save(*args, **kwargs)

    def __str__(self):
        return self.display_name()


class Trade(models.Model):
    unique_id = models.CharField(max_length=255, null=True, blank=True)
    position_id = models.CharField(max_length=100, blank=True, null=True, db_index=True)
    strategy = models.ForeignKey(Strategy, on_delete=models.CASCADE, null=True, blank=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    account = models.ForeignKey(
        TradingAccount,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="trades",
    )
    date = models.DateField()
    instrument = models.CharField(max_length=100)
    direction = models.CharField(max_length=4, choices=[("BUY", "Buy"), ("SELL", "Sell")])
    entry_price = models.DecimalField(max_digits=12, decimal_places=5)
    exit_price = models.DecimalField(max_digits=12, decimal_places=5)
    lot_size = models.DecimalField(max_digits=10, decimal_places=2)
    profit_loss = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(
        max_length=20,
        choices=TradeStatus.choices,
        default=TradeStatus.OPEN,
    )
    initial_volume = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    remaining_volume = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    closed_volume = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    opened_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    tags = models.ManyToManyField(Tag, blank=True)
    followed_strategy = models.BooleanField(default=False)
    strategy_outcome = models.CharField(
        max_length=1,
        choices=[("W", "Win"), ("L", "Loss")],
        blank=True,
        null=True,
    )

    @property
    def account_number(self):
        return self.account.account_number if self.account else ""

    def recalculate_from_executions(self, save=True):
        executions = list(self.executions.all().order_by("executed_at", "id"))
        if not executions:
            return

        entry_types = {"ENTRY", "INCREASE", "OPEN"}
        exit_types = {"PARTIAL_CLOSE", "FINAL_CLOSE", "CLOSE", "REVERSAL"}

        entry_execs = [
            e for e in executions
            if e.execution_type in entry_types
            or (e.execution_type not in exit_types and Decimal(str(e.pnl or 0)) == 0 and not any(k in (e.execution_type or "").lower() for k in ["close", "exit"]))
        ]
        exit_execs = [
            e for e in executions
            if e.execution_type in exit_types
            or (e not in entry_execs and (Decimal(str(e.pnl or 0)) != 0 or any(k in (e.execution_type or "").lower() for k in ["close", "exit"])))
        ]

        total_entry_vol = sum(Decimal(str(e.volume or 0)) for e in entry_execs)
        total_exit_vol = sum(Decimal(str(e.volume or 0)) for e in exit_execs)

        if total_entry_vol == Decimal("0.00") and total_exit_vol > Decimal("0.00"):
            total_entry_vol = total_exit_vol

        remaining_vol = max(Decimal("0.00"), total_entry_vol - total_exit_vol)
        total_pnl = sum(Decimal(str(e.pnl or 0)) for e in exit_execs)

        if total_entry_vol > Decimal("0.00") and entry_execs:
            weighted_entry = sum(Decimal(str(e.volume or 0)) * Decimal(str(e.price or 0)) for e in entry_execs)
            sum_entry_weights = sum(Decimal(str(e.volume or 0)) for e in entry_execs)
            avg_entry_price = weighted_entry / sum_entry_weights if sum_entry_weights else (self.entry_price or Decimal("0.00"))
        else:
            avg_entry_price = self.entry_price or Decimal("0.00")

        if total_exit_vol > Decimal("0.00") and exit_execs:
            weighted_exit = sum(Decimal(str(e.volume or 0)) * Decimal(str(e.price or 0)) for e in exit_execs)
            avg_exit_price = weighted_exit / total_exit_vol
        else:
            avg_exit_price = self.exit_price or avg_entry_price

        if remaining_vol == Decimal("0.00") and total_exit_vol > Decimal("0.00"):
            new_status = TradeStatus.CLOSED
        elif total_exit_vol > Decimal("0.00") and remaining_vol > Decimal("0.00"):
            new_status = TradeStatus.PARTIALLY_CLOSED
        else:
            new_status = TradeStatus.OPEN

        earliest_time = executions[0].executed_at
        latest_exit_time = exit_execs[-1].executed_at if exit_execs else None

        self.initial_volume = total_entry_vol
        self.closed_volume = total_exit_vol
        self.remaining_volume = remaining_vol
        self.lot_size = total_entry_vol if total_entry_vol > Decimal("0.00") else (self.lot_size or Decimal("0.00"))
        self.entry_price = round(avg_entry_price, 5)
        self.exit_price = round(avg_exit_price, 5)
        self.profit_loss = round(total_pnl, 2)
        self.status = new_status
        if not self.opened_at or earliest_time < self.opened_at:
            self.opened_at = earliest_time
            self.date = earliest_time.date()
        if new_status == TradeStatus.CLOSED:
            self.closed_at = latest_exit_time
        else:
            self.closed_at = None

        if save:
            self.save(update_fields=[
                "initial_volume",
                "closed_volume",
                "remaining_volume",
                "lot_size",
                "entry_price",
                "exit_price",
                "profit_loss",
                "status",
                "opened_at",
                "closed_at",
                "date",
            ])

    def save(self, *args, **kwargs):
        if not self.strategy_id and self.user_id:
            default_strategy = Strategy.objects.filter(user_id=self.user_id).order_by(
                "created_at", "id"
            ).first()
            if default_strategy:
                self.strategy = default_strategy

        super().save(*args, **kwargs)

    def __str__(self):
        account = f" - {self.account_number}" if self.account_number else ""
        return f"{self.user.username}{account} - {self.instrument} - {self.date} - {self.direction}"

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "account", "unique_id"],
                condition=models.Q(unique_id__isnull=False),
                name="unique_trade_per_user_account",
            )
        ]


class ExecutionType(models.TextChoices):
    ENTRY = "ENTRY", "Entry"
    INCREASE = "INCREASE", "Position Increase"
    PARTIAL_CLOSE = "PARTIAL_CLOSE", "Partial Close"
    FINAL_CLOSE = "FINAL_CLOSE", "Final Close"
    CLOSE = "CLOSE", "Close"
    REVERSAL = "REVERSAL", "Reversal"
    OTHER = "OTHER", "Other"


class TradeExecution(models.Model):
    ExecutionType = ExecutionType

    trade = models.ForeignKey(
        Trade,
        on_delete=models.CASCADE,
        related_name="executions",
    )
    account = models.ForeignKey(
        TradingAccount,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="executions",
    )
    deal_id = models.CharField(max_length=100, blank=True, null=True, db_index=True)
    order_id = models.CharField(max_length=100, blank=True, null=True)
    position_id = models.CharField(max_length=100, blank=True, null=True, db_index=True)
    execution_type = models.CharField(
        max_length=20,
        choices=ExecutionType.choices,
        default=ExecutionType.ENTRY,
    )
    side = models.CharField(max_length=10)
    volume = models.DecimalField(max_digits=12, decimal_places=2)
    price = models.DecimalField(max_digits=12, decimal_places=5)
    pnl = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    commission = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    swap = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    fee = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    raw_event = models.JSONField(blank=True, null=True)
    executed_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["executed_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["trade", "deal_id"],
                condition=models.Q(deal_id__isnull=False),
                name="unique_deal_per_trade",
            )
        ]

    def __str__(self):
        return f"Trade #{self.trade_id} - Deal {self.deal_id or 'N/A'} - {self.execution_type} {self.volume}@{self.price}"


class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    starting_balance = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    avatar = models.ImageField(
        upload_to="avatars/",
        blank=True,
        null=True,
        default="avatars/default_avatar.png",
    )

    def __str__(self):
        return f"{self.user.username}'s Profile"


STRATEGY_OUTCOME_CHOICES = [
    ("win", "Win"),
    ("loss", "Loss"),
    ("neutral", "Neutral"),
]


class JournalEntry(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    trade = models.ForeignKey(Trade, on_delete=models.CASCADE, null=True, blank=True)
    date = models.DateField(auto_now_add=True)
    entry = models.TextField()
    emotion = models.CharField(max_length=100, blank=True, null=True)
    session = models.CharField(max_length=50, blank=True, null=True)
    chart_image = models.ImageField(upload_to="journal_images/", blank=True, null=True)
    auto_feedback = models.TextField(blank=True, null=True)
    counted = models.BooleanField(default=False)
    followed_strategy = models.BooleanField(default=False)
    strategy_outcome = models.CharField(
        max_length=10,
        choices=STRATEGY_OUTCOME_CHOICES,
        blank=True,
        null=True,
    )

    def __str__(self):
        return f"{self.user.username} - {self.trade} - {self.date}"



class TradeEvent(models.Model):

    user = models.ForeignKey(User, on_delete=models.CASCADE)

    event_id = models.CharField(max_length=100)

    account = models.ForeignKey(
        TradingAccount,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="events",
    )

    position_id = models.CharField(max_length=100, blank=True, null=True, db_index=True)
    deal_id = models.CharField(max_length=100, blank=True, null=True, db_index=True)
    order_id = models.CharField(max_length=100, blank=True, null=True)

    event = models.CharField(max_length=50)

    status = models.CharField(max_length=50)

    symbol = models.CharField(max_length=30)

    side = models.CharField(max_length=20)

    volume = models.DecimalField(max_digits=10, decimal_places=2)

    price = models.DecimalField(max_digits=12, decimal_places=5)

    profit = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=0
    )

    message = models.TextField(blank=True)

    raw_data = models.JSONField(blank=True, null=True)
    processed = models.BooleanField(default=False)
    processing_error = models.TextField(blank=True, null=True)

    event_time = models.DateTimeField()

    created_at = models.DateTimeField(auto_now_add=True)

    synced = models.BooleanField(default=True)

    @property
    def account_number(self):
        return self.account.account_number if self.account else ""

    class Meta:
        ordering = ["-event_time"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "account", "event_id"],
                name="unique_event_per_user_account",
            )
        ]



class TradeScreenshot(models.Model):

    SCREENSHOT_TYPES = [
        ("ENTRY", "Entry"),
        ("MANAGEMENT", "Management"),
        ("EXIT", "Exit"),
        ("CORRELATION", "Correlation"),
    ]

    journal_entry = models.ForeignKey(
        JournalEntry,
        on_delete=models.CASCADE,
        related_name="screenshots",
    )

    image = models.ImageField(
        upload_to="journal_screenshots/",
    )

    screenshot_type = models.CharField(
        max_length=20,
        choices=SCREENSHOT_TYPES,
    )

    caption = models.CharField(
        max_length=255,
        blank=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.get_screenshot_type_display()} - {self.journal_entry_id}"