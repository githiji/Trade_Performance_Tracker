from django import forms

from .models import JournalEntry, STRATEGY_OUTCOME_CHOICES, Tag, Trade, TradingAccount, UserProfile


INPUT_CLASS = (
    "w-full rounded-2xl border border-slate-300 bg-white px-4 py-3 "
    "text-slate-900 shadow-sm focus:border-cyan-500 focus:outline-none "
    "focus:ring-2 focus:ring-cyan-200"
)


class TradingAccountForm(forms.ModelForm):
    class Meta:
        model = TradingAccount
        fields = [
            "account_number",
            "nickname",
            "broker",
            "server",
            "currency",
            "leverage",
            "initial_balance",
            "is_active",
        ]
        widgets = {
            "account_number": forms.TextInput(attrs={"class": INPUT_CLASS, "placeholder": "e.g. 1514016661"}),
            "nickname": forms.TextInput(attrs={"class": INPUT_CLASS, "placeholder": "e.g. FTMO / E8 / Personal"}),
            "broker": forms.TextInput(attrs={"class": INPUT_CLASS, "placeholder": "e.g. FTMO / IC Markets"}),
            "server": forms.TextInput(attrs={"class": INPUT_CLASS, "placeholder": "e.g. FTMO-Demo"}),
            "currency": forms.TextInput(attrs={"class": INPUT_CLASS, "placeholder": "USD"}),
            "leverage": forms.NumberInput(attrs={"class": INPUT_CLASS, "step": "1"}),
            "initial_balance": forms.NumberInput(attrs={"class": INPUT_CLASS, "step": "0.01"}),
            "is_active": forms.CheckboxInput(attrs={"class": "h-5 w-5 rounded border-slate-300 text-cyan-600 focus:ring-cyan-500"}),
        }


class TradeForm(forms.ModelForm):
    file = forms.FileField(required=False, label="Trade History File (MT4 or MT5 HTML)")
    account = forms.ModelChoiceField(
        queryset=TradingAccount.objects.none(),
        required=False,
        label="Trading Account",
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
            self.fields["account"].queryset = TradingAccount.objects.filter(user=user)
        else:
            self.fields["tags"].queryset = Tag.objects.none()
            self.fields["account"].queryset = TradingAccount.objects.none()

    class Meta:
        model = Trade
        fields = ["account", "file", "notes", "tags", "followed_strategy", "strategy_outcome"]
        widgets = {
            "file": forms.FileInput(attrs={"class": INPUT_CLASS, "accept": ".html,.htm"}),
            "notes": forms.Textarea(attrs={"rows": 3, "class": INPUT_CLASS}),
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
            self.fields["account"].queryset = TradingAccount.objects.filter(user=user)
            self.fields["tags"].queryset = Tag.objects.filter(user=user)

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
    followed_strategy = forms.BooleanField(
        required=False,
        label="Followed Strategy",
        widget=forms.CheckboxInput(
            attrs={"class": "h-5 w-5 rounded border-slate-300 text-cyan-600 focus:ring-cyan-500"}
        ),
    )
    strategy_outcome = forms.ChoiceField(
        choices=STRATEGY_OUTCOME_CHOICES,
        required=False,
        label="Strategy Outcome",
        widget=forms.Select(attrs={"class": INPUT_CLASS}),
    )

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
            "entry": forms.Textarea(attrs={"rows": 4, "class": INPUT_CLASS}),
            "emotion": forms.TextInput(
                attrs={"placeholder": "e.g., confident, anxious", "class": INPUT_CLASS}
            ),
            "session": forms.TextInput(attrs={"placeholder": "e.g., NY, London", "class": INPUT_CLASS}),
            "trade": forms.Select(attrs={"class": INPUT_CLASS}),
            "chart_image": forms.ClearableFileInput(attrs={"class": INPUT_CLASS}),
        }
