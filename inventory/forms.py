import re
import uuid
from datetime import date

from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from .models import (
    BidItem,
    Category,
    InventoryItem,
    Location,
    Office,
    Program,
    Supplier,
    Tender,
    TenderBid,
    Unit,
)

FORM_INPUT = 'form-control'
FORM_SELECT = 'form-select'

class UserRegisterForm(UserCreationForm):
    email = forms.EmailField()

    class Meta:
        model = get_user_model()
        fields = ['username', 'email', 'password1', 'password2']

class BaseFormMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name, field in self.fields.items():
            if not isinstance(field.widget, (forms.CheckboxInput, forms.RadioSelect)):
                if isinstance(field.widget, forms.Select):
                    field.widget.attrs.update({'class': f'{FORM_SELECT} select2-style'})
                else:
                    field.widget.attrs.update({'class': FORM_INPUT})
            if field.required:
                field.widget.attrs['required'] = 'required'
                field.label = f'{field.label} *'
            if 'placeholder' not in field.widget.attrs:
                field.widget.attrs['placeholder'] = field.label


class CategoryForm(BaseFormMixin, forms.ModelForm):
    """Form for creating or updating a category."""
    class Meta:
        model = Category
        fields = ['name', 'parent', 'description', 'asset_type']
        widgets = {
            'name': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Enter category name'}),
            'parent': forms.Select(attrs={'class': f'{FORM_SELECT} select2-style', 'data-placeholder': 'Select parent category (optional)'}),
            'description': forms.Textarea(attrs={'class': FORM_INPUT, 'placeholder': 'Enter category description', 'rows': 3}),
            'asset_type': forms.Select(attrs={'class': f'{FORM_SELECT} select2-style'}),
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        if self.user:
            self.fields['parent'].queryset = Category.objects.filter(user=self.user).exclude(pk=self.instance.pk if self.instance else None)
        else:
            self.fields['parent'].queryset = Category.objects.none()

    def clean_name(self):
        name = self.cleaned_data.get('name')
        if not re.match(r'^[\w\s-]+$', name):
            raise ValidationError(_("Category name can only contain letters, numbers, spaces, and hyphens."))
        if Category.objects.filter(user=self.user, name__iexact=name).exclude(pk=self.instance.pk if self.instance else None).exists():
            raise ValidationError(_("You already have a category with this name."))
        return name

    def clean_asset_type(self):
        asset_type = self.cleaned_data.get('asset_type')
        valid_types = [choice[0] for choice in Category.ASSET_TYPE_CHOICES]
        if asset_type not in valid_types:
            raise ValidationError(_("Invalid asset type selected."))
        return asset_type

    def save(self, commit=True):
        obj = super().save(commit=False)
        if self.user:
            obj.user = self.user
        if commit:
            obj.save()
        return obj

class ProgramForm(forms.ModelForm):
    class Meta:
        model = Program
        fields = ['name', 'description']
        widgets = {
            'name': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Program Name'}),
            'description': forms.Textarea(attrs={'class': FORM_INPUT, 'placeholder': 'Description', 'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

    def save(self, commit=True):
        obj = super().save(commit=False)
        if self.user:
            obj.user = self.user
        if commit:
            obj.save()
        return obj

class OfficeForm(forms.ModelForm):
    class Meta:
        model = Office
        fields = ['name']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Office Name (e.g., Headquarters, Branch Office)'
            }),
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

    def save(self, commit=True):
        obj = super().save(commit=False)
        if self.user:
            obj.user = self.user
        if commit:
            obj.save()
        return obj

class SupplierForm(forms.ModelForm):
    class Meta:
        model = Supplier
        fields = ['name', 'contact_person', 'email', 'phone', 'address']
        widgets = {
            'name': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Supplier Name'}),
            'contact_person': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Contact Person'}),
            'email': forms.EmailInput(attrs={'class': FORM_INPUT, 'placeholder': 'Email'}),
            'phone': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Phone Number'}),
            'address': forms.Textarea(attrs={'class': FORM_INPUT, 'placeholder': 'Address', 'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

    def save(self, commit=True):
        obj = super().save(commit=False)
        if self.user:
            obj.user = self.user
        if commit:
            obj.save()
        return obj


class UnitForm(forms.ModelForm):
    class Meta:
        model = Unit
        fields = ['name', 'abbreviation']
        widgets = {
            'name': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Unit Name (e.g., Piece)'}),
            'abbreviation': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Abbreviation (e.g., pc)'}),
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

    def save(self, commit=True):
        obj = super().save(commit=False)
        if self.user:
            obj.user = self.user
        if commit:
            obj.save()
        return obj


class LocationForm(forms.ModelForm):
    class Meta:
        model = Location
        fields = ['name', 'description']
        widgets = {
            'name': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Location Name (e.g., Warehouse A, Shelf 3)'}),
            'description': forms.Textarea(attrs={'class': FORM_INPUT, 'placeholder': 'Description', 'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

    def save(self, commit=True):
        obj = super().save(commit=False)
        if self.user:
            obj.user = self.user
        if commit:
            obj.save()
        return obj


# ============================================================================
# TENDER-RELATED FORMS
# ============================================================================

class TenderForm(forms.ModelForm):
    class Meta:
        model = Tender
        fields = [
            'tender_number', 'title', 'description', 'publication_date',
            'bid_opening_date', 'bid_closing_date', 'award_date', 'completion_date',
            'status', 'bid_type', 'estimated_value', 'security_deposit',
            'tender_document', 'budget_allocation', 'financial_year',
            'tender_authority', 'contact_person', 'contact_email', 'contact_phone',
            'is_active'
        ]
        widgets = {
            'tender_number': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Tender Number (e.g., TENDER-2024-001)'
            }),
            'title': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Tender Title'
            }),
            'description': forms.Textarea(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Detailed tender description...',
                'rows': 4
            }),
            'publication_date': forms.DateInput(attrs={
                'type': 'date',
                'class': FORM_INPUT
            }),
            'bid_opening_date': forms.DateInput(attrs={
                'type': 'date',
                'class': FORM_INPUT
            }),
            'bid_closing_date': forms.DateInput(attrs={
                'type': 'date',
                'class': FORM_INPUT
            }),
            'award_date': forms.DateInput(attrs={
                'type': 'date',
                'class': FORM_INPUT
            }),
            'completion_date': forms.DateInput(attrs={
                'type': 'date',
                'class': FORM_INPUT
            }),
            'status': forms.Select(attrs={
                'class': FORM_INPUT + ' select2-style'
            }),
            'bid_type': forms.Select(attrs={
                'class': FORM_INPUT + ' select2-style'
            }),
            'estimated_value': forms.NumberInput(attrs={
                'class': FORM_INPUT,
                'step': '0.01',
                'placeholder': '0.00'
            }),
            'security_deposit': forms.NumberInput(attrs={
                'class': FORM_INPUT,
                'step': '0.01',
                'placeholder': '0.00'
            }),
            'budget_allocation': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Budget source or allocation'
            }),
            'financial_year': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'e.g., 2024-2025'
            }),
            'tender_authority': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Tender issuing authority'
            }),
            'contact_person': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Contact person'
            }),
            'contact_email': forms.EmailInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Contact email'
            }),
            'contact_phone': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Contact phone'
            }),
            'tender_document': forms.ClearableFileInput(attrs={
                'class': FORM_INPUT,
            }),
            'is_active': forms.CheckboxInput(attrs={
                'class': 'form-check-input'
            }),
        }

    def clean(self):
        cleaned_data = super().clean()
        bid_opening_date = cleaned_data.get('bid_opening_date')
        bid_closing_date = cleaned_data.get('bid_closing_date')
        publication_date = cleaned_data.get('publication_date')
        award_date = cleaned_data.get('award_date')
        completion_date = cleaned_data.get('completion_date')

        if publication_date and publication_date < date.today():
            if not self.instance.pk:  # Only validate for new tenders
                raise ValidationError("Publication date cannot be in the past")

        if bid_opening_date and bid_closing_date:
            if bid_opening_date >= bid_closing_date:
                raise ValidationError("Bid opening date must be before closing date")

        if award_date and bid_closing_date:
            if award_date < bid_closing_date:
                raise ValidationError("Award date cannot be before bid closing date")

        if completion_date and award_date:
            if completion_date < award_date:
                raise ValidationError("Completion date cannot be before award date")

        return cleaned_data

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

    def save(self, commit=True):
        obj = super().save(commit=False)
        if self.user:
            obj.user = self.user
        if commit:
            obj.save()
        return obj


