from cProfile import label

from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.forms import widgets
from django.urls import reverse_lazy
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from phonenumbers import is_valid_number, parse
from phonenumbers.phonenumberutil import NumberParseException

# from django_quill.forms import QuillWidget  # Add this import
from tinymce.widgets import TinyMCE

from .models import (
    Appointment,
    AuditTrail,
    Diagnosis,
    Dispensation,
    Drug,
    DrugBatch,
    MedicalConsumption,
    PatientProfile,
    Prescription,
    PrescriptionItem,
    Specialization,
    StaffProfile,
    StockAlert,
    Supplier,
)

FORM_INPUT = 'form-control'
SELECT2_CLASS = 'select2-style'

class DrugForm(forms.ModelForm):
    class Meta:
        model = Drug
        fields = ['img','name', 'brand_name', 'form', 'description', 'price', 'expiry_date', 
                'manufacturer', 'low_stock_threshold', 'atc_code']
        widgets = {
            'img': forms.FileInput(attrs={'class': FORM_INPUT}),
            'name': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Generic Name'}),
            'brand_name': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Brand Name'}),
            'form': forms.Select(attrs={'class': FORM_INPUT + ' select2-style'}),
            'description': forms.Textarea(attrs={'class': FORM_INPUT, 'rows': 3, 'placeholder': 'Drug description'}),
            'price': forms.NumberInput(attrs={
                'class': FORM_INPUT,
                'step': '0.01',
                'placeholder': '0.00'
            }),
            'expiry_date': forms.DateInput(attrs={
                'type': 'date',
                'class': FORM_INPUT,
                'placeholder': 'Select expiry date'
            }),
            'manufacturer': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Manufacturer'}),
            'low_stock_threshold': forms.NumberInput(attrs={
                'class': FORM_INPUT,
                'min': '1',
                'placeholder': 'Minimum stock level'
            }),
            'atc_code': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'ATC Code (e.g., A01AA01)'
            }),
        }

    def clean_atc_code(self):
        atc_code = self.cleaned_data.get('atc_code')
        if atc_code and not atc_code.upper().startswith(tuple('ABCDGHJLMNPRSV')):
            raise forms.ValidationError("Invalid ATC code format. Must start with a valid ATC class letter.")
        return atc_code


class StaffProfileForm(forms.ModelForm):
    class Meta:
        model = StaffProfile
        fields = ['user', 'staff_type', 'license_number', 'hire_date', 'department', 'is_active']
        widgets = {
            'user': forms.Select(attrs={'class': FORM_INPUT + ' select2-style'}),
            'staff_type': forms.Select(attrs={'class': FORM_INPUT + ' select2-style'}),
            'license_number': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'License number'}),
            'hire_date': forms.DateInput(attrs={'type': 'date', 'class': FORM_INPUT}),
            'department': forms.Select(attrs={'class': FORM_INPUT + ' select2-style'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'checkbox'}),
        }

    def __init__(self, *args, **kwargs):
        self.request = kwargs.pop('request', None)
        super().__init__(*args, **kwargs)
        
        # Only show active users without existing staff profiles
        user_queryset = get_user_model().objects.filter(is_active=True)
        
        if self.instance and self.instance.pk:
            # Editing existing instance - show current user
            self.fields['user'].queryset = user_queryset
            self.fields['user'].disabled = True
        else:
            # For new instances - exclude users with existing staff profiles
            self.fields['user'].queryset = user_queryset.exclude(
                pharmacy_staff_profile__isnull=False
            )
            # Make user field required only when creating new staff
            self.fields['user'].required = True
        
        # Add conditional requirements
        self.fields['license_number'].required = False
        
        # If initial staff_type is set, make the field read-only
        if 'staff_type' in self.initial:
            self.fields['staff_type'].widget.attrs['readonly'] = True
            self.fields['staff_type'].widget.attrs['class'] = 'form-control bg-light'
        
        # Hide user field if we're creating staff for a specific user (passed via GET)
        if self.request and self.request.GET.get('user_id'):
            self.fields['user'].widget = forms.HiddenInput()
            self.fields['user'].initial = self.request.GET.get('user_id')
        
    def clean(self):
        cleaned_data = super().clean()
        staff_type = cleaned_data.get('staff_type')
        license_number = cleaned_data.get('license_number')
        
        # License number required for certain staff types
        if staff_type in ['PHARMACIST', 'DOCTOR', 'NURSE'] and not license_number:
            self.add_error('license_number', 
                        f"{staff_type}s must have a license number")
        
        # Validate user if we're creating new staff
        if not self.instance.pk:
            user = cleaned_data.get('user')
            if user and hasattr(user, 'pharmacy_staff_profile'):
                self.add_error('user', 'This user already has a staff profile')
        
        return cleaned_data


