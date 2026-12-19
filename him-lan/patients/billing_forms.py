from decimal import Decimal

from django import forms

from .models import BillingCatalogItem, Invoice


class EncounterChargeForm(forms.Form):
    billing_item = forms.ModelChoiceField(
        queryset=BillingCatalogItem.objects.none(),
        widget=forms.Select(attrs={'class': 'form-select'}),
        label='Service or procedure',
    )
    quantity = forms.IntegerField(
        min_value=1, initial=1,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': 1, 'step': 1}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['billing_item'].queryset = BillingCatalogItem.objects.filter(
            is_active=True
        ).order_by('category', 'name')


class VoidChargeForm(forms.Form):
    reason = forms.CharField(
        max_length=500,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
    )


class InvoicePaymentForm(forms.Form):
    amount = forms.DecimalField(
        min_value=Decimal('0.01'), max_digits=10, decimal_places=2,
        widget=forms.NumberInput(attrs={
            'class': 'form-control', 'min': '0.01', 'step': '0.01',
        }),
    )
    payment_method = forms.ChoiceField(
        choices=Invoice.PAYMENT_METHOD_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    reference = forms.CharField(
        max_length=100, required=False,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
        help_text='Optional receipt, cheque or insurer reference. Do not enter card numbers or PINs.',
    )