import logging
import uuid
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from functools import partial
from io import BytesIO

import qrcode
from celery import shared_task
from dateutil.relativedelta import relativedelta
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AbstractUser, Group, Permission
from django.contrib.postgres.fields import ArrayField
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.core.files import File
from django.core.files.base import ContentFile
from django.core.validators import (
    FileExtensionValidator,
    MaxValueValidator,
    MinLengthValidator,
    MinValueValidator,
    RegexValidator,
)
from django.db import models, transaction

# Correct imports at the top of models.py
from django.db.models import (
    CheckConstraint,  # Sum imported here
    Count,
    F,
    Q,
    Sum,
    TextField,
    Value,
)
from django.db.models.functions import Concat, Lower, Now
from django.db.models.signals import post_delete, post_save, pre_save
from django.db.utils import DatabaseError
from django.dispatch import receiver
from django.http import HttpRequest
from django.urls import reverse, reverse_lazy
from django.utils import duration, timezone
from django.utils.module_loading import import_string
from django.utils.timezone import now
from django.utils.translation import gettext_lazy as _
from phonenumber_field.modelfields import PhoneNumberField
from phonenumbers import NumberParseException, parse

# from django_quill.fields import QuillField
from tinymce.models import HTMLField

from contract.models import CustomUser
from locations.models import LLGWard, Village
from pharmacy.validators import validate_pg_phone  #MaxFileSizeValidator

logger = logging.getLogger(__name__)

# Utility function for file size validation
# Enhanced file size validator with better error message
def MaxFileSizeValidator(max_size):
    def validate(value):
        if value.size > max_size:
            raise ValidationError(
                _("File size cannot exceed %s MB. Current file size is %s MB") % (
                    max_size / (1024 * 1024),
                    round(value.size / (1024 * 1024), 2)
                ))
    return validate

# Utility function for related names based on user type
def user_profile_related_name(user_type):
    return f"{user_type.lower()}_profile"


# Validation function for hire date
def validate_hire_date(value):
    if value > now().date():
        raise ValidationError(_("Hire date cannot be in the future."))


# Enhanced BaseProfile with better indexing

class BaseProfile(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)
    
    class Meta:
        abstract = True

# Mixin for QR code generation
class QRGeneratorMixin:
    """Mixin for generating QR codes"""
    QR_FILL_COLOR = "#003366"
    QR_BACK_COLOR = "white"
    QR_VERSION = 3
    QR_BOX_SIZE = 12
    QR_BORDER = 2

    def generate_qr_code(self, data=None, filename_prefix="staff_qr"):
        if not hasattr(self, 'qr_code'):
            raise ValueError("Model must have a 'qr_code' ImageField")

        qr = qrcode.QRCode(
            version=self.QR_VERSION,
            error_correction=qrcode.constants.ERROR_CORRECT_H,
            box_size=self.QR_BOX_SIZE,
            border=self.QR_BORDER,
        )
        qr.add_data(data or self.get_absolute_url())
        qr.make(fit=True)

        img = qr.make_image(fill_color=self.QR_FILL_COLOR, back_color=self.QR_BACK_COLOR)
        buffer = BytesIO()
        img.save(buffer, format="PNG")

        filename = f"{filename_prefix}_{self.pk}.png"
        self.qr_code.save(filename, File(buffer), save=False)


class Specialization(models.Model):
    """Medical specialization for doctors"""
    name = models.CharField(max_length=100, unique=True)
    code = models.CharField(max_length=10, unique=True)

    def __str__(self):
        return self.name


class StaffProfile(models.Model, QRGeneratorMixin):
    STAFF_TYPE_CHOICES = [
        ('ADMIN', _('Admin')),
        ('DOCTOR', _('Doctor')),
        ('NURSE', _('Nurse')),
        ('PHARMACIST', _('Pharmacist')),
        ('TECHNICIAN', _('Pharmacy Technician')),
        ('CLERK', _('Pharmacy Clerk')),
    ]
    
    DEPARTMENT_CHOICES = [
        ('PHARMACY', _('Pharmacy')),
        ('LAB', _('Laboratory')),
        ('OPD', _('Outpatient Department')),
        ('IPD', _('Inpatient Department')),
        ('ADMIN', _('Administration')),
    ]
    
    user = models.OneToOneField(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='pharmacy_staff_profile',
        verbose_name=_("System User")
    )
    staff_type = models.CharField(
        max_length=15,
        choices=STAFF_TYPE_CHOICES,
        verbose_name=_("Staff Type")
    )
    license_number = models.CharField(
        max_length=50,
        unique=True,
        blank=True,
        null=True,
        verbose_name=_("License Number")
    )
    hire_date = models.DateField(
        verbose_name=_("Hire Date")
    )
    department = models.CharField(
        max_length=100,
        choices=DEPARTMENT_CHOICES,
        blank=True,
        verbose_name=_("Department")
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name=_("Active Status")
    )
    bio = models.TextField(
        blank=True,
        null=True,
        verbose_name=_("Biography")
    )
    qr_code = models.ImageField(
        upload_to='staff_qr_codes/',
        blank=True,
        null=True,
        verbose_name=_("QR Code")
    )
    created_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_staff_profiles',
        verbose_name=_("Created By")
    )
    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)

    class Meta:
        verbose_name = _("Staff Profile")
        verbose_name_plural = _("Staff Profiles")
        ordering = ['-hire_date']
        indexes = [
            models.Index(fields=['staff_type']),
            models.Index(fields=['department']),
            models.Index(fields=['is_active']),
            models.Index(fields=['license_number']),
        ]
        constraints = [
            models.CheckConstraint(
                check=Q(hire_date__lte=timezone.now()),
                name='hire_date_not_future'
            )
        ]

    def __str__(self):
        return f"{self.user.get_full_name()} ({self.get_staff_type_display()})"
    
    def get_absolute_url(self):
        return reverse('pharmacy:staff_detail', kwargs={'pk': self.pk})
    
    @property
    def years_of_service(self):
        if self.hire_date:
            return (timezone.now().date() - self.hire_date).days // 365
        return None
    
    def clean(self):
        if self.hire_date and self.hire_date > timezone.now().date():
            raise ValidationError({'hire_date': _('Hire date cannot be in the future.')})
        
        if self.staff_type == 'PHARMACIST' and not self.license_number:
            raise ValidationError({
                'license_number': _('Pharmacists must have a license number')
            })
        
        if self.staff_type == 'PHARMACIST' and self.license_number and not self.license_number.startswith('PHARM'):
            raise ValidationError({
                'license_number': _('Pharmacist license numbers must start with "PHARM"')
            })

    def save(self, *args, **kwargs):
        self.full_clean()
        is_new = self._state.adding
        
        super().save(*args, **kwargs)
        
        # Generate QR code if it doesn't exist
        if is_new and not self.qr_code:
            try:
                self.generate_qr_code()
                super().save(update_fields=['qr_code'])
            except Exception as e:
                import logging
                logger = logging.getLogger(__name__)
                logger.error(f"Failed to generate QR code for staff {self.pk}: {str(e)}")

    @classmethod
    def can_user_manage_staff(cls, user):
        """Check if user has permissions to manage staff"""
        return (
            user.is_superuser or 
            user.user_type in [CustomUser.UserType.ADMIN, CustomUser.UserType.HOD] or
            hasattr(user, 'pharmacy_staff_profile') and 
            user.pharmacy_staff_profile.staff_type in ['ADMIN', 'PHARMACIST']
        )