class TenderBidForm(forms.ModelForm):
    class Meta:
        model = TenderBid
        fields = [
            'bidder_name', 'bidder_contact', 'bidder_email', 'bidder_phone',
            'bidder_address', 'bid_amount', 'bid_security', 'bid_document',
            'evaluation_notes'
        ]
        widgets = {
            'bidder_name': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Bidder company/individual name'
            }),
            'bidder_contact': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Contact person'
            }),
            'bidder_email': forms.EmailInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Contact email'
            }),
            'bidder_phone': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Contact phone'
            }),
            'bidder_address': forms.Textarea(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Bidder address...',
                'rows': 3
            }),
            'bid_amount': forms.NumberInput(attrs={
                'class': FORM_INPUT,
                'step': '0.01',
                'placeholder': '0.00'
            }),
            'bid_security': forms.NumberInput(attrs={
                'class': FORM_INPUT,
                'step': '0.01',
                'placeholder': '0.00'
            }),
            'bid_document': forms.ClearableFileInput(attrs={
                'class': FORM_INPUT,
            }),
            'evaluation_notes': forms.Textarea(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Evaluation committee notes...',
                'rows': 3
            }),
        }


class BidItemForm(forms.ModelForm):
    class Meta:
        model = BidItem
        fields = ['item', 'bid_price_for_item', 'notes']
        widgets = {
            'item': forms.Select(attrs={
                'class': FORM_INPUT + ' select2-style',
                'data-placeholder': 'Select item'
            }),
            'bid_price_for_item': forms.NumberInput(attrs={
                'class': FORM_INPUT,
                'step': '0.01',
                'placeholder': '0.00'
            }),
            'notes': forms.Textarea(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Specific notes about this item...',
                'rows': 2
            }),
        }