class StaffUpdateForm(forms.ModelForm):
    class Meta:
        model = StaffProfile
        fields = ['staff_type', 'license_number', 'hire_date', 'department', 'bio', 'is_active']
        widgets = {
            'staff_type': forms.Select(attrs={'class': FORM_INPUT + ' select2-style'}),
            'license_number': forms.TextInput(attrs={'class': FORM_INPUT}),
            'hire_date': forms.DateInput(attrs={'type': 'date', 'class': FORM_INPUT}),
            'department': forms.Select(attrs={'class': FORM_INPUT + ' select2-style'}),
            'bio': forms.Textarea(attrs={'class': FORM_INPUT, 'rows': 3}),
            'is_active': forms.CheckboxInput(attrs={'class': 'checkbox'}),
        }

    def __init__(self, *args, **kwargs):
        # Don't pop 'user' here since we're not using it
        super().__init__(*args, **kwargs)
        
        # Add a display-only user field
        if self.instance and hasattr(self.instance, 'user'):
            self.fields['user_info'] = forms.CharField(
                initial=self.instance.user.get_full_name() or self.instance.user.username,
                widget=forms.TextInput(attrs={
                    'class': FORM_INPUT,
                    'readonly': 'readonly'
                }),
                required=False,
                label="Associated User"
            )

    def clean(self):
        cleaned_data = super().clean()
        staff_type = cleaned_data.get('staff_type')
        license_number = cleaned_data.get('license_number')
        
        if staff_type in ['PHARMACIST', 'DOCTOR', 'NURSE'] and not license_number:
            self.add_error('license_number', 
                        f"{staff_type}s must have a license number")
        return cleaned_data


