import logging
import re

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import (
    AuthenticationForm,
    UserChangeForm,
    UserCreationForm,
)
from django.core.exceptions import ValidationError
from django.core.validators import (
    EmailValidator,
    MaxValueValidator,
    MinValueValidator,
    RegexValidator,
)
from django.urls import reverse_lazy
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from phonenumber_field.formfields import PhoneNumberField
from phonenumber_field.widgets import PhoneNumberPrefixWidget

from .models import (
    AuditLog,
    Certification,
    CoffeeContract,
    CoffeeExport,
    CoffeeGrade,
    CoffeeVariety,
    Contract,
    ContractAmendment,
    ContractCertification,
    ContractID,
    Country,
    CustomUser,
    DocumentAttachment,
    EconomicalAspect,
    Exporter,
    ExporterCertification,
    Levy,
    Payment,
    QcVerifiedContract,
    QualityControl,
    Shipment,
    ShipmentMode,
    WorldMajorRegion,
    WorldSubRegion,
)

logger = logging.getLogger(__name__)

# CustomUser model is defined in models.py
FORM_INPUT = 'form-control'
FORM_INPUT_INVALID = 'form-control is-invalid'
FORM_SELECT = 'form-select'
FORM_SELECT_INVALID = 'form-select is-invalid'

class BaseFormMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name, field in self.fields.items():
            # Add form-control class to all widgets except checkboxes and radios
            if not isinstance(field.widget, (forms.CheckboxInput, forms.RadioSelect)):
                if isinstance(field.widget, forms.Select):
                    field.widget.attrs.update({
                        'class': FORM_SELECT
                    })
                else:
                    field.widget.attrs.update({
                        'class': FORM_INPUT
                    })
            
            # Add required attribute and asterisk to label if field is required
            if field.required:
                field.widget.attrs['required'] = 'required'
                field.label = f'{field.label} *'
            
            # Add placeholder if not already set
            if 'placeholder' not in field.widget.attrs:
                field.widget.attrs['placeholder'] = field.label

            # Mark fields with errors
            if field_name in self.errors:
                if isinstance(field.widget, forms.Select):
                    field.widget.attrs['class'] = FORM_SELECT_INVALID
                else:
                    field.widget.attrs['class'] = FORM_INPUT_INVALID


class UserAccountCreationForm(BaseFormMixin, UserCreationForm):
    password1 = forms.CharField(
        label=_("Password"),
        strip=False,
        widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}),
        help_text=_("Your password must contain at least 8 characters.")
    )
    password2 = forms.CharField(
        label=_("Password confirmation"),
        widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}),
        strip=False,
        help_text=_("Enter the same password as before, for verification.")
    )
    
    class Meta:
        model = CustomUser
        fields = ('username', 'email', 'first_name', 'last_name', 'gender', 'date_of_birth', 'phone_number')
        widgets = {
            'date_of_birth': forms.DateInput(attrs={'type': 'date'}),
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial['user_type'] = CustomUser.UserType.SUBSCRIBER
    
    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('date_of_birth') and cleaned_data['date_of_birth'] > timezone.now().date():
            self.add_error('date_of_birth', "Date of birth cannot be in the future")
        return cleaned_data
    
    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])
        if commit:
            user.save()
            user.generate_qr_code()
        return user


class CustomUserCreationForm(BaseFormMixin, UserCreationForm):
    password1 = forms.CharField(
        label=_("Password"),
        strip=False,
        widget=forms.PasswordInput(attrs={
            'autocomplete': 'new-password',
            'class': FORM_INPUT,
            'placeholder': _('Enter password')
        }),
        help_text=_("Your password must contain at least 8 characters.")
    )
    password2 = forms.CharField(
        label=_("Password confirmation"),
        widget=forms.PasswordInput(attrs={
            'autocomplete': 'new-password',
            'class': FORM_INPUT,
            'placeholder': _('Confirm password')
        }),
        strip=False,
        help_text=_("Enter the same password as before, for verification.")
    )
    
    class Meta:
        model = CustomUser
        fields = [
            'username', 'email', 'first_name', 'last_name', 'user_type',
            'gender', 'date_of_birth', 'phone_number', 'avatar', 'is_verified',
            'password1', 'password2'  # Explicitly include password fields
        ]
        widgets = {
            'date_of_birth': forms.DateInput(attrs={
                'type': 'date',
                'class': FORM_INPUT
            }),
            'is_verified': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'user_type': forms.Select(attrs={'class': FORM_SELECT}),
            'gender': forms.Select(attrs={'class': FORM_SELECT}),
        }

    def __init__(self, *args, **kwargs):
        self.request = kwargs.pop('request', None)
        super().__init__(*args, **kwargs)
        
        # Ensure email label is preserved
        self.fields['email'].label = _('Email')
        
        # Apply BaseFormMixin styling
        for field_name, field in self.fields.items():
            if not isinstance(field.widget, (forms.CheckboxInput, forms.RadioSelect)):
                if isinstance(field.widget, forms.Select):
                    field.widget.attrs['class'] = FORM_SELECT
                else:
                    field.widget.attrs['class'] = FORM_INPUT
            
            if field.required and field.label:
                field.label = f'{field.label} *'
            
            if 'placeholder' not in field.widget.attrs and field.label:
                field.widget.attrs['placeholder'] = field.label

    def save(self, commit=True):
        try:
            user = super().save(commit=False)
            user.set_password(self.cleaned_data["password1"])
            
            if commit:
                user.save()
                # Generate QR code after successful save
                try:
                    if not user.qr_code:
                        user.generate_qr_code()
                        user.save(update_fields=['qr_code'])
                except Exception as e:
                    logger.error(f"QR generation failed but user was created: {str(e)}")
            
            return user
        except Exception as e:
            logger.error(f"Error saving user: {str(e)}")
            raise ValidationError(_("Error saving user. Please check the data and try again."))
    