class TenderItemAssignmentForm(forms.Form):
    items = forms.ModelMultipleChoiceField(
        queryset=InventoryItem.objects.none(),  # Will be set in __init__
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'form-check-input'}),
        required=True,
        label="Select items to assign to tender"
    )
    reserve_price = forms.DecimalField(
        max_digits=15,
        decimal_places=2,
        required=False,
        widget=forms.NumberInput(attrs={
            'class': FORM_INPUT,
            'step': '0.01',
            'placeholder': 'Optional reserve price'
        }),
        help_text="Optional reserve price for the items"
    )
    conditions = forms.CharField(
        widget=forms.Textarea(attrs={
            'class': FORM_INPUT,
            'placeholder': 'Specific conditions for tender of these assets...',
            'rows': 3
        }),
        required=False,
        label="Tender conditions"
    )

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        self.tender = kwargs.pop('tender', None)
        super().__init__(*args, **kwargs)

        if self.user:
            self.fields['items'].queryset = InventoryItem.objects.filter(
                user=self.user,
                is_tender_eligible=True,
                tender_status='NOT_ON_TENDER'
            )


class TenderAwardForm(forms.Form):
    bid = forms.ModelChoiceField(
        queryset=TenderBid.objects.none(),  # Will be set in __init__
        widget=forms.RadioSelect(attrs={'class': 'form-check-input'}),
        required=True,
        label="Select winning bid"
    )
    final_sale_price = forms.DecimalField(
        max_digits=15,
        decimal_places=2,
        required=True,
        widget=forms.NumberInput(attrs={
            'class': FORM_INPUT,
            'step': '0.01',
            'placeholder': 'Final sale price'
        })
    )
    award_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={
            'type': 'date',
            'class': FORM_INPUT
        }),
        help_text="Leave blank to use today's date"
    )
    notes = forms.CharField(
        widget=forms.Textarea(attrs={
            'class': FORM_INPUT,
            'placeholder': 'Award notes...',
            'rows': 3
        }),
        required=False,
        label="Evaluation notes"
    )

    def __init__(self, *args, **kwargs):
        self.tender = kwargs.pop('tender', None)
        super().__init__(*args, **kwargs)
        if self.tender:
            self.fields['bid'].queryset = TenderBid.objects.filter(
                tender=self.tender,
                status__in=['SUBMITTED', 'UNDER_EVALUATION', 'SHORTLISTED']
            )


