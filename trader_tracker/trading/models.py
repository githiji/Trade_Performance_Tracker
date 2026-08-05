from django.contrib.auth.models import User
from django.db import models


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


class TradingAccount(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="trading_accounts")
    account_number = models.CharField(max_length=50)
    broker = models.CharField(max_length=100, blank=True)
    server = models.CharField(max_length=100, blank=True)
    nickname = models.CharField(max_length=100, blank=True)
    currency = models.CharField(max_length=10, blank=True)
    leverage = models.DecimalField(max_digits=8, decimal_places=2, default=1)
    initial_balance = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "account_number"],
                name="unique_account_number_per_user",
            )
        ]
        ordering = ["account_number"]

    def __str__(self):
        return self.nickname or f"Account {self.account_number}"


class Trade(models.Model):
    unique_id = models.CharField(max_length=255, null=True, blank=True)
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
    entry_price = models.DecimalField(max_digits=10, decimal_places=2)
    exit_price = models.DecimalField(max_digits=10, decimal_places=2)
    lot_size = models.DecimalField(max_digits=10, decimal_places=2)
    profit_loss = models.DecimalField(max_digits=10, decimal_places=2)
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