class PatientProfile(BaseProfile):
    user = models.OneToOneField(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='patient_profile'
    )
    medical_record_number = models.CharField(
        max_length=50,
        unique=True,
        verbose_name=_("Medical Record Number")
    )
    registration_number = models.CharField(
        max_length=20,
        unique=True,
        verbose_name=_("Registration Number"),
        validators=[
            RegexValidator(r'^[A-Z0-9]{8,20}$'),
            MinLengthValidator(8)
        ]
    )
    emergency_contact = PhoneNumberField(
        verbose_name=_("Emergency Contact"),
        null=True,
        blank=True
    )
    insurance_number = models.CharField(
        max_length=50,
        null=True,
        blank=True,
        verbose_name=_("Insurance Number")
    )
    details = HTMLField(blank=True)
    qr_code = models.ImageField(
        upload_to="qr_codes/",
        blank=True,
        null=True,
        verbose_name=_("QR Code")
    )
    address_line = models.CharField(
        max_length=255, 
        blank=True,
        verbose_name=_("Street Address")
    )
    village = models.ForeignKey(
        Village,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        default="Unknown Village",
        verbose_name=_("Village/Ward")
    )
    postal_address = models.CharField(
        max_length=100,
        blank=True,
        verbose_name=_("Postal Address")
    )
    cached_full_address = models.TextField(
        blank=True,
        editable=False,
        verbose_name=_("Full Address (Auto-generated)")
    )
    blood_type = models.CharField(
        max_length=3,
        blank=True,
        choices=[
            ('A+', 'A+'), ('A-', 'A-'),
            ('B+', 'B+'), ('B-', 'B-'),
            ('AB+', 'AB+'), ('AB-', 'AB-'),
            ('O+', 'O+'), ('O-', 'O-')
        ],
        verbose_name=_("Blood Type")
    )
    allergies = models.TextField(
        blank=True,
        verbose_name=_("Known Allergies")
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name=_("Active Status")
    )
    created_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_patient_profiles',
        verbose_name=_("Created By")
    )

    class Meta:
        verbose_name = _("Patient Profile")
        verbose_name_plural = _("Patient Profiles")
        
        permissions = [
            ('can_manage_patient', 'Can manage patient records'),
        ]

    def __str__(self):
        return f"{self.registration_number} - {self.user.get_full_name()}"

    def _generate_reg_number(self):
        return f"PAT-{timezone.now().year}-{uuid.uuid4().hex[:6].upper()}"

    def get_absolute_url(self):
        return reverse_lazy('pharmacy:patient_detail', kwargs={'pk': self.pk})
    
    def save(self, *args, **kwargs):
        # Generate registration number if not exists
        if not self.registration_number:
            self.registration_number = self._generate_reg_number()
        
        # Generate QR code if not exists
        if not self.qr_code:
            self._generate_qr_code()
        
        # Update cached address
        if self.village:
            address_parts = []
            if self.address_line:
                address_parts.append(self.address_line)
            if self.village:
                address_parts.append(str(self.village))
            self.cached_full_address = ", ".join(address_parts)
        
        super().save(*args, **kwargs)

    def _generate_qr_code(self):
        if not self.registration_number:
            return
            
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(f"PATIENT:{self.registration_number}")
        qr.make(fit=True)
        
        img = qr.make_image(fill_color="black", back_color="white")
        buffer = BytesIO()
        img.save(buffer, format="PNG")
        
        self.qr_code.save(
            f'qr_code_{self.registration_number}.png',
            ContentFile(buffer.getvalue()),
            save=False
        )

    @property
    def full_name(self):
        return self.user.get_full_name()