class TenderSearchForm(forms.Form):
    STATUS_CHOICES = [('', 'All Statuses')] + Tender.TENDER_STATUS_CHOICES
    TYPE_CHOICES = [('', 'All Types')] + Tender.BID_TYPE_CHOICES

    tender_number = forms.CharField(
        required=False,
        max_length=100,
        widget=forms.TextInput(attrs={
            'class': FORM_INPUT,
            'placeholder': 'Tender number...'
        })
    )
    title = forms.CharField(
        required=False,
        max_length=200,
        widget=forms.TextInput(attrs={
            'class': FORM_INPUT,
            'placeholder': 'Tender title...'
        })
    )
    status = forms.ChoiceField(
        choices=STATUS_CHOICES,
        required=False,
        widget=forms.Select(attrs={'class': FORM_INPUT})
    )
    bid_type = forms.ChoiceField(
        choices=TYPE_CHOICES,
        required=False,
        widget=forms.Select(attrs={'class': FORM_INPUT})
    )
    start_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={
            'type': 'date',
            'class': FORM_INPUT
        }),
        label="Publication start date"
    )
    end_date = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={
            'type': 'date',
            'class': FORM_INPUT
        }),
        label="Publication end date"
    )
    is_active_only = forms.BooleanField(
        required=False,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        label="Show active tenders only"
    )


class ItemTenderStatusForm(forms.Form):
    """Form for updating individual item tender status"""
    tender_status = forms.ChoiceField(
        choices=InventoryItem.TENDER_STATUS_CHOICES,
        widget=forms.Select(attrs={
            'class': FORM_INPUT + ' select2-style'
        }),
        label="Tender Status"
    )
    tender = forms.ModelChoiceField(
        queryset=Tender.objects.none(),
        required=False,
        widget=forms.Select(attrs={
            'class': FORM_INPUT + ' select2-style',
            'data-placeholder': 'Select tender (if applicable)'
        })
    )
    tender_reserve_price = forms.DecimalField(
        max_digits=15,
        decimal_places=2,
        required=False,
        widget=forms.NumberInput(attrs={
            'class': FORM_INPUT,
            'step': '0.01',
            'placeholder': 'Reserve price'
        })
    )
    tender_sale_price = forms.DecimalField(
        max_digits=15,
        decimal_places=2,
        required=False,
        widget=forms.NumberInput(attrs={
            'class': FORM_INPUT,
            'step': '0.01',
            'placeholder': 'Sale price (if sold)'
        })
    )
    tender_buyer = forms.CharField(
        max_length=300,
        required=False,
        widget=forms.TextInput(attrs={
            'class': FORM_INPUT,
            'placeholder': 'Buyer information'
        })
    )
    tender_notes = forms.CharField(
        widget=forms.Textarea(attrs={
            'class': FORM_INPUT,
            'placeholder': 'Tender notes...',
            'rows': 3
        }),
        required=False
    )

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

        if self.user:
            self.fields['tender'].queryset = Tender.objects.filter(user=self.user)
        else:
            self.fields['tender'].queryset = Tender.objects.none()


