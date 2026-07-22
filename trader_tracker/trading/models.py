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


class Trade(models.Model):
    unique_id = models.CharField(max_length=255, unique=True, null=True)
    strategy = models.ForeignKey(Strategy, on_delete=models.CASCADE, null=True, blank=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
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

    def save(self, *args, **kwargs):
        if not self.strategy_id and self.user_id:
            default_strategy = Strategy.objects.filter(user_id=self.user_id).order_by(
                "created_at", "id"
            ).first()
            if default_strategy:
                self.strategy = default_strategy

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.user.username} - {self.instrument} - {self.date} - {self.direction}"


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


from django.db import models
from django.contrib.auth.models import User


class TradeEvent(models.Model):

    user = models.ForeignKey(User, on_delete=models.CASCADE)

    event_id = models.CharField(max_length=100, unique=True)

    account = models.CharField(max_length=50)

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

    class Meta:
        ordering = ["-event_time"]