class Appointment(models.Model):
    STATUS_CHOICES = [
        ('SCHEDULED', 'Scheduled'),
        ('ARRIVED', 'Patient Arrived'),
        ('IN_PROGRESS', 'In Progress'),
        ('COMPLETED', 'Completed'),
        ('CANCELED', 'Canceled'),
        ('NO_SHOW', 'No Show'),
    ]
    
    PRIORITY_CHOICES = [
        ('ROUTINE', 'Routine'),
        ('URGENT', 'Urgent'),
        ('EMERGENCY', 'Emergency'),
    ]
    
    APPOINTMENT_TYPE_CHOICES = [
        ('CONSULTATION', 'Consultation'),
        ('FOLLOW_UP', 'Follow-up'),
        ('VACCINATION', 'Vaccination'),
        ('TEST', 'Test/Procedure'),
        ('OTHER', 'Other'),
    ]
    
    doctor = models.ForeignKey(
        StaffProfile, 
        on_delete=models.CASCADE, 
        related_name="appointments",
        limit_choices_to={'staff_type': 'DOCTOR'}
    )
    patient = models.ForeignKey(
        PatientProfile, 
        on_delete=models.PROTECT, 
        related_name="appointments")
    appointment_date = models.DateTimeField()
    duration = models.PositiveIntegerField(
        default=30,
        help_text="Duration in minutes",
        validators=[MinValueValidator(5), MinValueValidator(240)]
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='SCHEDULED'
    )
    priority = models.CharField(
        max_length=20,
        choices=PRIORITY_CHOICES,
        default='ROUTINE'
    )
    appointment_type = models.CharField(
        max_length=20,
        choices=APPOINTMENT_TYPE_CHOICES,
        default='CONSULTATION'
    )
    reason = models.TextField(
        blank=True,
        help_text="Reason for appointment"
    )
    notes = models.TextField(
        blank=True,
        help_text="Clinical notes"
    )
    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)
    created_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        related_name='created_appointments'
    )
    updated_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        related_name='updated_appointments'
    )
    
    class Meta:
        ordering = ['appointment_date']
        indexes = [
            models.Index(fields=['appointment_date']),
            models.Index(fields=['status']),
            models.Index(fields=['doctor', 'appointment_date']),
            models.Index(fields=['patient', 'appointment_date']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['doctor', 'appointment_date'],
                name='unique_doctor_appointment_time'
            )
        ]
        
    def __str__(self):
        return f"{self.patient.user.get_full_name()} with Dr. {self.doctor.user.get_full_name()} at {self.appointment_date.strftime('%Y-%m-%d %H:%M')}"

    def get_absolute_url(self):
        return reverse_lazy('pharmacy:appointment_detail', kwargs={'pk': self.pk})
    
    @property
    def end_time(self):
        return self.appointment_date + timedelta(minutes=self.duration)

    def clean(self):
        # Validate appointment time is during working hours (8am-5pm)
        if self.appointment_date.time() < time(8, 0) or self.appointment_date.time() > time(17, 0):
            raise ValidationError({'appointment_date': 'Appointments must be between 8:00 AM and 5:00 PM'})

        # Validate doctor is available
        if self.pk is None:  # Only for new appointments
            new_end = self.appointment_date + timedelta(minutes=self.duration)
            conflicting_appointments = Appointment.objects.filter(
                doctor=self.doctor,
                appointment_date__lt=new_end,
                appointment_date__gt=self.appointment_date - timedelta(minutes=self.duration)
            ).exclude(status__in=['CANCELED', 'COMPLETED'])
            
            if conflicting_appointments.exists():
                raise ValidationError({'appointment_date': 'Doctor already has an appointment at this time'})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def can_be_modified_by(self, user):
        """Check if user can modify this appointment"""
        if not user and hasattr(self, '_current_user_'):
            user = self._current_user
        if user.is_superuser:
            return True
            
        if hasattr(user, 'pharmacy_staff_profile'):
            staff = user.pharmacy_staff_profile
            return (staff == self.doctor) or (staff.staff_type in ['ADMIN', 'PHARMACIST'])
            
        return False

    def can_be_canceled(self):
        """Check if appointment can be canceled"""
        return self.status in ['SCHEDULED', 'ARRIVED']

    def mark_as_completed(self):
        """Mark appointment as completed"""
        if self.status != 'COMPLETED':
            self.status = 'COMPLETED'
            self.save(update_fields=['status'])
            return True
        return False


class Drug(models.Model):
    DRUG_FORM_CHOICES = (
        ('TAB', _('Tablet')),
        ('CAP', _('Capsule')),
        ('SYR', _('Syrup')),
        ('INJ', _('Injection')),
        ('CREAM', _('Topical Cream')),
        ('INHAL', _('Inhaler')),
        ('SUPP', _('Suppository')),
    )
    # Thumbnail Media
    img = models.ImageField(
        upload_to='drugs_img/',
        blank=True,
        null=True,
        default='drugs_img/default_avatar.svg',
        validators=[
            FileExtensionValidator(['png', 'jpg', 'jpeg']),
        ],
        verbose_name=_("Drug Image")
    )
    name = models.CharField(max_length=100, verbose_name=_("Generic Name"), db_index=True)
    brand_name = models.CharField(max_length=100, verbose_name=_("Brand Name"), db_index=True)
    form = models.CharField(max_length=5, choices=DRUG_FORM_CHOICES, verbose_name=_("Drug Form"))
    description = models.TextField(verbose_name=_("Description"))
    price = models.DecimalField(max_digits=10, decimal_places=2, verbose_name=_("Price"))
    expiry_date = models.DateField(verbose_name=_("Expiry Date"))
    manufacturer = models.CharField(max_length=100, verbose_name=_("Manufacturer"))
    stock = models.PositiveIntegerField(default=0, verbose_name=_("Stock"))
    low_stock_threshold = models.PositiveIntegerField(default=10)
    atc_code = models.CharField(
        max_length=7,
        validators=[RegexValidator(r'^[A-Z]\d{2}[A-Z]{2}\d{2}$')],
        verbose_name=_("ATC Code"),
        db_index=True
    )
    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)
    created_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        related_name='created_drugs'
    )
    updated_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        related_name='updated_drugs'
    )

    class Meta:
        ordering = ['name']
        constraints = [
            models.CheckConstraint(check=Q(expiry_date__gt=timezone.now()), name='valid_expiry_date')
        ]
        indexes = [
            models.Index(fields=['name', 'brand_name']),
            models.Index(fields=['manufacturer']),
            models.Index(fields=['expiry_date'], name='drug_expiry_idx')
        ]

    def __str__(self):
        return f"{self.brand_name} ({self.form})"
    
    @property
    def is_expired(self):
        return self.expiry_date < timezone.now().date()
    
    @property
    def expires_soon(self):
        return (self.expiry_date - timezone.now().date()) <= timedelta(days=30)
    
    @property
    def days_until_expiry(self):
        delta = self.expiry_date - timezone.now().date()
        return delta.days
    
    @property
    def expiry_status(self):
        if self.is_expired:
            return "expired"
        elif self.expires_soon:
            return "soon"
        return "valid"