# ============================================================================
# ENHANCED INVENTORY ITEM FORM WITH ALL TENDER FIELDS
# ============================================================================
class InventoryItemForm(forms.ModelForm):
    class Meta:
        model = InventoryItem
        exclude = [
            'sku', 'qr_code', 'barcode_image', 'barcode',
            'date_created', 'last_updated', 'is_deleted', 'user',
            'pre_tender_quantity', 'pre_tender_location', 'pre_tender_officer'
        ]
        widgets = {
            'expiry_date': forms.DateInput(attrs={
                'type': 'date',
                'class': FORM_INPUT,
                'placeholder': 'Select expiry date'
            }),
            'description': forms.Textarea(attrs={
                'rows': 3,
                'class': FORM_INPUT,
                'placeholder': 'Enter item description...'
            }),

            'asset_register_no': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Asset register number'
            }),
            'current_condition': forms.Select(attrs={
                'class': FORM_INPUT + ' select2-style'
            }),
            'model_number': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Model number'
            }),
            'serial_number': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Serial number'
            }),
            'warranty_expiration': forms.DateInput(attrs={
                'type': 'date',
                'class': FORM_INPUT
            }),
            'purchased_via_procurement': forms.CheckboxInput(attrs={
                'class': 'form-check-input'
            }),
            # Vehicle fields
            'registration_expiry_date': forms.DateInput(attrs={
                'type': 'date',
                'class': FORM_INPUT
            }),
            'engine_number': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Engine number'
            }),
            'service_routing': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Service routing'
            }),
            'mechanical_identifiers': forms.Textarea(attrs={
                'class': FORM_INPUT,
                'rows': 3,
                'placeholder': 'Other mechanical identifiers'
            }),
            # Property fields
            'section': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Section'
            }),
            'allotment': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Allotment'
            }),
            'is_wip': forms.CheckboxInput(attrs={
                'class': 'form-check-input'
            }),
            'white_goods': forms.Textarea(attrs={
                'class': FORM_INPUT,
                'rows': 3,
                'placeholder': 'White goods details'
            }),
            'property_components': forms.Textarea(attrs={
                'class': FORM_INPUT,
                'rows': 3,
                'placeholder': 'Property components'
            }),
            # Depreciation fields
            'purchase_date': forms.DateInput(attrs={
                'type': 'date',
                'class': FORM_INPUT
            }),
            'salvage_value': forms.NumberInput(attrs={
                'step': '0.01',
                'class': FORM_INPUT,
                'placeholder': '0.00'
            }),
            'useful_life_years': forms.NumberInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Years',
                'min': '1'
            }),
            'depreciation_rate': forms.NumberInput(attrs={
                'step': '0.01',
                'class': FORM_INPUT,
                'placeholder': '0.00'
            }),
            'depreciation_method': forms.Select(attrs={
                'class': FORM_INPUT + ' select2-style'
            }),
            'inventory_valuation_method': forms.Select(attrs={
                'class': FORM_INPUT + ' select2-style'
            }),
            # Asset status fields
            'asset_status': forms.Select(attrs={
                'class': FORM_INPUT + ' select2-style'
            }),
            'status_document': forms.ClearableFileInput(attrs={
                'class': FORM_INPUT,
            }),
            # Disposal fields
            'disposal_date': forms.DateInput(attrs={
                'type': 'date',
                'class': FORM_INPUT
            }),
            'disposal_reason': forms.Select(attrs={
                'class': FORM_INPUT + ' select2-style'
            }),
            'disposal_notes': forms.Textarea(attrs={
                'class': FORM_INPUT,
                'rows': 3,
                'placeholder': 'Disposal notes'
            })
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

        # Make tender_status field conditional
        if self.instance and self.instance.tender_eligibility == 'NOT_ELIGIBLE':
            self.fields['tender_status'].widget.attrs['disabled'] = True
            self.fields['tender_status'].help_text = "Enable tender eligibility first"

        if self.user and self.user.is_authenticated:
            # Get current instance values even if not in queryset
            current_supplier = self.instance.supplier_id if self.instance else None
            current_category = self.instance.category_id if self.instance else None
            current_location = self.instance.location_id if self.instance else None
            current_unit = self.instance.unit_id if self.instance else None
            current_program = self.instance.program_id if self.instance else None
            current_office = self.instance.office_id if self.instance else None
            current_tender = self.instance.tender_id if self.instance else None

            # Set querysets with user filter
            self.fields['supplier'].queryset = Supplier.objects.filter(user=self.user)
            self.fields['category'].queryset = Category.objects.filter(user=self.user)
            self.fields['location'].queryset = Location.objects.filter(user=self.user)
            self.fields['unit'].queryset = Unit.objects.filter(user=self.user)
            self.fields['program'].queryset = Program.objects.filter(user=self.user)
            self.fields['office'].queryset = Office.objects.filter(user=self.user)
            self.fields['tender'].queryset = Tender.objects.filter(user=self.user)

            # Maintain current selection even if not in normal queryset
            if current_supplier:
                self.fields['supplier'].queryset = self.fields['supplier'].queryset | Supplier.objects.filter(pk=current_supplier)
            if current_category:
                self.fields['category'].queryset = self.fields['category'].queryset | Category.objects.filter(pk=current_category)
            if current_location:
                self.fields['location'].queryset = self.fields['location'].queryset | Location.objects.filter(pk=current_location)
            if current_unit:
                self.fields['unit'].queryset = self.fields['unit'].queryset | Unit.objects.filter(pk=current_unit)
            if current_program:
                self.fields['program'].queryset = self.fields['program'].queryset | Program.objects.filter(pk=current_program)
            if current_office:
                self.fields['office'].queryset = self.fields['office'].queryset | Office.objects.filter(pk=current_office)
            if current_tender:
                self.fields['tender'].queryset = self.fields['tender'].queryset | Tender.objects.filter(pk=current_tender)
        else:
            # Set all foreign key fields to empty querysets
            for field_name in ['supplier', 'category', 'location', 'unit', 'program', 'office', 'tender']:
                if field_name in self.fields:
                    self.fields[field_name].queryset = self.fields[field_name].queryset.model.objects.none()

    def clean(self):
            cleaned_data = super().clean()
            tender_eligibility = cleaned_data.get('tender_eligibility')
            tender_status = cleaned_data.get('tender_status')
            tender = cleaned_data.get('tender')
            tender_sale_price = cleaned_data.get('tender_sale_price')
            tender_buyer = cleaned_data.get('tender_buyer')

            # Set default tender_status if empty
            if not tender_status:
                cleaned_data['tender_status'] = 'NOT_ON_TENDER'

            # If item is not tender eligible, reset all tender fields
            if tender_eligibility == 'NOT_ELIGIBLE':
                cleaned_data['tender_status'] = 'NOT_ON_TENDER'
                cleaned_data['tender'] = None
                cleaned_data['tender_proposal_date'] = None
                cleaned_data['tender_award_date'] = None
                cleaned_data['tender_sale_price'] = None
                cleaned_data['tender_buyer'] = ''
                cleaned_data['tender_reserve_price'] = None

            # Only validate tender fields if eligible
            if tender_eligibility == 'ELIGIBLE':
                if tender_status == 'ON_TENDER' and not tender:
                    raise ValidationError("Tender must be selected when status is 'On Tender'")

                if tender_status == 'TENDER_SOLD':
                    if not tender_sale_price:
                        raise ValidationError("Sale price is required when item is sold via tender")
                    if not tender_buyer:
                        raise ValidationError("Buyer information is required when item is sold via tender")

    def save(self, commit=True):
        obj = super().save(commit=False)
        if self.user:
            obj.user = self.user
        if commit:
            obj.save()
        return obj

