from django import forms

from .models import Tag, Trade, UserProfile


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