class DrugComponent(models.Model):
    MEASUREMENT_UNITS = [
        ('mg', 'milligram'),
        ('g', 'gram'),
        ('ml', 'milliliter'),
    ]
    drug = models.ForeignKey(Drug, on_delete=models.CASCADE, related_name='components')
    active_ingredient = models.CharField(max_length=100)
    strength = models.DecimalField(max_digits=8, decimal_places=3)
    unit = models.CharField(max_length=5, choices=MEASUREMENT_UNITS)


class Supplier(models.Model):
    name = models.CharField(max_length=100, unique=True)
    address = models.TextField()
    contact = PhoneNumberField(validators=[validate_pg_phone])

    def __str__(self):
        return self.name


class DrugBatch(models.Model):
    drug = models.ForeignKey(Drug, on_delete=models.CASCADE, related_name='batches')
    batch_number = models.CharField(max_length=50, unique=True)
    batch_name = models.CharField(
    max_length=100,
    blank=True,
    verbose_name=_("Batch Display Name")
    )
    supplier = models.ForeignKey('Supplier', on_delete=models.PROTECT, related_name='drug_batches')
    manufacturing_date = models.DateField()
    expiration_date = models.DateField()
    unit_price = models.DecimalField(max_digits=8, decimal_places=2)
    initial_quantity = models.PositiveIntegerField(validators=[MinValueValidator(0)])
    remaining_quantity = models.PositiveIntegerField(default=0, validators=[MinValueValidator(0)])
    is_expired = models.BooleanField(default=False, db_index=True, verbose_name=_("Expired Status"))

    def save(self, *args, **kwargs):
        if not self.pk:
            self.remaining_quantity = self.initial_quantity
        if self.expiration_date < timezone.now().date():
            self.is_expired = True
        super().save(*args, **kwargs)

    def update_expiry_status(self):
        self.is_expired = self.expiration_date < timezone.now().date()
        self.save(update_fields=['is_expired'])

    # Enhanced DrugBatch with better constraints
    def clean(self):
        if self.manufacturing_date and self.manufacturing_date > timezone.now().date():
            raise ValidationError({'manufacturing_date': 'Manufacturing date cannot be in the future.'})
    
    class Meta:
        constraints = [
            # Remove the Now() constraint
            models.UniqueConstraint(
                fields=['drug', 'batch_number'], 
                name='unique_drug_batch'
            ),
            models.CheckConstraint(
                check=Q(expiration_date__gt=F('manufacturing_date')),
                name='expiration_after_manufacturing'
            ),
            models.CheckConstraint(
                check=Q(remaining_quantity__lte=F('initial_quantity')),
                name='remaining_lte_initial'
            ),
            models.CheckConstraint(
                check=Q(initial_quantity__gt=0),
                name='positive_initial_quantity'
            )
        ]
        indexes = [
            models.Index(fields=['expiration_date'], name='batch_expiry_idx'),
            models.Index(fields=['is_expired'], name='batch_expired_status_idx'),
            models.Index(fields=['drug', 'is_expired'], name='drug_expiry_status_idx'),
        ]

    def __str__(self):
        return f"Batch #: {self.batch_number}"

    @classmethod
    def get_expired_batches(cls):
        return cls.objects.filter(
            expiration_date__lt=timezone.now().date()
        ).select_related('drug')


class PrescriptionManager(models.Manager):
    def dispensed(self):
        return self.annotate(
            undispensed_count=Count('items', filter=Q(items__is_dispensed=False))
        ).filter(undispensed_count=0)
    
    def pending(self):
        return self.annotate(
            undispensed_count=Count('items', filter=Q(items__is_dispensed=False))
        ).filter(undispensed_count__gt=0)


class Prescription(models.Model):
    patient = models.ForeignKey(
        PatientProfile,
        on_delete=models.CASCADE,
        related_name='prescriptions'
    )
    prescriber = models.ForeignKey(
        StaffProfile,
        on_delete=models.PROTECT,
        related_name='prescriptions'
    )
    date_prescribed = models.DateTimeField(auto_now_add=True)
    diagnosis = models.TextField(verbose_name=_("Diagnosis"))
    notes = models.TextField(blank=True, verbose_name=_("Prescriber Notes"))

    appointment = models.ForeignKey(Appointment, on_delete=models.CASCADE, related_name="prescriptions")
    medication = models.TextField()
    
    objects = PrescriptionManager()
    
    def get_absolute_url(self):
        return reverse_lazy('prescription_detail', kwargs={'pk': self.pk})

    class Meta:
        ordering = ['-date_prescribed']

    @property
    def is_fully_dispensed(self):
        return not self.items.filter(is_dispensed=False).exists()
        
    @property
    def pending_items(self):
        return self.items.filter(is_dispensed=False)
        
    @property
    def dispensed_items(self):
        return self.items.filter(is_dispensed=True)