# ============================================================================
# INVENTORY SEARCH AND FILTER FORMS
# ============================================================================

class InventorySearchForm(forms.Form):
    """Enhanced search form with tender-related filters"""
    TENDER_STATUS_CHOICES = [('', 'All Tender Status')] + InventoryItem.TENDER_STATUS_CHOICES

    name = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={
            'class': FORM_INPUT,
            'placeholder': 'Search by item name...'
        })
    )
    sku = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={
            'class': FORM_INPUT,
            'placeholder': 'Search by SKU...'
        })
    )
    category = forms.ModelChoiceField(
        queryset=Category.objects.none(),
        required=False,
        widget=forms.Select(attrs={
            'class': FORM_INPUT + ' select2-style',
            'data-placeholder': 'Select category'
        })
    )
    location = forms.ModelChoiceField(
        queryset=Location.objects.none(),
        required=False,
        widget=forms.Select(attrs={
            'class': FORM_INPUT + ' select2-style',
            'data-placeholder': 'Select location'
        })
    )
    program = forms.ModelChoiceField(
        queryset=Program.objects.none(),
        required=False,
        widget=forms.Select(attrs={
            'class': FORM_INPUT + ' select2-style',
            'data-placeholder': 'Select program'
        })
    )
    office = forms.ModelChoiceField(
        queryset=Office.objects.none(),
        required=False,
        widget=forms.Select(attrs={
            'class': FORM_INPUT + ' select2-style',
            'data-placeholder': 'Select office'
        })
    )
    tender_status = forms.ChoiceField(
        choices=TENDER_STATUS_CHOICES,
        required=False,
        widget=forms.Select(attrs={
            'class': FORM_INPUT + ' select2-style'
        })
    )
    tender = forms.ModelChoiceField(
        queryset=Tender.objects.none(),
        required=False,
        widget=forms.Select(attrs={
            'class': FORM_INPUT + ' select2-style',
            'data-placeholder': 'Select tender'
        })
    )
    is_tender_eligible = forms.BooleanField(
        required=False,
        widget=forms.CheckboxInput(attrs={
            'class': 'form-check-input'
        }),
        label="Show tender eligible items only"
    )
    needs_reorder = forms.BooleanField(
        required=False,
        widget=forms.CheckboxInput(attrs={
            'class': 'form-check-input'
        }),
        label="Show items that need reorder"
    )
    expiring_soon = forms.BooleanField(
        required=False,
        widget=forms.CheckboxInput(attrs={
            'class': 'form-check-input'
        }),
        label="Show items expiring within 30 days"
    )

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

        if self.user:
            self.fields['category'].queryset = Category.objects.filter(user=self.user)
            self.fields['location'].queryset = Location.objects.filter(user=self.user)
            self.fields['program'].queryset = Program.objects.filter(user=self.user)
            self.fields['office'].queryset = Office.objects.filter(user=self.user)
            self.fields['tender'].queryset = Tender.objects.filter(user=self.user)