class DrugBatchForm(forms.ModelForm):
    class Meta:
        model = DrugBatch
        fields = ['drug', 'batch_number', 'batch_name', 'supplier', 'manufacturing_date', 
                'expiration_date', 'unit_price', 'initial_quantity']
        widgets = {
            'drug': forms.Select(attrs={'class': FORM_INPUT + ' select2-style'}),
            'batch_number': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Batch number'}),
            'batch_name': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Optional display name'}),
            'supplier': forms.Select(attrs={'class': FORM_INPUT + ' select2-style'}),
            'manufacturing_date': forms.DateInput(attrs={
                'type': 'date',
                'class': FORM_INPUT
            }),
            'expiration_date': forms.DateInput(attrs={
                'type': 'date',
                'class': FORM_INPUT
            }),
            'unit_price': forms.NumberInput(attrs={
                'class': FORM_INPUT,
                'step': '0.01',
                'placeholder': '0.00'
            }),
            'initial_quantity': forms.NumberInput(attrs={
                'class': FORM_INPUT,
                'min': '1',
                'placeholder': 'Quantity received'
            }),
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        
        if self.user and self.user.is_authenticated:
            self.fields['drug'].queryset = Drug.objects.all()
            self.fields['supplier'].queryset = Supplier.objects.filter(user=self.user)

    def clean(self):
        cleaned_data = super().clean()
        manufacturing_date = cleaned_data.get('manufacturing_date')
        expiration_date = cleaned_data.get('expiration_date')
        
        if manufacturing_date and expiration_date and manufacturing_date > expiration_date:
            raise forms.ValidationError("Manufacturing date cannot be after expiration date")
        
        return cleaned_data


class PrescriptionForm(forms.ModelForm):
    class Meta:
        model = Prescription
        fields = ['appointment', 'patient', 'prescriber', 'diagnosis', 'notes', 'medication']
        widgets = {
            'appointment': forms.Select(attrs={'class': FORM_INPUT + ' select2-style'}),
            'patient': forms.Select(attrs={'class': FORM_INPUT + ' select2-style'}),
            'prescriber': forms.Select(attrs={'class': FORM_INPUT + ' select2-style'}),
            'diagnosis': forms.Textarea(attrs={ 'rows': 3, 'class': FORM_INPUT, }),
            'notes': forms.Textarea(attrs={'rows': 3, 'class': FORM_INPUT,}),
            'medication': forms.Textarea(attrs={'rows': 3, 'class': FORM_INPUT,}),
        }

    def __init__(self, *args, **kwargs):
        self.appointment = kwargs.pop('appointment', None)
        self.prescriber = kwargs.pop('prescriber', None)
        super().__init__(*args, **kwargs)
        
        if self.appointment:
            # Make these fields readonly when coming from appointment
            self.fields['appointment'].disabled = True
            self.fields['patient'].disabled = True
            self.fields['prescriber'].disabled = True
            
            # Set initial values
            self.initial['appointment'] = self.appointment
            self.initial['patient'] = self.appointment.patient
            self.initial['prescriber'] = self.appointment.doctor
            
        elif self.prescriber:
            # If not from appointment but has prescriber (manual creation)
            self.initial['prescriber'] = self.prescriber

    def clean(self):
        cleaned_data = super().clean()
        
        # Validate appointment relationship if provided
        appointment = cleaned_data.get('appointment')
        patient = cleaned_data.get('patient')
        prescriber = cleaned_data.get('prescriber')
        
        if appointment and patient and appointment.patient != patient:
            raise ValidationError({
                'patient': "Patient must match appointment patient"
            })
            
        if appointment and prescriber and appointment.doctor != prescriber:
            raise ValidationError({
                'prescriber': "Prescriber must match appointment doctor"
            })
            
        if hasattr(self.instance, 'date_prescribed'):  # Check if field exists
            if self.instance.date_prescribed and self.instance.date_prescribed > timezone.now():
                raise ValidationError({
                    'date_prescribed': 'Prescription date cannot be in the future'
                })
            
        return cleaned_data


class PrescriptionItemForm(forms.ModelForm):
    custom_dosage = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={
            'class': FORM_INPUT,
            'placeholder': 'Enter custom dosage'
        })
    )

    class Meta:
        model = PrescriptionItem
        fields = ['drug', 'dosage', 'frequency', 'instructions', 'duration_days']
        widgets = {
            'drug': forms.Select(attrs={'class': FORM_INPUT + ' select2-style'}),
            'dosage': forms.Select(attrs={'class': FORM_INPUT}),
            'frequency': forms.Select(attrs={'class': FORM_INPUT}),
            'instructions': forms.Textarea(attrs={
                'class': FORM_INPUT,
                'rows': 2,
                'placeholder': 'Special instructions'
            }),
            'duration_days': forms.NumberInput(attrs={
                'class': FORM_INPUT,
                'min': '1',
                'max': '365',
                'placeholder': 'Duration in days'
            }),
        }

    def clean(self):
        cleaned_data = super().clean()
        dosage = cleaned_data.get('dosage')
        custom_dosage = cleaned_data.get('custom_dosage')
        
        if dosage == 'custom' and not custom_dosage:
            raise forms.ValidationError({
                'custom_dosage': "Custom dosage is required when selecting custom dosage"
            })
        elif dosage != 'custom' and custom_dosage:
            raise forms.ValidationError({
                'custom_dosage': "Custom dosage should only be filled when dosage is set to custom"
            })
        
        return cleaned_data


