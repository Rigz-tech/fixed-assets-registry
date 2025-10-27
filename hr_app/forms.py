# forms.py
from datetime import date

from django import forms
from django.utils.text import slugify

from .models import CoffeeGrowerProfile, JSONData


class CoffeeGrowerProfileForm(forms.ModelForm):
    class Meta:
        model = CoffeeGrowerProfile
        fields = [
            'given_name', 'surname', 'middle_name', 'gender', 'date_of_birth', 'farm_name', 
            'email', 'phone_number', 'profile_pic', 'farm_location', 'gps_coordinates', 
            'grower_status', 'village', 'coffee_block_type', 'coffee_ha', 'coffee_trees', 
            'coffee_type', 'parchment_yield_per_annum', 'certification_type', 
            'organic_certified', 'registration_number', 'renewal_date', 'farmer_signature', 
            'verified_by', 'position', 'date_of_verification', 'registration_date', 'expiry_date'
        ]

        widgets = {
            'given_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Given Name'}),
            'surname': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Surname'}),
            'middle_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Middle Name'}),
            'gender': forms.Select(attrs={'class': 'form-control'}),
            'date_of_birth': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'farm_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Farm Name'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Email'}),
            'phone_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Phone Number'}),
            'farm_location': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Farm Location'}),
            'gps_coordinates': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'GPS Coordinates'}),
            'grower_status': forms.Select(attrs={'class': 'form-control'}),
            'coffee_block_type': forms.Select(attrs={'class': 'form-control'}),
            'coffee_ha': forms.NumberInput(attrs={'class': 'form-control'}),
            'coffee_trees': forms.NumberInput(attrs={'class': 'form-control'}),
            'coffee_type': forms.Select(attrs={'class': 'form-control'}),
            'parchment_yield_per_annum': forms.NumberInput(attrs={'class': 'form-control'}),
            'certification_type': forms.Select(attrs={'class': 'form-control'}),
            'organic_certified': forms.Select(attrs={'class': 'form-control'}),
            'registration_number': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Registration Number'}),
            'renewal_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'farmer_signature': forms.ClearableFileInput(attrs={'class': 'form-control'}),
            'verified_by': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Verified By'}),
            'position': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Position'}),
            'date_of_verification': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'registration_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'expiry_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
        }

    def clean_date_of_birth(self):
        dob = self.cleaned_data.get('date_of_birth')
        if dob and dob > date.today():
            raise forms.ValidationError("Date of birth cannot be in the future.")
        return dob

    """
    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.name = f"{instance.given_name} {instance.middle_name} {instance.surname}".strip()
        instance.slug = slugify(f'{instance.id}-{instance.name}')
        
        if instance.date_of_birth:
            today = date.today()
            instance.age = today.year - instance.date_of_birth.year - (
                (today.month, today.day) < (instance.date_of_birth.month, instance.date_of_birth.day)
            )
        
        if commit:
            instance.save()
        return instance
"""

class JSONDataForm(forms.ModelForm):
    class Meta:
        model = JSONData
        fields = ['name', 'json_file']

