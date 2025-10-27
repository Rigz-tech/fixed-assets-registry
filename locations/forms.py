from django import forms
from django.urls import reverse_lazy

from .models import District, LLGWard, Province, Village


class ProvinceForm(forms.ModelForm):
    class Meta:
        model = Province
        fields = ['name', 'code']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'code': forms.TextInput(attrs={'class': 'form-control'}),
        }


class DistrictForm(forms.ModelForm):
    class Meta:
        model = District
        fields = ['province', 'name', 'code']
        widgets = {
            'province': forms.Select(attrs={'class': 'form-select'}),
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'code': forms.TextInput(attrs={'class': 'form-control'}),
        }


class LLGWardForm(forms.ModelForm):
    class Meta:
        model = LLGWard
        fields = ['district', 'name', 'code']
        widgets = {
            'district': forms.Select(attrs={
                'class': 'form-select',
                # Example: add htmx or JS attributes here if you want dynamic filtering
                # 'hx-get': reverse_lazy('locations:ajax_load_districts'),
                # 'hx-target': '#id_district',
                # 'hx-trigger': 'change',
            }),
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'code': forms.TextInput(attrs={'class': 'form-control'}),
        }

    def clean(self):
        cleaned_data = super().clean()
        district = cleaned_data.get('district')
        # Additional validation can be added here if needed
        return cleaned_data


class VillageForm(forms.ModelForm):
    class Meta:
        model = Village
        fields = ['llg_ward', 'name', 'code', 'latitude', 'longitude']
        widgets = {
            'llg_ward': forms.Select(attrs={'class': 'form-select'}),
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'code': forms.TextInput(attrs={'class': 'form-control'}),
            'latitude': forms.NumberInput(attrs={'class': 'form-control', 'step': 'any'}),
            'longitude': forms.NumberInput(attrs={'class': 'form-control', 'step': 'any'}),
        }

    def clean(self):
        cleaned_data = super().clean()
        # Optional: Add validation for latitude/longitude ranges if desired
        return cleaned_data
