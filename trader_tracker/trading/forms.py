from django import forms

from .models import JournalEntry, STRATEGY_OUTCOME_CHOICES, Tag, Trade, UserProfile


class TradeForm(forms.ModelForm):
    file = forms.FileField(required=False, label="Trade History File (HTML)")
    tags = forms.ModelMultipleChoiceField(
        queryset=Tag.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple(),
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None:
            self.fields['tags'].queryset = Tag.objects.filter(user=user)

    class Meta:
        model = Trade
        fields = ['file', 'notes', 'tags', 'followed_strategy', 'strategy_outcome']


class StartingBalanceForm(forms.ModelForm):
    starting_balance = forms.DecimalField(required=False)

    class Meta:
        model = UserProfile
        fields = ['starting_balance']
        widgets = {
            'starting_balance': forms.NumberInput(attrs={
                'class': 'border rounded px-2 py-1 w-full',
                'placeholder': 'Starting balance',
            })
        }


class JournalEntryForm(forms.ModelForm):
    followed_strategy = forms.BooleanField(
        required=False,
        label="Followed Strategy",
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )

    strategy_outcome = forms.ChoiceField(
        choices=STRATEGY_OUTCOME_CHOICES,
        required=False,
        label="Strategy Outcome",
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    class Meta:
        model = JournalEntry
        fields = [
            'trade', 'entry', 'emotion', 'session', 'chart_image',
            'followed_strategy', 'strategy_outcome',
        ]
        widgets = {
            'entry': forms.Textarea(attrs={'rows': 4, 'class': 'form-control'}),
            'emotion': forms.TextInput(attrs={
                'placeholder': 'e.g., confident, anxious',
                'class': 'form-control',
            }),
            'session': forms.TextInput(attrs={
                'placeholder': 'e.g., NY, London',
                'class': 'form-control',
            }),
            'trade': forms.Select(attrs={'class': 'form-select'}),
            'chart_image': forms.ClearableFileInput(attrs={'class': 'form-control'}),
        }
