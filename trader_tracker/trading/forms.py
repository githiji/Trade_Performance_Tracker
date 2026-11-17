from django import forms
from django.db.models import Q

from .models import JournalEntry, STRATEGY_OUTCOME_CHOICES, Strategy, Tag, Trade, TradingAccount, UserProfile, TradeScreenshot


INPUT_CLASS = (
    "w-full rounded-2xl border border-slate-300 bg-white px-4 py-3 "
    "text-slate-900 shadow-sm focus:border-cyan-500 focus:outline-none "
    "focus:ring-2 focus:ring-cyan-200 dark:border-slate-700 dark:bg-slate-800 "
    "dark:text-slate-100 dark:placeholder:text-slate-500 dark:focus:border-cyan-400 "
    "dark:focus:ring-cyan-400/20"
)


class TradingAccountForm(forms.ModelForm):
    class Meta:
        model = TradingAccount
        fields = [
            "nickname",
            "account_number",
            "account_type",
            "status",
            "broker",
            "server",
            "currency",
            "leverage",
            "initial_balance",
            "started_at",
        ]
        widgets = {
            "nickname": forms.TextInput(attrs={"class": INPUT_CLASS, "placeholder": "e.g. FTMO 100K / E8 Swing"}),
            "account_number": forms.TextInput(attrs={"class": INPUT_CLASS, "placeholder": "e.g. 1514016661"}),
            "account_type": forms.Select(attrs={"class": INPUT_CLASS}),
            "status": forms.Select(attrs={"class": INPUT_CLASS}),
            "broker": forms.TextInput(attrs={"class": INPUT_CLASS, "placeholder": "e.g. FTMO / IC Markets"}),
            "server": forms.TextInput(attrs={"class": INPUT_CLASS, "placeholder": "e.g. FTMO-Demo"}),
            "currency": forms.TextInput(attrs={"class": INPUT_CLASS, "placeholder": "USD"}),
            "leverage": forms.NumberInput(attrs={"class": INPUT_CLASS, "step": "1"}),
            "initial_balance": forms.NumberInput(attrs={"class": INPUT_CLASS, "step": "0.01"}),
            "started_at": forms.DateTimeInput(attrs={"type": "datetime-local", "class": INPUT_CLASS}),
        }

    def __init__(self, *args, user=None, **kwargs):
        self.user = user or (kwargs.get("instance").user if kwargs.get("instance") else None)
        super().__init__(*args, **kwargs)

    def clean_account_number(self):
        account_number = self.cleaned_data.get("account_number", "").strip()
        if self.user:
            qs = TradingAccount.objects.filter(user=self.user, account_number=account_number)
            if self.instance and self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError("You already have an account with this account number.")
        return account_number

    def clean_currency(self):
        return (self.cleaned_data.get("currency") or "USD").strip().upper()