class CustomUserChangeForm(BaseFormMixin, UserChangeForm):
    phone_number = forms.CharField(
        max_length=20,
        required=False,
        help_text=_("Format: +1234567890")
    )

    class Meta(UserChangeForm.Meta):
        model = CustomUser
        fields = [
            'username', 'email', 'first_name', 'last_name', 'user_type',
            'gender', 'date_of_birth', 'phone_number', 'avatar', 'is_verified',
            'is_active', 'is_staff', 'is_superuser'
        ]
        widgets = {
            'date_of_birth': forms.DateInput(attrs={'type': 'date'}),
            'is_verified': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'is_staff': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'is_superuser': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def clean_phone_number(self):
        phone = self.cleaned_data.get('phone_number')
        if phone and not re.match(r'^\+?\d{7,20}$', phone):
            raise ValidationError(_("Enter a valid phone number (digits, may start with '+')."))
        return phone


class CustomUserUpdateForm(CustomUserChangeForm):
    password = None  # Exclude password field


class ProfileUpdateForm(BaseFormMixin, forms.ModelForm):
    """Form for users to update their own profile information."""
    class Meta:
        model = CustomUser
        fields = ['first_name', 'last_name', 'email', 'phone_number', 'avatar', 'gender', 'date_of_birth']
        widgets = {
            'date_of_birth': forms.DateInput(attrs={'type': 'date', 'class': FORM_INPUT}),
            'gender': forms.Select(attrs={'class': FORM_SELECT}),
            'avatar': forms.FileInput(attrs={'class': f'{FORM_INPUT}-file', 'accept': 'image/*'}),
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        # Make email field read-only if user is not admin
        if not self.user or not self.user.is_superuser:
            self.fields['email'].disabled = True

    def clean_email(self):
        email = self.cleaned_data.get('email')
        if email:
            qs = CustomUser.objects.filter(email__iexact=email).exclude(pk=self.instance.pk)
            if qs.exists():
                raise ValidationError(_("This email is already in use by another user."))
        return email

    def clean_phone_number(self):
        phone = self.cleaned_data.get('phone_number')
        if phone and not re.match(r'^\+?\d{7,20}$', phone):
            raise ValidationError(_("Enter a valid phone number (digits, may start with '+')."))
        return phone

    def clean_date_of_birth(self):
        dob = self.cleaned_data.get('date_of_birth')
        if dob and dob > timezone.now().date():
            raise ValidationError(_("Date of birth cannot be in the future."))
        return dob


class CustomLoginForm(BaseFormMixin, AuthenticationForm):
    remember_me = forms.BooleanField(
        required=False,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        initial=True
    )


class ExporterForm(BaseFormMixin, forms.ModelForm):
    class Meta:
        model = Exporter
        fields = [
            'user', 'exporter_name', 'avatar', 'address', 'contact_person',
            'license_no', 'id_number', 'exporter_email', 'exporter_status'
        ]
        widgets = {
            'address': forms.Textarea(attrs={'rows': 3}),
            'user': forms.Select(attrs={'class': 'select2'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Only allow Admin and HOD users to be selected
        if 'user' in self.fields:
            self.fields['user'].queryset = CustomUser.objects.filter(
                user_type__in=[CustomUser.UserType.ADMIN, CustomUser.UserType.HOD]
            )

    def clean(self):
        cleaned_data = super().clean()
        exporter_email = cleaned_data.get('exporter_email')
        license_no = cleaned_data.get('license_no')

        # Ensure exporter email is unique if provided
        if exporter_email:
            qs = Exporter.objects.filter(exporter_email__iexact=exporter_email)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                self.add_error('exporter_email', _("This email is already registered to another exporter."))

        # Ensure license number is unique if provided
        if license_no:
            qs = Exporter.objects.filter(license_no=license_no)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                self.add_error('license_no', _("This license number is already registered."))

        return cleaned_data

    def save(self, commit=True):
        try:
            instance = super().save(commit=False)
            instance.full_clean()  # Triggers `clean()` method on model (user type validation)
            if commit:
                instance.save()
                self.save_m2m()
            return instance
        except ValidationError as ve:
            logger.error(f"Validation error while saving ExporterForm: {ve}")
            raise ve
        except Exception as e:
            logger.exception("Unexpected error saving ExporterForm")
            raise ValidationError(_("An unexpected error occurred while saving the exporter. Please try again."))
    
    def save_m2m(self):
        super().save_m2m()

class WorldMajorRegionForm(BaseFormMixin, forms.ModelForm):
    class Meta:
        model = WorldMajorRegion
        fields = ['major_region']
        
    def clean_major_region(self):
        major_region = self.cleaned_data.get('major_region')
        if WorldMajorRegion.objects.filter(major_region=major_region).exists():
            raise ValidationError(_("This major region already exists."))
        return major_region
    
    def save(self, commit=True):
        try:
            instance = super().save(commit=False)
            self.full_clean()  # Ensure validation runs
            
            if commit:
                instance.save()
                self.save_m2m()  # For any many-to-many relations
                
            return instance
        except Exception as e:
            logger.error(f"Error saving major region: {str(e)}")
            raise ValidationError(_("Error saving major region. Please check the data and try again."))

class WorldSubRegionForm(BaseFormMixin, forms.ModelForm):
    class Meta:
        model = WorldSubRegion
        fields = ['region_name', 'code', 'major_region']
        widgets = {
            'code': forms.TextInput(attrs={'oninput': 'this.value = this.value.toUpperCase()'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['code'].help_text = _("2-5 character uppercase code (e.g., CAF, SEA)")
        self.fields['region_name'].help_text = _("Standardized sub-region classification")

    def clean_code(self):
        code = self.cleaned_data.get('code', '').strip().upper()
        if len(code) < 2 or len(code) > 5:
            raise ValidationError(_("Code must be between 2-5 characters"))
        return code

    def clean(self):
        cleaned_data = super().clean()
        if self.instance.pk:  # Skip for new instances
            return cleaned_data
            
        region_name = cleaned_data.get('region_name')
        major_region = cleaned_data.get('major_region')
        
        if region_name and major_region and WorldSubRegion.objects.filter(
            region_name=region_name,
            major_region=major_region
        ).exists():
            raise ValidationError(_("This sub-region already exists for the selected major region"))
        
        return cleaned_data
    
    def save(self, commit=True):
        try:
            instance = super().save(commit=False)
            self.full_clean()  # Ensure validation runs
            
            if commit:
                instance.save()
                self.save_m2m()  # For any many-to-many relations
                
            return instance
        except Exception as e:
            logger.error(f"Error saving sub-region: {str(e)}")
            raise ValidationError(_("Error saving sub-region. Please check the data and try again."))

class CountryForm(BaseFormMixin, forms.ModelForm):
    class Meta:
        model = Country
        fields = ['country_name', 'iso_code', 'member_status', 'sub_region', 'country_flag']
        widgets = {
            'iso_code': forms.TextInput(attrs={'oninput': 'this.value = this.value.toUpperCase()'}),
            'country_flag': forms.FileInput(attrs={'accept': 'image/*'}),
        }

    def clean_iso_code(self):
        iso_code = self.cleaned_data.get('iso_code', '').strip().upper()
        if iso_code and len(iso_code) not in (2, 3):
            raise ValidationError(_("ISO code must be 2 or 3 characters"))
        return iso_code or None

    def clean_country_name(self):
        country_name = self.cleaned_data.get('country_name', '').strip()
        if not country_name:
            raise ValidationError(_("Country name is required"))
        if Country.objects.filter(country_name__iexact=country_name).exists():
            raise ValidationError(_("A country with this name already exists"))
        return country_name
    
    def save(self, commit=True):
        try:
            instance = super().save(commit=False)
            self.full_clean()  # Ensure validation runs
            
            if commit:
                instance.save()
                self.save_m2m()  # For any many-to-many relations
                
            return instance
        except Exception as e:
            logger.error(f"Error saving country: {str(e)}")
            raise ValidationError(_("Error saving country. Please check the data and try again."))


class CoffeeVarietyForm(forms.ModelForm):
    class Meta:
        model = CoffeeVariety
        fields = ['name', 'description']
        widgets = {
            'name': forms.TextInput(attrs={'class': FORM_INPUT}),
            'description': forms.Textarea(attrs={'class': FORM_INPUT, 'rows': 3}),
        }

class CoffeeGradeForm(forms.ModelForm):
    class Meta:
        model = CoffeeGrade
        fields = ['name']
        widgets = {
            'name': forms.TextInput(attrs={'class': FORM_INPUT}),
        }

class ShipmentModeForm(forms.ModelForm):
    class Meta:
        model = ShipmentMode
        fields = ['mode']
        widgets = {
            'mode': forms.TextInput(attrs={'class': FORM_INPUT}),
        }

class CertificationForm(forms.ModelForm):
    class Meta:
        model = Certification
        fields = ['name', 'description']
        widgets = {
            'name': forms.TextInput(attrs={'class': FORM_INPUT}),
            'description': forms.Textarea(attrs={'class': FORM_INPUT, 'rows': 3}),
        }

class ExporterCertificationForm(forms.ModelForm):
    class Meta:
        model = ExporterCertification
        fields = ['exporter', 'certification', 'issue_date', 'expiry_date', 'certificate_number']
        widgets = {
            'exporter': forms.Select(attrs={'class': FORM_INPUT}),
            'certification': forms.Select(attrs={'class': FORM_INPUT}),
            'issue_date': forms.DateInput(attrs={'class': FORM_INPUT, 'type': 'date'}),
            'expiry_date': forms.DateInput(attrs={'class': FORM_INPUT, 'type': 'date'}),
            'certificate_number': forms.TextInput(attrs={'class': FORM_INPUT}),
        }

class CoffeeContractForm(forms.ModelForm):
    class Meta:
        model = CoffeeContract
        exclude = ['created', 'modified', 'series_counter', 'contract_id', 'qr_code', 'year', 'month']
        widgets = {
            'contract_type': forms.Select(attrs={'class': FORM_INPUT}),
            'exporter': forms.Select(attrs={'class': FORM_INPUT}),
            'member_country': forms.Select(attrs={'class': FORM_INPUT}),
            'buyer': forms.TextInput(attrs={'class': FORM_INPUT}),
            'buyer_location': forms.TextInput(attrs={'class': FORM_INPUT}),
            'country_of_destination': forms.Select(attrs={'class': FORM_INPUT}),
            'coffee_grade': forms.Select(attrs={'class': FORM_INPUT}),
            'coffee_variety': forms.Select(attrs={'class': FORM_INPUT}),
            'packaging_mode': forms.Select(attrs={'class': FORM_INPUT}),
            'quantity_in_bags': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'total_kg_per_bag': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'diff_against_terminal': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'level_fixed': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'date_contract_fixed': forms.DateInput(attrs={'class': FORM_INPUT, 'type': 'date'}),
            'outright_purchase': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'exchange_rate': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'fob_price_pgk': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'shipment_mode': forms.Select(attrs={'class': FORM_INPUT}),
            'port_of_loading': forms.TextInput(attrs={'class': FORM_INPUT}),
            'port_of_destination': forms.TextInput(attrs={'class': FORM_INPUT}),
            'date_of_contract': forms.DateInput(attrs={'class': FORM_INPUT, 'type': 'date'}),
            'month_of_export': forms.DateInput(attrs={'class': FORM_INPUT, 'type': 'date'}),
            'estimated_shipment_date': forms.DateInput(attrs={'class': FORM_INPUT, 'type': 'date'}),
            'actual_shipment_date': forms.DateInput(attrs={'class': FORM_INPUT, 'type': 'date'}),
            'status': forms.Select(attrs={'class': FORM_INPUT}),
            'farmer': forms.TextInput(attrs={'class': FORM_INPUT}),
            'province': forms.TextInput(attrs={'class': FORM_INPUT}),
            'certificate_number': forms.TextInput(attrs={'class': FORM_INPUT}),
            'specialty_label': forms.TextInput(attrs={'class': FORM_INPUT}),
            'quality_check_date': forms.DateInput(attrs={'class': FORM_INPUT, 'type': 'date'}),
            'sampling_date': forms.DateInput(attrs={'class': FORM_INPUT, 'type': 'date'}),
            'testing_date': forms.DateInput(attrs={'class': FORM_INPUT, 'type': 'date'}),
            'processing_method': forms.Select(attrs={'class': FORM_INPUT}),
            'screen_size': forms.TextInput(attrs={'class': FORM_INPUT}),
            'moisture_content': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'fragrance_aroma': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'flavor': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'aftertaste': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'acidity': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'body': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'balance': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'uniformity': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'clean_cup': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'sweetness': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'overall': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'comments': forms.Textarea(attrs={'class': FORM_INPUT, 'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields['contract_id'] = forms.CharField(
                initial=self.instance.contract_id,
                disabled=True,
                widget=forms.TextInput(attrs={'class': FORM_INPUT})
            )

    def clean(self):
        cleaned_data = super().clean()
        contract_type = cleaned_data.get('contract_type')
        farmer = cleaned_data.get('farmer')
        province = cleaned_data.get('province')
        certificate_number = cleaned_data.get('certificate_number')
        
        if contract_type == 'A2' and not all([farmer, province, certificate_number]):
            raise ValidationError(_("Farmer, Province, and Certificate Number are required for Proforma A2 contracts."))
        
        return cleaned_data

class ContractCertificationForm(forms.ModelForm):
    class Meta:
        model = ContractCertification
        fields = ['contract', 'certification']
        widgets = {
            'contract': forms.Select(attrs={'class': FORM_INPUT}),
            'certification': forms.Select(attrs={'class': FORM_INPUT}),
        }

class ShipmentForm(forms.ModelForm):
    class Meta:
        model = Shipment
        fields = ['contract', 'shipment_date', 'vessel_name', 'bill_of_lading', 'quantity_shipped']
        widgets = {
            'contract': forms.Select(attrs={'class': FORM_INPUT}),
            'shipment_date': forms.DateInput(attrs={'class': FORM_INPUT, 'type': 'date'}),
            'vessel_name': forms.TextInput(attrs={'class': FORM_INPUT}),
            'bill_of_lading': forms.TextInput(attrs={'class': FORM_INPUT}),
            'quantity_shipped': forms.NumberInput(attrs={'class': FORM_INPUT}),
        }

    def clean_quantity_shipped(self):
        quantity = self.cleaned_data.get('quantity_shipped')
        contract = self.cleaned_data.get('contract')
        
        if contract and quantity and quantity > contract.total_weight:
            raise ValidationError(_("Shipped quantity cannot exceed contract quantity"))
        
        return quantity

class PaymentForm(forms.ModelForm):
    class Meta:
        model = Payment
        fields = ['contract', 'amount', 'payment_date', 'payment_method', 'transaction_id', 'status', 'payment_reference']
        widgets = {
            'contract': forms.Select(attrs={'class': FORM_INPUT}),
            'amount': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'payment_date': forms.DateInput(attrs={'class': FORM_INPUT, 'type': 'date'}),
            'payment_method': forms.TextInput(attrs={'class': FORM_INPUT}),
            'transaction_id': forms.TextInput(attrs={'class': FORM_INPUT}),
            'status': forms.Select(attrs={'class': FORM_INPUT}),
            'payment_reference': forms.TextInput(attrs={'class': FORM_INPUT}),
        }

class ContractAmendmentForm(forms.ModelForm):
    class Meta:
        model = ContractAmendment
        fields = ['contract', 'amendment_date', 'description', 'approved_by']
        widgets = {
            'contract': forms.Select(attrs={'class': FORM_INPUT}),
            'amendment_date': forms.DateInput(attrs={'class': FORM_INPUT, 'type': 'date'}),
            'description': forms.Textarea(attrs={'class': FORM_INPUT, 'rows': 3}),
            'approved_by': forms.Select(attrs={'class': FORM_INPUT}),
        }

class LevyForm(forms.ModelForm):
    class Meta:
        model = Levy
        fields = [
            'contract',
            'levy_type',
            'levy_rate',
            'levy_amount',
            'levy_date',
            'revenue_account',
            'payment_method',
            'transaction_id',
            'reconciliation_status'
        ]
        widgets = {
            'contract': forms.Select(attrs={'class': FORM_INPUT}),
            'levy_type': forms.Select(attrs={'class': FORM_INPUT}),
            'levy_rate': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'levy_amount': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'levy_date': forms.DateInput(attrs={'class': FORM_INPUT, 'type': 'date'}),
            'revenue_account': forms.TextInput(attrs={'class': FORM_INPUT}),
            'payment_method': forms.TextInput(attrs={'class': FORM_INPUT}),
            'transaction_id': forms.TextInput(attrs={'class': FORM_INPUT}),
            'reconciliation_status': forms.Select(attrs={'class': FORM_INPUT}),
        }

class EconomicalAspectForm(forms.ModelForm):
    class Meta:
        model = EconomicalAspect
        exclude = ['created_at', 'updated_at']
        widgets = {
            'contract': forms.Select(attrs={'class': FORM_INPUT}),
            'payment_currency': forms.Select(attrs={'class': FORM_INPUT}),
            'payment_method': forms.Select(attrs={'class': FORM_INPUT}),
            'payment_terms': forms.TextInput(attrs={'class': FORM_INPUT}),
            'exchange_rate': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'exchange_fluctuation': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'value_addition': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'value_chain_efficiency': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'direct_jobs': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'indirect_jobs': forms.NumberInput(attrs={'class': FORM_INPUT}),
            'certification': forms.Select(attrs={'class': FORM_INPUT}),
            'notes': forms.Textarea(attrs={'class': FORM_INPUT, 'rows': 3}),
            'documents': forms.FileInput(attrs={'class': f'{FORM_INPUT}-file'}),
        }

class DocumentAttachmentForm(forms.ModelForm):
    class Meta:
        model = DocumentAttachment
        fields = ['contract', 'file', 'description']
        widgets = {
            'contract': forms.Select(attrs={'class': FORM_INPUT}),
            'file': forms.FileInput(attrs={'class': f'{FORM_INPUT}-file'}),
            'description': forms.TextInput(attrs={'class': FORM_INPUT}),
        }


# restored

class CoffeeExportForm(forms.ModelForm):
    class Meta:
        model = CoffeeExport
        fields = [
            'proforma_type', 'exporter', 'member_country', 'cic_contract_number',
            'overseas_contract_number', 'date_of_contract', 'quantity_in_bags',
            'total_kg_per_bag', 'grade', 'diff_against_terminal', 'level_fixed',
            'date_contract_fixed', 'outright_purchase', 'exchange_rate',
            'fob_price_pgk', 'buyer', 'buyer_location',
            'port_of_destination', 'country_of_destination', 'month_of_export',
            'shipment_mode', 'estimated_shipment_date', 'status', 'moisture_content',
            'comments', 'farmer', 'province', 'certificate_number', 'specialty_label',
        ]
        widgets = {
            'proforma_type': forms.Select(attrs={'class': FORM_INPUT, 'placeholder': 'Select Proforma Type'}),
            'exporter': forms.Select(attrs={'class': FORM_INPUT, 'placeholder': 'Select Exporter'}),
            'member_country': forms.Select(attrs={'class': FORM_INPUT, 'placeholder': 'Select Member Country'}),
            'cic_contract_number': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'CIC Contract Number'}),
            'overseas_contract_number': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Overseas Contract Number'}),
            'date_of_contract': forms.DateInput(attrs={'class': FORM_INPUT, 'type': 'date', 'placeholder': 'Date of Contract'}),
            'quantity_in_bags': forms.NumberInput(attrs={'class': FORM_INPUT, 'placeholder': 'Quantity in Bags'}),
            'total_kg_per_bag': forms.NumberInput(attrs={'class': FORM_INPUT, 'placeholder': 'Total KG per Bag'}),
            'grade': forms.Select(attrs={'class': FORM_INPUT, 'placeholder': 'Select Coffee Grade'}),
            'diff_against_terminal': forms.NumberInput(attrs={'class': FORM_INPUT, 'placeholder': 'Differential Against Terminal'}),
            'level_fixed': forms.NumberInput(attrs={'class': FORM_INPUT, 'placeholder': 'Level Fixed'}),
            'date_contract_fixed': forms.DateInput(attrs={'class': FORM_INPUT, 'type': 'date', 'placeholder': 'Date Contract Fixed'}),
            'outright_purchase': forms.NumberInput(attrs={'class': FORM_INPUT, 'placeholder': 'Outright Purchase'}),
            'exchange_rate': forms.NumberInput(attrs={'class': FORM_INPUT, 'placeholder': 'Exchange Rate'}),
            'fob_price_pgk': forms.NumberInput(attrs={'class': FORM_INPUT, 'placeholder': 'FOB Price PGK'}),
            'buyer': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Buyer'}),
            'buyer_location': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Buyer Location'}),
            'port_of_destination': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Port of Destination'}),
            'country_of_destination': forms.Select(attrs={'class': FORM_INPUT, 'placeholder': 'Select Country of Destination'}),
            'month_of_export': forms.DateInput(attrs={'class': FORM_INPUT, 'type': 'date', 'placeholder': 'Month of Export'}),
            'shipment_mode': forms.Select(attrs={'class': FORM_INPUT, 'placeholder': 'Select Shipment Mode'}),
            'estimated_shipment_date': forms.DateInput(attrs={'class': FORM_INPUT, 'type': 'date', 'placeholder': 'Estimated Shipment Date'}),
            'status': forms.Select(attrs={'class': FORM_INPUT, 'placeholder': 'Select Status'}),
            'moisture_content': forms.NumberInput(attrs={'class': FORM_INPUT, 'placeholder': 'Moisture Content (%)'}),
            'comments': forms.Textarea(attrs={'class': FORM_INPUT, 'placeholder': 'Additional Comments', 'rows': 3}),
            'farmer': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Farmer Name'}),
            'province': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Province'}),
            'certificate_number': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Certificate Number'}),
            'specialty_label': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Specialty Label'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        self.fields['contract_id'] = forms.CharField(
            disabled=True,
            required=False,
            widget=forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Contract ID'})
        )
        if self.instance.pk:
            self.fields['contract_id'].initial = self.instance.contract_id

        # Make certain fields not required
        self.fields['farmer'].required = False
        self.fields['province'].required = False
        self.fields['certificate_number'].required = False
        self.fields['specialty_label'].required = False

        # Update proforma_type widget attributes
        self.fields['proforma_type'].widget.attrs.update({
            'class': 'form-control',
            'id': 'id_proforma_type'
        })

    def clean(self):
        cleaned_data = super().clean()
        proforma_type = cleaned_data.get('proforma_type')
        farmer = cleaned_data.get('farmer')
        province = cleaned_data.get('province')
        certificate_number = cleaned_data.get('certificate_number')
        date_of_contract = cleaned_data.get('date_of_contract')
        date_contract_fixed = cleaned_data.get('date_contract_fixed')
        estimated_shipment_date = cleaned_data.get('estimated_shipment_date')

        if proforma_type == 'A2':
            if not farmer or not province or not certificate_number:
                raise forms.ValidationError(_("Farmer, Province, and Certificate Number are required for Proforma A2."))

        if date_contract_fixed and date_of_contract and date_contract_fixed < date_of_contract:
            raise forms.ValidationError(_("Date contract fixed cannot be earlier than the date of contract."))

        if estimated_shipment_date and date_of_contract and estimated_shipment_date < date_of_contract:
            raise forms.ValidationError(_("Estimated shipment date cannot be earlier than the date of contract."))

        return cleaned_data

    def clean_quantity_in_bags(self):
        quantity = self.cleaned_data.get('quantity_in_bags')
        if quantity and quantity < 1:
            raise forms.ValidationError(_("Quantity in bags must be at least 1."))
        return quantity

    def clean_total_kg_per_bag(self):
        total_kg = self.cleaned_data.get('total_kg_per_bag')
        if total_kg and total_kg < 1:
            raise forms.ValidationError(_("Total KG per bag must be at least 1."))
        return total_kg

    def clean_moisture_content(self):
        moisture = self.cleaned_data.get('moisture_content')
        if moisture and (moisture < 0 or moisture > 100):
            raise forms.ValidationError(_("Moisture content must be between 0 and 100."))
        return moisture

    def save(self, commit=True):
        instance = super().save(commit=False)
        if commit:
            instance.save()
        return instance


class ContractForm(forms.ModelForm):
    class Meta:
        model = Contract
        fields = [
            # 'contractid',
            'exporter',
            'member_country',
            'contract_type',
            'coffee_grade',
            'contract_status',
            'packaging_mode',
            'quantity',
            'unit_price',
            'total_value',
            'coffee_variety',
            'shipment_date',
            'port_of_loading',
            'port_of_destination',
            'buyer_name',
            'buyer_address',
            'buyer_country',
        ]
        widgets = {
            # 'contractid': forms.Select(attrs={'class': FORM_INPUT, 'placeholder': 'Select Contract ID'}),
            'exporter': forms.Select(attrs={'class': FORM_INPUT, 'placeholder': 'Select Exporter'}),
            'member_country': forms.Select(attrs={'class': FORM_INPUT, 'placeholder': 'Select Member Country'}),
            'contract_type': forms.Select(attrs={'class': FORM_INPUT, 'placeholder': 'Contract Type'}),
            'coffee_grade': forms.Select(attrs={'class': FORM_INPUT, 'placeholder': 'Coffee Grade'}),
            # 'coffee_grade': forms.RadioSelect(),
            'contract_status': forms.Select(attrs={'class': FORM_INPUT, 'placeholder': 'Contract Status'}),
            # 'contract_status': forms.RadioSelect(),
            'packaging_mode': forms.Select(attrs={'class': FORM_INPUT, 'placeholder': 'Packaging Mode'}),
            # 'packaging_mode': forms.RadioSelect(),
            'quantity': forms.NumberInput(attrs={'class': FORM_INPUT, 'placeholder': 'Quantity (kg)'}),
            'unit_price': forms.NumberInput(attrs={'class': FORM_INPUT, 'placeholder': 'Unit Price (USD/kg)'}),
            'total_value': forms.NumberInput(attrs={'class': FORM_INPUT, 'placeholder': 'Total Value'}),
            'coffee_variety': forms.Select(attrs={'class': FORM_INPUT, 'placeholder': 'Select Coffee Variety'}),
            # 'coffee_variety': forms.RadioSelect(),
            'shipment_date': forms.DateInput(attrs={'class': FORM_INPUT, 'type': 'date', 'placeholder': 'Shipment Date'}),
            'port_of_loading': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Port of Loading'}),
            'port_of_destination': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Port of Destination'}),
            'buyer_name': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Buyer Name'}),
            'buyer_address': forms.Textarea(attrs={'class': FORM_INPUT, 'placeholder': 'Buyer Address', 'rows': 3}),
            'buyer_country': forms.Select(attrs={'class': FORM_INPUT, 'placeholder': 'Select Buyer Country'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['total_value'] = forms.DecimalField(
            max_digits=12,
            decimal_places=2,
            widget=forms.NumberInput(attrs={'class': FORM_INPUT, 'readonly': 'readonly'}),
            required=False
        )

    def clean(self):
        cleaned_data = super().clean()
        quantity = cleaned_data.get('quantity')
        unit_price = cleaned_data.get('unit_price')
        if quantity and unit_price:
            cleaned_data['total_value'] = quantity * unit_price
        return cleaned_data


class ContractIDForm(forms.ModelForm):
    class Meta:
        model = ContractID
        fields = ['country']


class QcVerifiedContractForm(forms.ModelForm):
    class Meta:
        model = QcVerifiedContract
        exclude = ['created', 'modified', 'series_counter', 'contract_id', 'qr_code', 'exporter']
        widgets = {
            'proforma_type': forms.Select(attrs={'class': 'form-control'}),
            'exporter': forms.Select(attrs={'class': 'form-control'}),
            'country': forms.Select(attrs={'class': 'form-control'}),
            'cic_contract_number': forms.TextInput(attrs={'class': 'form-control'}),
            'overseas_contract_number': forms.TextInput(attrs={'class': 'form-control'}),
            'coffee_grade': forms.Select(attrs={'class': 'form-control'}),
            'shipment_mode': forms.Select(attrs={'class': 'form-control'}),
            'packaging_mode': forms.Select(attrs={'class': 'form-control'}),
            'quantity_in_bags': forms.NumberInput(attrs={'class': 'form-control'}),
            'total_kg_per_bag': forms.NumberInput(attrs={'class': 'form-control'}),
            'diff_against_terminal': forms.NumberInput(attrs={'class': 'form-control'}),
            'level_fixed': forms.NumberInput(attrs={'class': 'form-control'}),
            'date_contract_fixed': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'outright_purchase': forms.NumberInput(attrs={'class': 'form-control'}),
            'exchange_rate': forms.NumberInput(attrs={'class': 'form-control'}),
            'fob_price_pgk': forms.NumberInput(attrs={'class': 'form-control'}),
            'buyer': forms.TextInput(attrs={'class': 'form-control'}),
            'buyer_location': forms.TextInput(attrs={'class': 'form-control'}),
            'port_of_loading': forms.TextInput(attrs={'class': 'form-control'}),
            'port_of_destination': forms.TextInput(attrs={'class': 'form-control'}),
            'country_of_destination': forms.Select(attrs={'class': 'form-control'}),
            'month_of_export': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'date_of_contract': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'estimated_shipment_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'actual_shipment_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'status': forms.Select(attrs={'class': 'form-control'}),
            'moisture_content': forms.NumberInput(attrs={'class': 'form-control'}),
            'comments': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            # Quality Control fields
            'quality_check_date': forms.DateInput(attrs={'class': 'form-control qc-field', 'type': 'date'}),
            'sampling_date': forms.DateInput(attrs={'class': 'form-control qc-field', 'type': 'date'}),
            'testing_date': forms.DateInput(attrs={'class': 'form-control qc-field', 'type': 'date'}),
            'processing_method': forms.Select(attrs={'class': 'form-control qc-field'}),
            'screen_size': forms.TextInput(attrs={'class': 'form-control qc-field'}),
            'fragrance_aroma': forms.NumberInput(attrs={'class': 'form-control qc-field'}),
            'flavor': forms.NumberInput(attrs={'class': 'form-control qc-field'}),
            'aftertaste': forms.NumberInput(attrs={'class': 'form-control qc-field'}),
            'acidity': forms.NumberInput(attrs={'class': 'form-control qc-field'}),
            'body': forms.NumberInput(attrs={'class': 'form-control qc-field'}),
            'balance': forms.NumberInput(attrs={'class': 'form-control qc-field'}),
            'uniformity': forms.NumberInput(attrs={'class': 'form-control qc-field'}),
            'clean_cup': forms.NumberInput(attrs={'class': 'form-control qc-field'}),
            'sweetness': forms.NumberInput(attrs={'class': 'form-control qc-field'}),
            'overall': forms.NumberInput(attrs={'class': 'form-control qc-field'}),
            'created': forms.DateTimeInput(attrs={'class': 'form-control', 'readonly': True}),
            'modified': forms.DateTimeInput(attrs={'class': 'form-control', 'readonly': True}),
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        
        if self.user and hasattr(self.user, 'exporter_profile'):
            self.fields['exporter_name'] = forms.CharField(
                disabled=True,
                initial=self.user.exporter_profile.exporter_name,
                widget=forms.TextInput(attrs={'class': 'form-control'})
            )

        self.qc_fields = [
            'quality_check_date', 'sampling_date', 'testing_date',
            'processing_method', 'screen_size', 'moisture_content',
            'fragrance_aroma', 'flavor', 'aftertaste', 'acidity',
            'body', 'balance', 'uniformity', 'clean_cup', 'sweetness', 'overall'
        ]

        # Make QC fields not required
        for field in self.qc_fields:
            self.fields[field].required = False

        # Add contract_id field
        self.fields['contract_id'] = forms.CharField(
            disabled=True,
            required=False,
            widget=forms.TextInput(attrs={'class': 'form-control'})
        )

        if self.instance.pk:
            self.fields['contract_id'].initial = self.instance.contract_id

    def clean(self):
        cleaned_data = super().clean()
        self.validate_dates(cleaned_data)
        return cleaned_data

    def validate_dates(self, cleaned_data):
        date_of_contract = cleaned_data.get('date_of_contract')
        date_contract_fixed = cleaned_data.get('date_contract_fixed')
        estimated_shipment_date = cleaned_data.get('estimated_shipment_date')
        actual_shipment_date = cleaned_data.get('actual_shipment_date')
        quality_check_date = cleaned_data.get('quality_check_date')
        sampling_date = cleaned_data.get('sampling_date')
        testing_date = cleaned_data.get('testing_date')

        if date_contract_fixed and date_of_contract and date_contract_fixed < date_of_contract:
            raise ValidationError(_("Date contract fixed cannot be earlier than the date of contract."))
        if estimated_shipment_date and date_of_contract and estimated_shipment_date < date_of_contract:
            raise ValidationError(_("Estimated shipment date cannot be earlier than the date of contract."))
        if actual_shipment_date and date_of_contract and actual_shipment_date < date_of_contract:
            raise ValidationError(_("Actual shipment date cannot be earlier than the date of contract."))
        if quality_check_date and sampling_date and quality_check_date < sampling_date:
            raise ValidationError(_("Quality check date cannot be before the sampling date."))
        if quality_check_date and testing_date and quality_check_date < testing_date:
            raise ValidationError(_("Quality check date cannot be before the testing date."))
        if sampling_date and testing_date and sampling_date > testing_date:
            raise ValidationError(_("Sampling date cannot be after the testing date."))

    def clean_quantity_in_bags(self):
        quantity = self.cleaned_data.get('quantity_in_bags')
        if quantity and quantity < 1:
            raise ValidationError(_("Quantity in bags must be at least 1."))
        return quantity

    def clean_total_kg_per_bag(self):
        total_kg = self.cleaned_data.get('total_kg_per_bag')
        if total_kg and total_kg < 1:
            raise ValidationError(_("Total KG per bag must be at least 1."))
        return total_kg

    def clean_moisture_content(self):
        moisture = self.cleaned_data.get('moisture_content')
        if moisture and (moisture < 0 or moisture > 100):
            raise ValidationError(_("Moisture content must be between 0 and 100."))
        return moisture

    def save(self, commit=True):
        instance = super().save(commit=False)
        if not instance.contract_id:
            instance.contract_id = instance._generate_unique_contract_id()
        if commit:
            instance.save()
        if not instance.qr_code:
            instance.generate_qr_code()
            instance.save()
        return instance


class QualityControlForm(forms.ModelForm):
    class Meta:
        model = QualityControl
        fields = [
            'contract', 
            'quality_check_date', 
            'sampling_date', 
            'testing_date', 
            'processing_method', 
            'fragrance_aroma', 'flavor', 'aftertaste', 'acidity', 'body', 'balance', 
            'uniformity', 
            'clean_cup', 
            'sweetness', 
            'overall'
            ]
        
        widgets = {
            'contract': forms.HiddenInput(),
            'quality_check_date': forms.DateInput(attrs={'class': FORM_INPUT, 'type': 'date'}),
            'sampling_date': forms.DateInput(attrs={'class': FORM_INPUT, 'type': 'date'}),
            'testing_date': forms.DateInput(attrs={'class': FORM_INPUT, 'type': 'date'}),
        }
        
# Form configuration mapping - SINGLE SOURCE OF TRUTH
FORM_CONFIG = {
    'user': {
        'class': CustomUserCreationForm,
        'template': 'contract/partials/form.html',
        'file_upload': True,
        'icon': 'users',
        'title': 'User Management'
    },
    'exporter': {
        'class': ExporterForm,
        'template': 'contract/partials/form.html',
        'file_upload': False,
        'icon': 'ship',
        'title': 'Exporter Management'
    },
    'major_region': {
        'class': WorldMajorRegionForm,
        'template': 'contract/partials/form.html',
        'file_upload': False,
        'icon': 'globe',
        'title': 'Major Regions'
    },
    'sub_region': {
        'class': WorldSubRegionForm,
        'template': 'contract/partials/form.html',
        'file_upload': False,
        'icon': 'globe-americas',
        'title': 'Sub Regions'
    },
    'country': {
        'class': CountryForm,
        'template': 'contract/partials/form.html',
        'file_upload': True,
        'icon': 'flag',
        'title': 'Countries'
    }
}

def get_form_instance(form_type, request=None, instance=None):
    """Helper function to get initialized form instance"""
    config = FORM_CONFIG.get(form_type)
    if not config:
        return None
    
    FormClass = config['class']
    kwargs = {}
    
    # Pass request if form class expects it
    if hasattr(FormClass, 'request'):
        kwargs['request'] = request
        
    if instance:
        return FormClass(instance=instance, **kwargs)
    return FormClass(**kwargs)