class DispensationForm(forms.ModelForm):
    class Meta:
        model = Dispensation
        fields = ['prescription_item', 'batch', 'quantity', 'notes']
        widgets = {
            'prescription_item': forms.Select(attrs={
                'class': FORM_INPUT + ' select2-style',
                'data-placeholder': 'Select prescription item'
            }),
            'batch': forms.Select(attrs={
                'class': FORM_INPUT + ' select2-style',
                'data-placeholder': 'Select batch'
            }),
            'quantity': forms.NumberInput(attrs={
                'class': FORM_INPUT,
                'min': '1',
                'placeholder': 'Quantity to dispense'
            }),
            'notes': forms.Textarea(attrs={
                'class': FORM_INPUT,
                'rows': 2,
                'placeholder': 'Dispensation notes'
            }),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        
        # Filter batches based on the selected prescription item
        if 'prescription_item' in self.data:
            try:
                prescription_item_id = int(self.data.get('prescription_item'))
                self.fields['batch'].queryset = DrugBatch.objects.filter(
                    drug=PrescriptionItem.objects.get(id=prescription_item_id).drug,
                    is_expired=False,
                    remaining_quantity__gt=0
                ).order_by('expiration_date')
            except (ValueError, TypeError):
                pass
        elif self.instance.pk:
            self.fields['batch'].queryset = DrugBatch.objects.filter(
                drug=self.instance.prescription_item.drug,
                is_expired=False,
                remaining_quantity__gt=0
            ).order_by('expiration_date')

        # Set the dispensed_by field to the current user if available
        if user and hasattr(user, 'pharmacy_staff_profile'):
            self.fields['dispensed_by'].initial = user.pharmacy_staff_profile
            self.fields['dispensed_by'].widget = forms.HiddenInput()

    def clean_quantity(self):
        quantity = self.cleaned_data.get('quantity')
        batch = self.cleaned_data.get('batch')
        
        if batch and quantity and quantity > batch.remaining_quantity:
            raise forms.ValidationError(
                f"Insufficient stock. Only {batch.remaining_quantity} available in this batch."
            )
        return quantity

    def clean(self):
        cleaned_data = super().clean()
        batch = cleaned_data.get('batch')
        prescription_item = cleaned_data.get('prescription_item')
        
        if batch and prescription_item and batch.drug != prescription_item.drug:
            raise forms.ValidationError({
                'batch': "Selected batch doesn't match the prescribed drug."
            })
        
        return cleaned_data


class PatientProfileForm(forms.ModelForm):
    class Meta:
        model = PatientProfile
        fields = ['user', 'medical_record_number', 'emergency_contact', 
                'insurance_number', 'blood_type', 'allergies', 
                'address_line', 'village', 'postal_address', 'details']
        widgets = {
            'user': forms.Select(attrs={'class': FORM_INPUT + ' select2-style'}),
            'medical_record_number': forms.TextInput(attrs={'class': FORM_INPUT}),
            'emergency_contact': forms.TextInput(attrs={'class': FORM_INPUT}),
            'insurance_number': forms.TextInput(attrs={'class': FORM_INPUT}),
            'blood_type': forms.Select(attrs={'class': FORM_INPUT + ' select2-style'}),
            'allergies': forms.Textarea(attrs={'class': FORM_INPUT, 'rows': 3}),
            'address_line': forms.TextInput(attrs={'class': FORM_INPUT}),
            'village': forms.Select(attrs={'class': FORM_INPUT + ' select2-style'}),
            'postal_address': forms.Textarea(attrs={'class': FORM_INPUT, 'rows': 2}),
            'details': TinyMCE(attrs={'cols': 80, 'rows': 30}),
        }

    def __init__(self, *args, **kwargs):
        self.request = kwargs.pop('request', None)
        super().__init__(*args, **kwargs)
        
        # Only show active users without existing patient profiles
        user_queryset = get_user_model().objects.filter(is_active=True)
        
        if self.instance and self.instance.pk:
            # Editing existing instance - show current user
            self.fields['user'].queryset = user_queryset
            self.fields['user'].disabled = True
        else:
            # For new instances - exclude users with existing patient profiles
            self.fields['user'].queryset = user_queryset.exclude(
                patient_profile__isnull=False
            )

    def clean_medical_record_number(self):
        medical_record_number = self.cleaned_data.get('medical_record_number')
        if medical_record_number and not medical_record_number.startswith('MRN-'):
            raise forms.ValidationError(
                'Medical record numbers must start with "MRN-"'
            )
        return medical_record_number


class AppointmentForm(forms.ModelForm):
    class Meta:
        model = Appointment
        exclude = ['created_by', 'updated_by', 'created_at', 'updated_at']  # These will be set automatically
        widgets = {
            'appointment_date': forms.DateTimeInput(attrs={'type': 'datetime-local'}),
            'reason': forms.Textarea(attrs={'rows': 3}),
            'notes': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        
        # Limit doctor choices to active doctors
        self.fields['doctor'].queryset = StaffProfile.objects.filter(
            staff_type='DOCTOR',
            is_active=True
        ).select_related('user')
        
        # If user is a doctor, set initial doctor to themselves
        if self.user and hasattr(self.user, 'pharmacy_staff_profile') and self.user.pharmacy_staff_profile.staff_type == 'DOCTOR':
            self.fields['doctor'].initial = self.user.pharmacy_staff_profile
            self.fields['doctor'].disabled = True
            
    def save(self, commit=True):
        instance = super().save(commit=False)
        if not instance.pk:  # Only for new instances
            instance.created_by = self.user
        instance.updated_by = self.user
        if commit:
            instance.save()
        return instance

    def clean(self):
        cleaned_data = super().clean()
        
        # Additional validation can be added here
        appointment_date = cleaned_data.get('appointment_date')
        duration = cleaned_data.get('duration', 30)
        
        if appointment_date and appointment_date < timezone.now():
            raise ValidationError({'appointment_date': 'Appointment date cannot be in the past'})
            
        return cleaned_data


class AppointmentStatusForm(forms.ModelForm):
    class Meta:
        model = Appointment
        fields = ['status', 'notes']
        widgets = {
            'status': forms.Select(attrs={'class': FORM_INPUT + ' select2-style'}),
            'notes': forms.Textarea(attrs={'rows': 3, 'class': FORM_INPUT}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        # Limit status choices based on current status
        current_status = self.instance.status if self.instance else None
        
        if current_status == 'SCHEDULED':
            self.fields['status'].choices = [
                ('ARRIVED', 'Patient Arrived'),
                ('CANCELED', 'Canceled'),
            ]
        elif current_status == 'ARRIVED':
            self.fields['status'].choices = [
                ('IN_PROGRESS', 'In Progress'),
                ('CANCELED', 'Canceled'),
            ]
        elif current_status == 'IN_PROGRESS':
            self.fields['status'].choices = [
                ('COMPLETED', 'Completed'),
            ]
        else:
            self.fields['status'].disabled = True


class StockAlertForm(forms.ModelForm):
    class Meta:
        model = StockAlert
        fields = '__all__'
        widgets = {
            'drug': forms.Select(attrs={'class': FORM_INPUT + ' select2-style'}),
            'threshold': forms.NumberInput(attrs={
                'class': FORM_INPUT,
                'min': '1',
                'placeholder': 'Stock threshold'
            }),
        }


class StockAlertUpdateForm(forms.ModelForm):
    class Meta:
        model = StockAlert
        fields = '__all__'
        widgets = {
            'drug': forms.Select(attrs={'class': FORM_INPUT + ' select2-style'}),
            'threshold': forms.NumberInput(attrs={
                'class': FORM_INPUT,
                'min': '1',
                'placeholder': 'Stock threshold'
            }),
        }


class StockAlertDeleteForm(forms.ModelForm):
    class Meta:
        model = StockAlert
        fields = '__all__'


class StockAlertConfirmDeleteForm(forms.ModelForm):
    class Meta:
        model = StockAlert
        fields = '__all__'
        widgets = {
            'drug': forms.Select(attrs={'class': FORM_INPUT + ' select2-style'}),
            'threshold': forms.NumberInput(attrs={
                'class': FORM_INPUT,
                'min': '1',
                'placeholder': 'Stock threshold'
            }),
        }


class SpecializationForm(forms.ModelForm):
    class Meta:
        model = Specialization
        fields = '__all__'
        widgets = {
            'name': forms.TextInput(attrs={'class': FORM_INPUT, 'placeholder': 'Specialization name'}),
        }


class SupplierForm(forms.ModelForm):
    class Meta:
        model = Supplier
        fields = ['name', 'address', 'contact']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Supplier name'
            }),
            'address': forms.Textarea(attrs={
                'class': FORM_INPUT,
                'rows': 3,
                'placeholder': 'Full address'
            }),
            'contact': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Contact phone number'
            }),
        }