class BulkTenderAssignmentForm(forms.Form):
    """Form for bulk assignment of items to tender"""
    items = forms.ModelMultipleChoiceField(
        queryset=InventoryItem.objects.none(),
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'form-check-input'}),
        required=True,
        label="Select items"
    )
    tender = forms.ModelChoiceField(
        queryset=Tender.objects.none(),
        widget=forms.Select(attrs={
            'class': FORM_INPUT + ' select2-style',
            'data-placeholder': 'Select tender'
        }),
        required=True
    )
    default_reserve_price = forms.DecimalField(
        max_digits=15,
        decimal_places=2,
        required=False,
        widget=forms.NumberInput(attrs={
            'class': FORM_INPUT,
            'step': '0.01',
            'placeholder': 'Default reserve price (optional)'
        }),
        help_text="This will be applied to all selected items"
    )
    default_conditions = forms.CharField(
        widget=forms.Textarea(attrs={
            'class': FORM_INPUT,
            'placeholder': 'Default conditions for all selected items...',
            'rows': 3
        }),
        required=False,
        help_text="These conditions will be applied to all selected items"
    )

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

        if self.user:
            self.fields['items'].queryset = InventoryItem.objects.filter(
                user=self.user,
                is_tender_eligible=True,
                tender_status='NOT_ON_TENDER'
            )
            self.fields['tender'].queryset = Tender.objects.filter(
                user=self.user,
                status__in=['DRAFT', 'PUBLISHED', 'OPEN']
            )


class TenderReportForm(forms.Form):
    """Form for generating tender reports"""
    REPORT_TYPE_CHOICES = [
        ('summary', 'Summary Report'),
        ('detailed', 'Detailed Report'),
        ('financial', 'Financial Report'),
        ('items', 'Items Report'),
    ]

    report_type = forms.ChoiceField(
        choices=REPORT_TYPE_CHOICES,
        widget=forms.Select(attrs={
            'class': FORM_INPUT + ' select2-style'
        }),
        label="Report Type"
    )
    tender = forms.ModelChoiceField(
        queryset=Tender.objects.none(),
        required=False,
        widget=forms.Select(attrs={
            'class': FORM_INPUT + ' select2-style',
            'data-placeholder': 'Select specific tender (optional)'
        }),
        help_text="Leave blank to include all tenders"
    )
    date_from = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={
            'type': 'date',
            'class': FORM_INPUT
        }),
        label="From Date"
    )
    date_to = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={
            'type': 'date',
            'class': FORM_INPUT
        }),
        label="To Date"
    )
    status_filter = forms.MultipleChoiceField(
        choices=Tender.TENDER_STATUS_CHOICES,
        required=False,
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'form-check-input'}),
        label="Include tender statuses"
    )

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

        if self.user:
            self.fields['tender'].queryset = Tender.objects.filter(user=self.user)


class QuickTenderCreateForm(forms.ModelForm):
    """Simplified form for quick tender creation"""
    class Meta:
        model = Tender
        fields = [
            'tender_number', 'title', 'bid_closing_date',
            'tender_authority', 'contact_email'
        ]
        widgets = {
            'tender_number': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Tender Number'
            }),
            'title': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Tender Title'
            }),
            'bid_closing_date': forms.DateInput(attrs={
                'type': 'date',
                'class': FORM_INPUT
            }),
            'tender_authority': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Tender Authority'
            }),
            'contact_email': forms.EmailInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Contact Email'
            }),
        }

    def clean_bid_closing_date(self):
        closing_date = self.cleaned_data.get('bid_closing_date')
        if closing_date and closing_date <= date.today():
            raise ValidationError("Bid closing date must be in the future")
        return closing_date

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

    def save(self, commit=True):
        obj = super().save(commit=False)
        if self.user:
            obj.user = self.user
        # Set default values for required fields
        obj.publication_date = date.today()
        obj.bid_opening_date = obj.bid_closing_date
        if commit:
            obj.save()
        return obj


class ItemTenderEligibilityForm(forms.Form):
    """Form for updating tender eligibility of multiple items"""
    items = forms.ModelMultipleChoiceField(
        queryset=InventoryItem.objects.none(),
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'form-check-input'}),
        required=True,
        label="Select items"
    )
    is_tender_eligible = forms.BooleanField(
        required=False,
        widget=forms.CheckboxInput(attrs={
            'class': 'form-check-input'
        }),
        label="Mark as tender eligible"
    )
    tender_conditions = forms.CharField(
        widget=forms.Textarea(attrs={
            'class': FORM_INPUT,
            'placeholder': 'Tender conditions for selected items...',
            'rows': 3
        }),
        required=False,
        help_text="These conditions will be applied to all selected items"
    )

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

        if self.user:
            self.fields['items'].queryset = InventoryItem.objects.filter(
                user=self.user,
                is_deleted=False,
                quantity__gt=0
            )