class PrescriptionItem(models.Model):
    DOSAGE_CHOICES = [
        ('1 tab', _('1 Tablet')),
        ('2 tabs', _('2 Tablets')),
        ('5ml', _('5 mL')),
        ('10ml', _('10 mL')),
        ('500mg', _('500 mg')),
        ('1g', _('1 g')),
        ('custom', _('Custom')),  # Allow custom inputs
    ]

    FREQUENCY_CHOICES = [
        ('od', 'Once daily'),
        ('bd', 'Twice daily'),
        ('tds', 'Three times daily'),
        ('qid', 'Four times daily'),
        ('q6h', 'Every 6 hours'),
    ]

    prescription = models.ForeignKey(
        Prescription,
        on_delete=models.CASCADE,
        related_name='items'
    )
    drug = models.ForeignKey(Drug, on_delete=models.PROTECT)
    dosage = models.CharField(max_length=100, choices=DOSAGE_CHOICES)
    custom_dosage = models.CharField(
        max_length=50, blank=True, 
        verbose_name=_("Custom Dosage")
    )
    frequency = models.CharField(max_length=50, choices=FREQUENCY_CHOICES)
    instructions = models.TextField(blank=True)

    duration_days = models.PositiveIntegerField(
        validators=[
            MinValueValidator(1),
            MaxValueValidator(365)
        ],
        verbose_name=_("Duration (days)")
    )

    is_dispensed = models.BooleanField(
    default=False,
    verbose_name=_("Dispensed Status")
    )
    
    @property
    def remaining_quantity(self):
        if not hasattr(self, '_remaining_quantity'):
            dispensed = self.dispensations.aggregate(
                total=Sum('quantity')
            )['total'] or 0
            self._remaining_quantity = max(0, self.quantity - dispensed)
        return self._remaining_quantity

    def clean(self):
        # Validate custom dosage
        if self.dosage == 'custom' and not self.custom_dosage:
            raise ValidationError("Custom dosage is required")
        
        # Validate drug stock
        if self.pk:  # On update
            original = PrescriptionItem.objects.get(pk=self.pk)
            if original.drug != self.drug or original.quantity != self.quantity:
                if self.drug.stock < self.quantity:
                    raise ValidationError(
                        f"Only {self.drug.stock} units available"
                    )
        elif self.drug.stock < self.quantity:  # On create
            raise ValidationError(
                f"Only {self.drug.stock} units available"
                )
        
        # Prevent changes to dispensed items
        if self.pk and PrescriptionItem.objects.filter(
            pk=self.pk, is_dispensed=True
        ).exists():
            raise ValidationError("Cannot modify dispensed items")

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class Dispensation(models.Model):
    prescription_item = models.ForeignKey('PrescriptionItem', on_delete=models.PROTECT, related_name='dispensations')
    batch = models.ForeignKey(DrugBatch, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()
    dispensed_by = models.ForeignKey(StaffProfile, on_delete=models.PROTECT, related_name='dispensationsed_prescription_items')
    dispensation_date = models.DateTimeField(auto_now_add=True)
    notes = models.TextField(blank=True)
    
    class Meta:
        indexes = [
            models.Index(fields=['dispensation_date']),
            models.Index(fields=['prescription_item', 'batch']),
        ]

    def save(self, *args, **kwargs):
        with transaction.atomic():
            batch = DrugBatch.objects.select_for_update().get(pk=self.batch_id)
            if batch.remaining_quantity < self.quantity:
                raise ValidationError(
                    _("Insufficient stock. Available: %(available)s") % {
                        'available': batch.remaining_quantity
                    }
                )
            batch.remaining_quantity -= self.quantity
            batch.save()
            super().save(*args, **kwargs)


class StockAlert(models.Model):
    drug = models.ForeignKey(Drug, on_delete=models.CASCADE)
    threshold = models.PositiveIntegerField(
        default=10,
        validators=[MinValueValidator(1)]
    )
    created_at = models.DateTimeField(auto_now_add=True)
    resolved = models.BooleanField(default=False)
    resolved_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Stock Alert: {self.drug.name} (Threshold: {self.threshold})"
    
    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['drug', 'resolved'],
                name='unique_active_alert',
                condition=Q(resolved=False)
            )
        ]    


class Diagnosis(models.Model):
    """New model to standardize patient diagnoses"""
    ICD_CODE_CHOICES = [
        ('A00-B99', 'Infectious/Parasitic Diseases'),
        ('E00-E89', 'Endocrine/Nutritional/Metabolic'),
        ('F01-F99', 'Mental/Behavioral Disorders'),
        ('I00-I99', 'Circulatory System'),
        ('J00-J99', 'Respiratory System'),
        # Add more ICD-10 code ranges as needed
    ]
    
    name = models.CharField(max_length=200, unique=True)
    code = models.CharField(max_length=10, choices=ICD_CODE_CHOICES)
    description = models.TextField(blank=True)
    
    class Meta:
        verbose_name_plural = "Diagnoses"
        ordering = ['name']
        permissions = [
            # Keep only non-conflicting custom permissions if needed
        ]
    
    def __str__(self):
        return f"{self.code} - {self.name}"


class MedicalConsumption(models.Model):
    """Tracks consumption of medical items by patients"""
    UNIT_CHOICES = [
        ('TAB', 'Tablet'),
        ('CAP', 'Capsule'),
        ('VIAL', 'Vial'),
        ('ML', 'Milliliter'),
        ('AMP', 'Ampule'),
        ('PACK', 'Pack'),
        ('TUBE', 'Tube'),
    ]
    
    PRESCRIBER_CHOICES = [
        ('HEO', 'Health Extension Officer'),
        ('MO', 'Medical Officer'),
        ('NO', 'Nursing Officer'),
        ('CHW', 'Community Health Worker'),
    ]
    
    # Core Fields
    consumption_date = models.DateField(
        default=timezone.now,
        verbose_name=_("Consumption Date"),
        help_text=_("Date when the item was consumed")
    )
    
    patient = models.ForeignKey(
        PatientProfile,
        on_delete=models.PROTECT,
        related_name='medical_consumptions',
        verbose_name=_("Patient")
    )
    
    diagnosis = models.ForeignKey(
        Diagnosis,
        on_delete=models.PROTECT,
        related_name='consumptions',
        verbose_name=_("Diagnosis"),
        null=True,
        blank=True
    )
    
    # Medical Item Information
    drug = models.ForeignKey(
        Drug,
        on_delete=models.PROTECT,
        related_name='consumptions',
        verbose_name=_("Medical Item"),
        null=True,
        blank=True
    )
    
    custom_item_name = models.CharField(
        max_length=100,
        blank=True,
        verbose_name=_("Custom Item Name"),
        help_text=_("Use if item not in drug inventory")
    )
    
    unit_of_measure = models.CharField(
        max_length=10,
        choices=UNIT_CHOICES,
        verbose_name=_("UOM")
    )
    
    quantity = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
        verbose_name=_("Quantity")
    )
    
    # Prescriber Information
    prescriber_type = models.CharField(
        max_length=10,
        choices=PRESCRIBER_CHOICES,
        verbose_name=_("Prescriber Type")
    )
    
    prescriber = models.ForeignKey(
        StaffProfile,
        on_delete=models.PROTECT,
        related_name='prescribed_consumptions',
        verbose_name=_("Prescriber"),
        null=True,
        blank=True
    )
    
    # Administering Staff
    administered_by_type = models.CharField(
        max_length=10,
        choices=PRESCRIBER_CHOICES,
        verbose_name=_("Administered By Type")
    )
    
    administered_by = models.ForeignKey(
        StaffProfile,
        on_delete=models.PROTECT,
        related_name='administered_consumptions',
        verbose_name=_("Administered By"),
        null=True,
        blank=True
    )
    
    # Health Facility Information
    health_facility = models.CharField(
        max_length=100,
        verbose_name=_("Health Facility Name")
    )
    
    # Additional Metadata
    notes = models.TextField(
        blank=True,
        verbose_name=_("Additional Notes")
    )
    
    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True, null=True, blank=True)
    
    class Meta:
        verbose_name = _("Medical Consumption Record")
        verbose_name_plural = _("Medical Consumption Records")
        ordering = ['-consumption_date', 'patient']
        indexes = [
            models.Index(fields=['-consumption_date']),
            models.Index(fields=['patient']),
            models.Index(fields=['drug']),
            models.Index(fields=['health_facility']),
        ]
        # REMOVED conflicting permissions
        permissions = [
            # Keep only non-conflicting custom permissions if needed
        ]
    
    def __str__(self):
        return f"{self.consumption_date} - {self.patient} - {self.get_item_name()}"
    
    def get_item_name(self):
        """Returns either the drug name or custom item name"""
        return self.drug.name if self.drug else self.custom_item_name
    
    def clean(self):
        """Validate model before saving"""
        super().clean()
        
        # Either drug or custom_item_name must be provided
        if not self.drug and not self.custom_item_name:
            raise ValidationError(
                _("Either select a drug or enter a custom item name")
            )
        
        # Validate prescriber matches prescriber type
        if self.prescriber and self.prescriber.staff_type != self.prescriber_type:
            raise ValidationError({
                'prescriber_type': _("Prescriber type doesn't match selected staff member")
            })
        
        # Validate administrator matches administrator type
        if self.administered_by and self.administered_by.staff_type != self.administered_by_type:
            raise ValidationError({
                'administered_by_type': _("Administered by type doesn't match selected staff member")
            })
    
    def save(self, *args, **kwargs):
        """Auto-populate fields before saving"""
        # Auto-set health facility from staff's department if not set
        if not self.health_facility and self.administered_by:
            self.health_facility = self.administered_by.department or "Unknown Facility"
        
        # Auto-set custom item name if drug is selected
        if self.drug and not self.custom_item_name:
            self.custom_item_name = self.drug.name
        
        self.full_clean()
        super().save(*args, **kwargs)
    