class DiagnosisForm(forms.ModelForm):
    class Meta:
        model = Diagnosis
        fields = ['name', 'code', 'description']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Diagnosis Name'
            }),
            'code': forms.Select(attrs={
                'class': FORM_INPUT + ' select2-style',
                'placeholder': 'ICD Code (e.g., J18.9)'
            }),
            'description': forms.Textarea(attrs={
                'class': FORM_INPUT,
                'rows': 3,
                'placeholder': 'Description/Notes'
            }),
        }
        labels = {
            'name': _('Diagnosis Name'),
            'code': _('ICD Code'),
            'description': _('Description/Notes'),
        }

    def clean_name(self):
        name = self.cleaned_data['name']
        if Diagnosis.objects.filter(name__iexact=name).exclude(pk=self.instance.pk).exists():
            raise ValidationError(_("A diagnosis with this name already exists."))
        return name


class MedicalConsumptionForm(forms.ModelForm):
    class Meta:
        model = MedicalConsumption
        fields = [
            'consumption_date',
            'patient',
            'diagnosis',
            'drug',
            'custom_item_name',
            'unit_of_measure',
            'quantity',
            'prescriber_type',
            'prescriber',
            'administered_by_type',
            'administered_by',
            'health_facility',
            'notes',
        ]
        widgets = {
            'consumption_date': forms.DateInput(attrs={
                'type': 'date',
                'class': FORM_INPUT,
                'placeholder': 'Select consumption date'
            }),
            'patient': forms.Select(attrs={
                'class': FORM_INPUT + ' ' + SELECT2_CLASS,
                'data-placeholder': 'Select patient'
            }),
            'diagnosis': forms.Select(attrs={
                'class': FORM_INPUT + ' ' + SELECT2_CLASS,
                'data-placeholder': 'Select diagnosis'
            }),
            'drug': forms.Select(attrs={
                'class': FORM_INPUT + ' ' + SELECT2_CLASS,
                'data-placeholder': 'Select drug'
            }),
            'custom_item_name': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Custom item name (if drug not selected)'
            }),
            'unit_of_measure': forms.Select(attrs={
                'class': FORM_INPUT + ' ' + SELECT2_CLASS,
                'data-placeholder': 'Select unit'
            }),
            'quantity': forms.NumberInput(attrs={
                'class': FORM_INPUT,
                'min': '0.01',
                'step': '0.01',
                'placeholder': 'Quantity consumed'
            }),
            'prescriber_type': forms.Select(attrs={
                'class': FORM_INPUT + ' ' + SELECT2_CLASS,
                'data-placeholder': 'Select prescriber type'
            }),
            'prescriber': forms.Select(attrs={
                'class': FORM_INPUT + ' ' + SELECT2_CLASS,
                'data-placeholder': 'Select prescriber',
                'disabled': 'disabled'
            }),
            'administered_by_type': forms.Select(attrs={
                'class': FORM_INPUT + ' ' + SELECT2_CLASS,
                'data-placeholder': 'Select admin type'
            }),
            'administered_by': forms.Select(attrs={
                'class': FORM_INPUT + ' ' + SELECT2_CLASS,
                'data-placeholder': 'Select staff'
            }),
            'health_facility': forms.TextInput(attrs={
                'class': FORM_INPUT,
                'placeholder': 'Health facility name'
            }),
            'notes': forms.Textarea(attrs={
                'class': FORM_INPUT,
                'rows': 3,
                'placeholder': 'Additional notes'
            }),
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        
        # Set initial values for staff-related fields if user is staff
        if self.user and hasattr(self.user, 'pharmacy_staff_profile'):
            staff_profile = self.user.pharmacy_staff_profile
            self.fields['administered_by_type'].initial = staff_profile.staff_type
            self.fields['administered_by'].initial = staff_profile
            self.fields['health_facility'].initial = staff_profile.department or "Pharmacy"

        # Initialize querysets for dependent fields
        if self.instance and self.instance.pk:
            # Editing existing instance - set the appropriate querysets
            prescriber_type = self.instance.prescriber_type
            if prescriber_type:
                self.fields['prescriber'].queryset = StaffProfile.objects.filter(
                    staff_type=self._map_prescriber_type_to_staff_type(prescriber_type)
                )
            
            administered_by_type = self.instance.administered_by_type
            if administered_by_type:
                self.fields['administered_by'].queryset = StaffProfile.objects.filter(
                    staff_type=self._map_prescriber_type_to_staff_type(administered_by_type)
                )
        else:
            # For new instances, if we have initial data
            if 'administered_by_type' in self.initial:
                self.fields['administered_by'].queryset = StaffProfile.objects.filter(
                    staff_type=self._map_prescriber_type_to_staff_type(self.initial['administered_by_type'])
                )
            elif self.user and hasattr(self.user, 'pharmacy_staff_profile'):
                # Set initial queryset based on current user's staff type
                staff_profile = self.user.pharmacy_staff_profile
                self.fields['administered_by'].queryset = StaffProfile.objects.filter(
                    staff_type=staff_profile.staff_type
                )

        # Add custom attributes for JavaScript handling
        self.fields['prescriber_type'].widget.attrs.update({
            'data-dependent-field': 'id_prescriber',
            'data-url': reverse_lazy('pharmacy:filter_staff_by_type')
        })
        self.fields['administered_by_type'].widget.attrs.update({
            'data-dependent-field': 'id_administered_by',
            'data-url': reverse_lazy('pharmacy:filter_staff_by_type')
        })

    def _map_prescriber_type_to_staff_type(self, prescriber_type):
        """Map form prescriber_type to model staff_type"""
        type_mapping = {
            'MO': 'DOCTOR',
            'NO': 'NURSE',
            'HEO': 'PHARMACIST',
            'CHW': 'TECHNICIAN'
        }
        return type_mapping.get(prescriber_type, '')

    def clean(self):
        cleaned_data = super().clean()
        
        # Either drug or custom_item_name must be provided
        drug = cleaned_data.get('drug')
        custom_item_name = cleaned_data.get('custom_item_name')
        
        if not drug and not custom_item_name:
            raise ValidationError({
                'drug': _("Either select a drug or enter a custom item name."),
                'custom_item_name': _("Either select a drug or enter a custom item name.")
            })
        
        # If drug is selected, validate quantity against stock
        if drug:
            quantity = cleaned_data.get('quantity', 0)
            if quantity > drug.stock:
                raise ValidationError({
                    'quantity': _(
                        f"Insufficient stock. Only {drug.stock} available. "
                        f"Requested: {quantity}"
                    )
                })

        # Validate prescriber fields
        prescriber = cleaned_data.get('prescriber')
        prescriber_type = cleaned_data.get('prescriber_type')
        
        if prescriber_type and not prescriber:
            raise ValidationError({
                'prescriber': _("Please select a prescriber for the chosen type.")
            })
        
        if prescriber and prescriber_type:
            # Map model staff_type to form prescriber_type
            staff_type_mapping = {
                'DOCTOR': 'MO',
                'NURSE': 'NO',
                'PHARMACIST': 'HEO',
                'TECHNICIAN': 'CHW'
            }
            
            expected_prescriber_type = staff_type_mapping.get(prescriber.staff_type)
            if expected_prescriber_type != prescriber_type:
                raise ValidationError({
                    'prescriber_type': _(
                        f"Prescriber type doesn't match selected staff member. "
                        f"Selected staff is a {prescriber.get_staff_type_display()}, "
                        f"expected {dict(self.fields['prescriber_type'].choices).get(prescriber_type)}"
                    )
                })

        # Validate administrator fields
        administered_by = cleaned_data.get('administered_by')
        administered_by_type = cleaned_data.get('administered_by_type')
        
        if administered_by and administered_by_type:
            expected_admin_type = staff_type_mapping.get(administered_by.staff_type)
            if expected_admin_type != administered_by_type:
                raise ValidationError({
                    'administered_by_type': _(
                        f"Administered by type doesn't match selected staff member. "
                        f"Selected staff is a {administered_by.get_staff_type_display()}, "
                        f"expected {dict(self.fields['administered_by_type'].choices).get(administered_by_type)}"
                    )
                })

        return cleaned_data

    def clean_quantity(self):
        quantity = self.cleaned_data.get('quantity')
        if quantity and quantity <= 0:
            raise ValidationError(_("Quantity must be greater than zero."))
        return quantity