from django import forms
from django.core.validators import MinValueValidator

from .models import InventoryItem, InventoryTransaction


class InventoryTransactionForm(forms.ModelForm):
    """Form for creating and editing inventory transactions"""
    
    class Meta:
        model = InventoryTransaction
        fields = ['item', 'transaction_type', 'quantity', 'unit_cost', 'transaction_date', 'note']
        widgets = {
            'transaction_date': forms.DateInput(attrs={'type': 'date'}),
            'note': forms.Textarea(attrs={'rows': 3}),
            'unit_cost': forms.NumberInput(attrs={'step': '0.01', 'min': '0'}),
            'quantity': forms.NumberInput(attrs={'min': '1'}),
        }
    
    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        
        if self.user:
            # Filter items to only show user's items
            self.fields['item'].queryset = InventoryItem.objects.filter(
                user=self.user, 
                is_deleted=False
            ).select_related('category', 'unit')
            self.fields['item'].empty_label = "Select an item..."
        
        # Make fields required
        self.fields['item'].required = True
        self.fields['transaction_type'].required = True
        self.fields['quantity'].required = True
        self.fields['unit_cost'].required = True
        
    def clean_quantity(self):
        quantity = self.cleaned_data.get('quantity')
        if quantity and quantity <= 0:
            raise forms.ValidationError("Quantity must be greater than zero.")
        return quantity
    
    def clean_unit_cost(self):
        unit_cost = self.cleaned_data.get('unit_cost')
        if unit_cost is not None and unit_cost < 0:
            raise forms.ValidationError("Unit cost cannot be negative.")
        return unit_cost
    
    def clean(self):
        cleaned_data = super().clean()
        transaction_type = cleaned_data.get('transaction_type')
        item = cleaned_data.get('item')
        quantity = cleaned_data.get('quantity')
        
        if transaction_type and item and quantity:
            # For sales and disposals, check if there's enough stock
            if transaction_type in ['SALE', 'DISPOSAL', 'TENDER_SALE']:
                if quantity > item.quantity:
                    raise forms.ValidationError({
                        'quantity': f"Cannot {transaction_type.lower()} {quantity} units. Only {item.quantity} units available."
                    })
        
        return cleaned_data


class TransactionSearchForm(forms.Form):
    """Form for searching and filtering transactions"""
    
    TRANSACTION_TYPE_CHOICES = [('', 'All Types')] + InventoryTransaction.TRANSACTION_TYPE_CHOICES
    
    item = forms.ModelChoiceField(
        queryset=InventoryItem.objects.none(),
        empty_label="All Items",
        required=False
    )
    transaction_type = forms.ChoiceField(
        choices=TRANSACTION_TYPE_CHOICES,
        required=False
    )
    start_date = forms.DateField(
        widget=forms.DateInput(attrs={'type': 'date'}),
        required=False
    )
    end_date = forms.DateField(
        widget=forms.DateInput(attrs={'type': 'date'}),
        required=False
    )
    min_amount = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=0,
        required=False,
        widget=forms.NumberInput(attrs={'step': '0.01'})
    )
    max_amount = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=0,
        required=False,
        widget=forms.NumberInput(attrs={'step': '0.01'})
    )
    search = forms.CharField(
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={'placeholder': 'Search by item name, SKU, or note...'})
    )
    
    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        
        if self.user:
            self.fields['item'].queryset = InventoryItem.objects.filter(
                user=self.user, 
                is_deleted=False
            ).select_related('category')


class BulkTransactionForm(forms.Form):
    """Form for bulk transaction operations"""
    
    csv_file = forms.FileField(
        help_text="Upload a CSV file with columns: item_sku, transaction_type, quantity, unit_cost, transaction_date, note"
    )
    default_transaction_type = forms.ChoiceField(
        choices=InventoryTransaction.TRANSACTION_TYPE_CHOICES,
        help_text="Default transaction type if not specified in CSV"
    )
    skip_duplicates = forms.BooleanField(
        initial=True,
        help_text="Skip duplicate transactions (same item, type, date)"
    )