class Reminder(models.Model):
    """
    System for sending appointment reminders
    """
    appointment = models.ForeignKey(
        Appointment,
        on_delete=models.CASCADE,
        related_name='reminders'
    )
    reminder_time = models.DateTimeField()
    message = models.TextField()
    sent = models.BooleanField(default=False)
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)

    class Meta:
        ordering = ['reminder_time']
        indexes = [
            models.Index(fields=['sent', 'reminder_time']),
        ]

    def __str__(self):
        return f"Reminder for {self.appointment} at {self.reminder_time}"

    def send_reminder(self):
        """
        Send the reminder (to be implemented with your notification system)
        """
        try:
            # Implement your notification logic here (SMS, email, etc.)
            # ...
            
            self.sent = True
            self.sent_at = timezone.now()
            self.save()
            return True
        except Exception as e:
            logger.error(f"Error sending reminder {self.pk}: {str(e)}")
            return False


class AppointmentSlot(models.Model):
    """
    Manage available appointment slots for doctors
    """
    doctor = models.ForeignKey(
        StaffProfile,
        on_delete=models.CASCADE,
        related_name='appointment_slots',
        limit_choices_to={'staff_type': 'DOCTOR'}
    )
    day_of_week = models.PositiveSmallIntegerField(
        choices=[(0, 'Monday'), (1, 'Tuesday'), (2, 'Wednesday'),
                (3, 'Thursday'), (4, 'Friday'), (5, 'Saturday'), (6, 'Sunday')]
    )
    start_time = models.TimeField()
    end_time = models.TimeField()
    slot_duration = models.PositiveIntegerField(
        default=30,
        help_text="Duration in minutes",
        validators=[MinValueValidator(5), MaxValueValidator(120)]
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        unique_together = ('doctor', 'day_of_week', 'start_time')
        ordering = ['doctor', 'day_of_week', 'start_time']

    def __str__(self):
        return f"{self.doctor.user.get_full_name()} - {self.get_day_of_week_display()} {self.start_time}-{self.end_time}"

    def clean(self):
        if self.start_time >= self.end_time:
            raise ValidationError("End time must be after start time")
        
        if (datetime.combine(date.today(), self.end_time) - 
            datetime.combine(date.today(), self.start_time)).seconds < self.slot_duration * 60:
            raise ValidationError("Slot duration must fit within the time range")

    @property
    def available_slots(self):
        """
        Calculate available appointment slots for this configuration
        """
        slots = []
        current_time = self.start_time
        
        while current_time < self.end_time:
            end_slot = (datetime.combine(date.today(), current_time) + 
                    timedelta(minutes=self.slot_duration)).time()
            
            if end_slot > self.end_time:
                break
                
            # Check if slot is already booked
            slot_datetime = datetime.combine(
                date.today(),  # Using today just for calculation
                current_time
            )
            
            slots.append({
                'start_time': current_time,
                'end_time': end_slot,
                'available': True  # You'd check against existing appointments
            })
            
            current_time = end_slot
            
        return slots


class AuditTrail(models.Model):
    ACTION_CHOICES = (
        ('CREATE', 'Create'),
        ('UPDATE', 'Update'),
        ('DELETE', 'Delete'),
    )
    
    user = models.ForeignKey(
        CustomUser, 
        on_delete=models.DO_NOTHING, 
        db_constraint=False, 
        null=True,
        related_name='audit_actions'
    )
    action = models.CharField(max_length=6, choices=ACTION_CHOICES)
    model_name = models.CharField(max_length=50)
    record_id = models.CharField(max_length=50)
    timestamp = models.DateTimeField(auto_now_add=True)
    details = models.JSONField()
    ip_address = models.GenericIPAddressField(null=True)
    user_agent = models.CharField(max_length=200, blank=True)
    
    # New field to track staff role at time of action
    staff_role = models.CharField(
        max_length=20,
        blank=True,
        null=True,
        verbose_name=_("Staff Role at Action Time")
    )
    
    class Meta:
        ordering = ['-timestamp']
        verbose_name = _("Audit Trail")
        verbose_name_plural = _("Audit Trails")
        indexes = [
            models.Index(fields=['model_name', 'record_id']),
            models.Index(fields=['user', 'timestamp']),
            models.Index(fields=['action', 'timestamp']),
            models.Index(fields=['staff_role']),  # New index
        ]
        get_latest_by = 'timestamp'

    def save(self, *args, **kwargs):
        """Auto-populate staff role if available"""
        if self.user and hasattr(self.user, 'pharmacy_staff_profile'):
            self.staff_role = self.user.pharmacy_staff_profile.get_staff_type_display()
        super().save(*args, **kwargs)


# ===== SIGNALS SECTION =====

@receiver(post_save, sender=CustomUser)
def handle_user_profile(sender, instance, created, **kwargs):
    """
    Handles user profile creation based on user type
    """
    if created and not instance.is_superuser:
        # You might want to automatically create profiles based on user_type
        # For example:
        # if instance.user_type == CustomUser.UserType.PATIENT:
        #     PatientProfile.objects.create(user=instance)
        # elif instance.user_type == CustomUser.UserType.STAFF:
        #     StaffProfile.objects.create(user=instance, staff_type='PHARMACIST')
        pass

@receiver(post_save, sender=Village)
def update_village_patients(sender, instance, created, **kwargs):
    if not created and 'name' not in kwargs.get('update_fields', []):
        return
    PatientProfile.objects.filter(village=instance).update(
        cached_full_address=Concat(
            F('address_line'), Value(', '),
            F('village__name'), Value(', '),
            F('village__llg_ward__name'),
            output_field=TextField()
        )
    )

@receiver(post_save, sender=LLGWard)
def update_llg_patients(sender, instance, created, **kwargs):
    if not created and 'name' not in kwargs.get('update_fields', []):
        return
    PatientProfile.objects.filter(village__llg_ward=instance).update(
        cached_full_address=Concat(
            F('address_line'), Value(', '),
            F('village__name'), Value(', '),
            F('village__llg_ward__name'),
            output_field=TextField()
        )
    )

@receiver(pre_save, sender=Dispensation)
def track_batch_and_quantity_change(sender, instance, **kwargs):
    if instance.pk:
        try:
            old = Dispensation.objects.get(pk=instance.pk)
            instance._previous_batch = old.batch
            instance._previous_quantity = old.quantity
        except Dispensation.DoesNotExist:
            instance._previous_batch = None
            instance._previous_quantity = 0
    else:
        instance._previous_batch = None
        instance._previous_quantity = 0

@receiver(post_save, sender=Dispensation)
def update_stock(sender, instance, created, **kwargs):
    with transaction.atomic():
        # Handle previous batch if changed
        if instance._previous_batch and instance._previous_batch != instance.batch:
            previous_batch = DrugBatch.objects.select_for_update().get(pk=instance._previous_batch.pk)
            previous_batch.remaining_quantity += instance._previous_quantity
            previous_batch.save(update_fields=['remaining_quantity'])
            previous_batch.update_expiry_status()

        # Update current batch
        current_batch = DrugBatch.objects.select_for_update().get(pk=instance.batch.pk)
        if created:
            current_batch.remaining_quantity -= instance.quantity
        else:
            delta = instance._previous_quantity - instance.quantity
            current_batch.remaining_quantity += delta
        
        if current_batch.remaining_quantity < 0:
            raise ValidationError("Insufficient stock.")
        
        current_batch.save()
        current_batch.update_expiry_status()

# Better signal handling with error checking
@receiver(post_save, sender=DrugBatch)
def check_stock_levels(sender, instance, **kwargs):
    if kwargs.get('raw', False):  # Skip for fixture loading
        return
        
    try:
        from django.db.models import Q, Sum
        
        drug = instance.drug
        threshold = getattr(drug, 'low_stock_threshold', 10)
        
        # Calculate total available stock (non-expired batches)
        total_stock = DrugBatch.objects.filter(
            drug=drug,
            is_expired=False
        ).aggregate(
            total=Sum('remaining_quantity')
        )['total'] or 0

        if total_stock < threshold:
            # Create or update alert
            alert, created = StockAlert.objects.update_or_create(
                drug=drug,
                resolved=False,
                defaults={
                    'threshold': threshold,
                    'resolved_at': None
                }
            )
        else:
            # Resolve any existing alerts
            StockAlert.objects.filter(
                drug=drug,
                resolved=False
            ).update(
                resolved=True,
                resolved_at=timezone.now()
            )
    except Exception as e:
        logger.error(f"Error in stock level check: {str(e)}")

# Enhanced and completed signal for managing user profiles
@receiver(post_save, sender=CustomUser)
def create_user_profile(sender, instance, created, **kwargs):
    """
    Simplified signal that only creates profiles when a user is first created
    """
    if created:
        # For superusers, we might not need any special profile
        if instance.is_superuser:
            return
            
        # If you want to automatically create some profile types, do it here
        # For example:
        # if some_condition:
        #     PatientProfile.objects.create(user=instance)
        pass

@receiver(post_save, sender=Appointment)
def handle_appointment_status_change(sender, instance, created, **kwargs):
    """
    Handle actions when appointment status changes
    """
    # Get update_fields safely (it might be None)
    update_fields = kwargs.get('update_fields') or set()
    
    # Check if this is an update (not creation) and if status was changed
    if not created and 'status' in update_fields:
        try:
            if instance.status == 'ARRIVED':
                # Notify doctor that patient has arrived
                pass
            elif instance.status == 'COMPLETED':
                # Generate follow-up appointment if needed
                pass
            elif instance.status == 'CANCELED':
                # Notify patient and doctor
                pass
        except Exception as e:
            logger.error(f"Error handling appointment status change: {str(e)}", exc_info=True)


@receiver(post_save, sender=Appointment)
def create_appointment_reminders(sender, instance, created, **kwargs):
    """
    Create reminders for new appointments
    """
    if created:
        try:
            # Create reminder 24 hours before appointment
            Reminder.objects.create(
                appointment=instance,
                reminder_time=instance.appointment_date - timedelta(hours=24),
                message=f"Reminder: You have an appointment with Dr. {instance.doctor.user.get_full_name()} at {instance.appointment_date.strftime('%Y-%m-%d %H:%M')}",
                sent=False
            )
            
            # Create reminder 1 hour before appointment
            Reminder.objects.create(
                appointment=instance,
                reminder_time=instance.appointment_date - timedelta(hours=1),
                message=f"Final reminder: Your appointment with Dr. {instance.doctor.user.get_full_name()} is in 1 hour",
                sent=False
            )
        except Exception as e:
            logger.error(f"Error creating appointment reminders: {str(e)}")


@receiver(pre_save, sender=Appointment)
def track_appointment_changes(sender, instance, **kwargs):
    """
    Track changes to appointment for audit purposes
    """
    if instance.pk:
        try:
            old = Appointment.objects.get(pk=instance.pk)
            instance._changed_fields = {}
            
            for field in instance._meta.fields:
                old_val = getattr(old, field.name)
                new_val = getattr(instance, field.name)
                
                if old_val != new_val:
                    instance._changed_fields[field.name] = {
                        'old': old_val,
                        'new': new_val
                    }
        except Appointment.DoesNotExist:
            instance._changed_fields = {}

# ===== AUDIT TRAIL FUNCTION =====
def get_current_user():
    """
    Retrieves the current authenticated user.
    This function depends on your middleware setup to store the current request globally.
    """
    try:
        from django.contrib.auth import get_user
        request = getattr(settings, 'CURRENT_REQUEST', None)

        if request:
            user = get_user(request)
            if user.is_authenticated:
                return user
            else:
                return None  # Return None for unauthenticated users
        else:
            return None  # No request available
    except Exception as e:
        print(f"Error getting current user: {e}")
        return None  # Handle errors gracefully

logger = logging.getLogger(__name__)

def log_audit_action(action, sender, instance, **kwargs):
    """
    Enhanced audit logging with staff profile support
    """
    # Skip if this is AuditTrail itself to prevent recursion
    if sender == AuditTrail:
        return

    try:
        user = get_current_user()
        user_pk = user.pk if user and hasattr(user, 'pk') else None
        
        # Prepare staff role info
        staff_role = None
        if user and hasattr(user, 'pharmacy_staff_profile'):
            staff_role = user.pharmacy_staff_profile.get_staff_type_display()

        # Prepare basic audit data
        audit_data = {
            'user': user,
            'action': action,
            'model_name': sender.__name__,
            'staff_role': staff_role,
            'ip_address': kwargs.get('ip_address'),
            'user_agent': kwargs.get('user_agent', '')[:200]
        }

        # Handle different action types
        if action == 'DELETE':
            try:
                audit_data['record_id'] = instance.pk
                audit_data['details'] = {
                    'fields': {
                        field.name: str(getattr(instance, field.name, ''))
                        for field in instance._meta.fields
                        if hasattr(instance, field.name)
                    },
                    'metadata': {
                        'deleted_at': str(timezone.now()),
                        'deleted_by': user_pk,
                        'deleted_by_role': staff_role
                    }
                }
            except Exception as e:
                logger.warning(f"Partial audit data captured for deleted {sender.__name__} {instance.pk}: {str(e)}")
                audit_data['details'] = {'error': 'Partial data captured', 'exception': str(e)}
        else:
            try:
                audit_data['record_id'] = instance.pk
                changed_fields = {}
                
                if action == 'UPDATE' and hasattr(instance, 'get_dirty_fields'):
                    changed_fields = instance.get_dirty_fields()
                
                audit_data['details'] = {
                    'fields': {
                        field.name: str(getattr(instance, field.name, ''))
                        for field in instance._meta.fields
                        if hasattr(instance, field.name)
                    },
                    'changed_fields': changed_fields,
                    'metadata': {
                        'action': action.lower(),
                        'timestamp': str(timezone.now()),
                        'by_user': user_pk,
                        'by_user_role': staff_role
                    }
                }
            except Exception as e:
                logger.warning(f"Partial audit data captured for {sender.__name__} {getattr(instance, 'pk', 'unknown')}: {str(e)}")
                audit_data['details'] = {'error': 'Partial data captured', 'exception': str(e)}

        # Create the audit record
        try:
            with transaction.atomic():
                AuditTrail.objects.create(**audit_data)
        except DatabaseError as db_error:
            logger.error(f"Database error creating audit trail for {sender.__name__}: {str(db_error)}")
            logger.info(f"Audit fallback log - {action} on {sender.__name__} by {user_pk} (role: {staff_role})")
        except Exception as e:
            logger.error(f"Unexpected error creating audit trail: {str(e)}", exc_info=True)

    except ObjectDoesNotExist:
        logger.warning(f"Audit failed - instance of {sender.__name__} was deleted before audit could complete")
    except Exception as e:
        logger.error(f"Critical error in audit logging system: {str(e)}", exc_info=True)

# ===== CONNECT SIGNALS TO MODELS =====

def connect_audit_signals(model):
    """
    Connects audit signals (post_save and post_delete) to the specified model.
    """
    post_save.connect(
        partial(log_audit_action, 'UPDATE'),
        sender=model,
        dispatch_uid=f"audit_update_{model.__name__}"
    )
    post_delete.connect(
        partial(log_audit_action, 'DELETE'),
        sender=model,
        dispatch_uid=f"audit_delete_{model.__name__}"
    )

# List of models to audit
audited_models = [
    Drug,
    PatientProfile,
    Prescription,
    Dispensation,
    StaffProfile,
    DrugBatch,
    CustomUser,
    StockAlert,
    Supplier
]

# Connect audit signals for each model in the list
for model in audited_models:
    connect_audit_signals(model)

# ===== CELERY TASK =====

@shared_task
def update_expiry_statuses():
    """
    Periodic task to update expiry statuses of drug batches.
    """
    DrugBatch.objects.filter(
        expiration_date__lt=timezone.now()
    ).update(is_expired=True)
    
    DrugBatch.objects.filter(
        expiration_date__gte=timezone.now()
    ).update(is_expired=False)