class TradeForm(forms.ModelForm):
    file = forms.FileField(required=False, label="Trade History File (MT4 or MT5 HTML)")
    account = forms.ModelChoiceField(
        queryset=TradingAccount.objects.none(),
        required=False,
        label="Trading Account",
        widget=forms.Select(attrs={"class": INPUT_CLASS}),
    )
    strategy = forms.ModelChoiceField(
        queryset=Strategy.objects.none(),
        required=False,
        label="Strategy Followed",
        empty_label="Select strategy (optional)",
        widget=forms.Select(attrs={"class": INPUT_CLASS}),
    )
    tags = forms.ModelMultipleChoiceField(
        queryset=Tag.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple(),
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None:
            self.fields["tags"].queryset = Tag.objects.filter(user=user)
            # ONLY ACTIVE accounts appear for new trade selection
            self.fields["account"].queryset = TradingAccount.objects.filter(
                user=user, status=TradingAccount.AccountStatus.ACTIVE
            ).order_by("account_number")
            self.fields["strategy"].queryset = Strategy.objects.filter(user=user).order_by("name")
        else:
            self.fields["tags"].queryset = Tag.objects.none()
            self.fields["account"].queryset = TradingAccount.objects.none()
            self.fields["strategy"].queryset = Strategy.objects.none()

    class Meta:
        model = Trade
        fields = ["account", "file", "notes", "tags", "strategy", "followed_strategy", "strategy_outcome"]
        widgets = {
            "file": forms.FileInput(attrs={"class": INPUT_CLASS, "accept": ".html,.htm"}),
            "notes": forms.Textarea(attrs={"rows": 3, "class": INPUT_CLASS}),
            "strategy": forms.Select(attrs={"class": INPUT_CLASS}),
            "followed_strategy": forms.CheckboxInput(
                attrs={"class": "h-5 w-5 rounded border-slate-300 text-cyan-600 focus:ring-cyan-500"}
            ),
            "strategy_outcome": forms.Select(attrs={"class": INPUT_CLASS}),
        }


class EditTradeForm(forms.ModelForm):
    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        user = user or getattr(self.instance, "user", None)
        if user is not None:
            self.fields["tags"].queryset = Tag.objects.filter(user=user)
            self.fields["strategy"].queryset = Strategy.objects.filter(user=user).order_by("name")
            self.fields["strategy"].empty_label = "Select strategy (optional)"
            # Active accounts plus current historical account if archived/breached
            if self.instance and self.instance.pk and self.instance.account_id:
                qs = TradingAccount.objects.filter(user=user).filter(
                    Q(status=TradingAccount.AccountStatus.ACTIVE) | Q(id=self.instance.account_id)
                )
            else:
                qs = TradingAccount.objects.filter(user=user, status=TradingAccount.AccountStatus.ACTIVE)
            self.fields["account"].queryset = qs.order_by("account_number")

    class Meta:
        model = Trade
        fields = [
            "account",
            "date",
            "instrument",
            "direction",
            "entry_price",
            "exit_price",
            "lot_size",
            "profit_loss",
            "notes",
            "tags",
            "strategy",
            "followed_strategy",
            "strategy_outcome",
        ]
        widgets = {
            "account": forms.Select(attrs={"class": INPUT_CLASS}),
            "date": forms.DateInput(attrs={"type": "date", "class": INPUT_CLASS}),
            "instrument": forms.TextInput(attrs={"class": INPUT_CLASS}),
            "direction": forms.Select(attrs={"class": INPUT_CLASS}),
            "entry_price": forms.NumberInput(attrs={"class": INPUT_CLASS, "step": "0.01"}),
            "exit_price": forms.NumberInput(attrs={"class": INPUT_CLASS, "step": "0.01"}),
            "lot_size": forms.NumberInput(attrs={"class": INPUT_CLASS, "step": "0.01"}),
            "profit_loss": forms.NumberInput(attrs={"class": INPUT_CLASS, "step": "0.01"}),
            "notes": forms.Textarea(attrs={"rows": 3, "class": INPUT_CLASS}),
            "tags": forms.CheckboxSelectMultiple(),
            "strategy": forms.Select(attrs={"class": INPUT_CLASS}),
            "followed_strategy": forms.CheckboxInput(
                attrs={"class": "h-5 w-5 rounded border-slate-300 text-cyan-600 focus:ring-cyan-500"}
            ),
            "strategy_outcome": forms.Select(attrs={"class": INPUT_CLASS}),
        }


class StartingBalanceForm(forms.ModelForm):
    starting_balance = forms.DecimalField(required=False)

    class Meta:
        model = UserProfile
        fields = ["starting_balance"]
        widgets = {
            "starting_balance": forms.NumberInput(
                attrs={"class": INPUT_CLASS, "placeholder": "Starting balance"}
            )
        }


class JournalEntryForm(forms.ModelForm):

    strategy = forms.ModelChoiceField(
        queryset=Strategy.objects.none(),
        required=False,
        label="Strategy Followed",
        empty_label="Select strategy (optional)",
        widget=forms.Select(attrs={"class": INPUT_CLASS}),
    )

    followed_strategy = forms.BooleanField(
        required=False,
        label="Followed Strategy",
        widget=forms.CheckboxInput(
            attrs={
                "class": "h-5 w-5 rounded border-slate-300 text-cyan-600 focus:ring-cyan-500"
            }
        ),
    )

    strategy_outcome = forms.ChoiceField(
        choices=STRATEGY_OUTCOME_CHOICES,
        required=False,
        label="Strategy Outcome",
        widget=forms.Select(
            attrs={"class": INPUT_CLASS}
        ),
    )

    # ---------------------------------------------------------
    # Trade screenshots
    # ---------------------------------------------------------

    entry_screenshot = forms.ImageField(
        required=False,
        label="Entry Screenshot",
        widget=forms.ClearableFileInput(
            attrs={"class": INPUT_CLASS}
        ),
    )

    management_screenshot = forms.ImageField(
        required=False,
        label="Management Screenshot",
        widget=forms.ClearableFileInput(
            attrs={"class": INPUT_CLASS}
        ),
    )

    exit_screenshot = forms.ImageField(
        required=False,
        label="Exit Screenshot",
        widget=forms.ClearableFileInput(
            attrs={"class": INPUT_CLASS}
        ),
    )

    correlation_screenshot = forms.ImageField(
        required=False,
        label="Correlation / SMT Screenshot",
        widget=forms.ClearableFileInput(
            attrs={"class": INPUT_CLASS}
        ),
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        user = user or (self.instance.user if self.instance and self.instance.pk else None)
        if user:
            self.fields["strategy"].queryset = Strategy.objects.filter(user=user).order_by("name")
        elif self.instance and self.instance.trade and self.instance.trade.user:
            self.fields["strategy"].queryset = Strategy.objects.filter(user=self.instance.trade.user).order_by("name")
        else:
            self.fields["strategy"].queryset = Strategy.objects.none()

        if self.instance and self.instance.trade and self.instance.trade.strategy_id:
            self.fields["strategy"].initial = self.instance.trade.strategy_id

    class Meta:
        model = JournalEntry

        fields = [
            "trade",
            "entry",
            "emotion",
            "session",
            "chart_image",
            "followed_strategy",
            "strategy_outcome",
        ]

        widgets = {
            "entry": forms.Textarea(
                attrs={
                    "rows": 4,
                    "class": INPUT_CLASS,
                }
            ),

            "emotion": forms.TextInput(
                attrs={
                    "placeholder": "e.g., confident, anxious",
                    "class": INPUT_CLASS,
                }
            ),

            "session": forms.TextInput(
                attrs={
                    "placeholder": "e.g., NY, London",
                    "class": INPUT_CLASS,
                }
            ),

            "trade": forms.Select(
                attrs={
                    "class": INPUT_CLASS,
                }
            ),

            "chart_image": forms.ClearableFileInput(
                attrs={
                    "class": INPUT_CLASS,
                }
            ),
        }


    