from django import forms

from .models import ICUFlowSheetEntry


class ICUFlowSheetForm(forms.ModelForm):
    class Meta:
        model = ICUFlowSheetEntry
        fields = ("parameter", "numeric_value", "text_value", "unit", "note")
        widgets = {
            "parameter": forms.Select(attrs={"class": "form-select"}),
            "numeric_value": forms.NumberInput(attrs={"class": "form-control", "step": "0.001"}),
            "text_value": forms.TextInput(attrs={"class": "form-control"}),
            "unit": forms.TextInput(attrs={"class": "form-control"}),
            "note": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        }
