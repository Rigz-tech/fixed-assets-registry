import datetime
import logging
import os
from decimal import Decimal

# Add this at the top if not present
from io import BytesIO

import qrcode
from dateutil.relativedelta import relativedelta
from django.conf import settings
from django.contrib.auth.models import AbstractUser, Group, Permission
from django.core.exceptions import ValidationError
from django.core.files import File
from django.core.validators import (
    FileExtensionValidator,
    MaxValueValidator,
    MinValueValidator,
)
from django.db import models
from django.db.models import Q
from django.db.models.fields.files import default_storage
from django.templatetags.static import static
from django.urls import reverse
from django.utils import timezone
from django.utils.functional import cached_property
from django.utils.translation import gettext_lazy as _
from djmoney.models.fields import MoneyField
from model_utils.models import TimeStampedModel

logger = logging.getLogger(__name__)

class QRGeneratorMixin:
    """Mixin for generating QR codes"""
    QR_FILL_COLOR = "#003366"
    QR_BACK_COLOR = "white"
    QR_VERSION = 3
    QR_BOX_SIZE = 12
    QR_BORDER = 2

    def generate_qr_code(self, data=None, filename_prefix="qr_code"):
        if not hasattr(self, 'qr_code'):
            raise ValueError("Model must have a 'qr_code' ImageField")
        
        if not self.pk:
            raise ValueError("Instance must be saved before generating QR code")
        
        try:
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
            return True
        except Exception as e:
            logger.error(f"QR generation failed for {self.__class__.__name__} {self.pk}: {str(e)}")
            return False

class CustomUser(AbstractUser, QRGeneratorMixin):
    """Extended user model with custom fields and permissions"""
    
    class UserType(models.TextChoices):
        ADMIN = 'ADMIN', _('Admin')
        HOD = 'HOD', _('HOD')
        STAFF = 'STAFF', _('Staff')
        GUEST = 'GUEST', _('Guest')
        SUBSCRIBER = 'SUBSCRIBER', _('Subscriber')
    
    class Gender(models.TextChoices):
        MALE = 'M', _('Male')
        FEMALE = 'F', _('Female')
        OTHER = 'O', _('Other')
    
    # Core User Fields
    user_type = models.CharField(
        max_length=15, 
        choices=UserType.choices, 
        default=UserType.GUEST,
        verbose_name=_("User Type")
    )
    
    gender = models.CharField(
        max_length=1, 
        choices=Gender.choices, 
        null=True, 
        blank=True,
        verbose_name=_("Gender")
    )
    
    date_of_birth = models.DateField(
        null=True, 
        blank=True,
        verbose_name=_("Date of Birth")
    )
    phone_number = models.CharField(
        max_length=20,
        blank=True,
        null=True,
        verbose_name=_("Phone Number")
    )
    
    # Profile Media
    avatar = models.ImageField(
        upload_to='users_img/',
        blank=True,
        null=True,
        default='users_img/default_avatar.svg',
        validators=[FileExtensionValidator(['png', 'jpg', 'jpeg'])],
        verbose_name=_("Profile Picture")
    )
    
    # QR Code Field
    qr_code = models.ImageField(
        upload_to='qr_codes/',
        blank=True,
        null=True,
        verbose_name=_("QR Code")
    )
    
    # Status Fields
    is_verified = models.BooleanField(
        default=False,
        verbose_name=_("Verified Status")
    )
    
    # Permission fields with custom related_names
    groups = models.ManyToManyField(
        Group,
        related_name='contract_users',
        blank=True,
        verbose_name=_('groups'),
        help_text=_('The groups this user belongs to.')
    )
    user_permissions = models.ManyToManyField(
        Permission,
        related_name='contract_users',
        blank=True,
        verbose_name=_('user permissions'),
        help_text=_('Specific permissions for this user.')
    )

    class Meta:
        indexes = [
            models.Index(fields=['user_type']),
            models.Index(fields=['phone_number']),
            models.Index(fields=['is_active', 'is_verified']),
        ]
        constraints = [
            models.CheckConstraint(
                check=Q(date_of_birth__lte=timezone.now()),
                name='birthdate_not_future'
            )
        ]

    def __str__(self):
        return self.username
    
    def get_absolute_url(self):
        """URL for QR code to point to"""
        return reverse('customuser:customuser_detail', kwargs={'pk': self.pk})
    
    @property
    def age(self):
        if self.date_of_birth:
            return (timezone.now().date() - self.date_of_birth).days // 365
        return None
    
    def clean(self):
        if self.date_of_birth and self.date_of_birth > timezone.now().date():
            raise ValidationError(_("Date of birth cannot be in the future."))
    
    def save(self, *args, **kwargs):
        # First save to ensure we have a PK
        super().save(*args, **kwargs)
        
        # Generate QR code if it doesn't exist
        if not self.qr_code:
            try:
                success = self.generate_qr_code()
                if success:
                    # Save again only if QR generation was successful
                    super().save(update_fields=['qr_code'])
            except Exception as e:
                logger.error(f"Failed to generate QR code for user {self.pk}: {str(e)}")
                # Continue without QR code if generation fails


class ExporterManager(models.Manager):
    """Custom manager for active exporters"""
    def active(self):
        return self.filter(exporter_status=Exporter.ExporterStatus.ACTIVE)


class Exporter(TimeStampedModel):
    """Model representing coffee exporters"""
    
    class ExporterStatus(models.TextChoices):
        ACTIVE = 'ACTIVE', _('Active')
        DEREGISTERED = 'DEREGISTERED', _('De-registered')
        SUSPENDED = 'SUSPENDED', _('Suspended')

    user = models.ForeignKey(  # Changed from OneToOneField to ForeignKey
        settings.AUTH_USER_MODEL, 
        on_delete=models.CASCADE, 
        related_name='exporters',  # Updated related_name to plural
        null=True,
        blank=True
    )
    exporter_name = models.CharField(
        max_length=50, 
        verbose_name=_('Exporter Name')
    )
    # Profile Media
    avatar = models.ImageField(
        upload_to='users_img/',
        blank=True,
        null=True,
        default='users_img/default_avatar.svg',
        validators=[FileExtensionValidator(['png', 'jpg', 'jpeg'])],
        verbose_name=_("Exporter Logo")
    )
    address = models.TextField(verbose_name=_('Address'))
    contact_person = models.CharField(
        max_length=50, 
        verbose_name=_('Contact Person')
    )
    license_no = models.CharField(
        max_length=20, 
        blank=True, 
        null=True, 
        verbose_name=_('License Number')
    )
    id_number = models.PositiveIntegerField(verbose_name=_('ID Number'))
    exporter_email = models.EmailField(
        max_length=50, 
        blank=True, 
        null=True, 
        verbose_name=_('Exporter Email')
    )
    exporter_status = models.CharField(
        max_length=12, 
        choices=ExporterStatus.choices, 
        verbose_name=_("Status"), 
        default=ExporterStatus.ACTIVE
    )

    objects = ExporterManager()

    class Meta:
        ordering = ['exporter_name']
        verbose_name = _('Exporter')
        verbose_name_plural = _('Exporters')

    def __str__(self):
        return self.exporter_name

    def get_absolute_url(self):
        return reverse('exporter_detail', kwargs={'pk': self.pk})
    
    def clean(self):
        user_type = [CustomUser.UserType.SUBSCRIBER, CustomUser.UserType.ADMIN, CustomUser.UserType.HOD, CustomUser.UserType.STAFF]
        if self.user and self.user.user_type not in user_type:
            raise ValidationError("Associated user must be a SUBSCRIBER or ADMIN or HOD or STAFF type")
    
    def save(self, *args, **kwargs):
        self.full_clean()  # Ensure validation runs on save
        super().save(*args, **kwargs)

class WorldMajorRegion(TimeStampedModel):
    """Model for major world regions (continents)"""
    
    class RegionChoices(models.TextChoices):
        AFRICA = 'AFRICA', _('Africa')
        AMERICAS = 'AMERICAS', _('Americas')
        ASIA = 'ASIA', _('Asia')
        EUROPE = 'EUROPE', _('Europe')
        OCEANIA = 'OCEANIA', _('Oceania')

    major_region = models.CharField(
        max_length=21, 
        choices=RegionChoices.choices, 
        unique=True,
        verbose_name=_("Major Region")
    )
    
    # Auto-generated code field
    code = models.CharField(
        max_length=2,
        unique=True,
        editable=False,
        verbose_name=_("Region Code")
    )

    class Meta:
        ordering = ['major_region']
        verbose_name = _('World Major Region')
        verbose_name_plural = _('World Major Regions')

    def __str__(self):
        return self.get_major_region_display()

    def save(self, *args, **kwargs):
        # Automatically generate code based on major_region
        if not self.code:
            self.code = self._generate_region_code()
        super().save(*args, **kwargs)

    def _generate_region_code(self):
        """Generate 2-letter code from major_region value"""
        code_map = {
            'AFRICA': 'AF',
            'AMERICAS': 'AM',
            'ASIA': 'AS',
            'EUROPE': 'EU',
            'OCEANIA': 'OC'
        }
        return code_map.get(self.major_region, '')


class WorldSubRegion(TimeStampedModel):
    """Model for sub-regions within major regions"""

    class RegionChoices(models.TextChoices):
        AUSTRALIA_AND_NEW_ZEALAND = 'AUSTRALIA AND NEW ZEALAND', _('Australia and New Zealand')
        CARIBBEAN = 'CARIBBEAN', _('Caribbean')
        CENTRAL_AFRICA = 'CENTRAL AFRICA', _('Central Africa')
        CENTRAL_AMERICA = 'CENTRAL AMERICA', _('Central America')
        CENTRAL_ASIA = 'CENTRAL ASIA', _('Central Asia')
        EAST_ASIA = 'EAST ASIA', _('East Asia')
        EASTERN_AFRICA = 'EASTERN AFRICA', _('Eastern Africa')
        EASTERN_EUROPE = 'EASTERN EUROPE', _('Eastern Europe')
        MELANESIA = 'MELANESIA', _('Melanesia')
        MIDDLE_EAST = 'MIDDLE EAST', _('Middle East')
        MICRONESIA = 'MICRONESIA', _('Micronesia')
        NORTH_AMERICA = 'NORTH AMERICA', _('North America')
        NORTHERN_AFRICA = 'NORTHERN AFRICA', _('Northern Africa')
        NORTHERN_EUROPE = 'NORTHERN EUROPE', _('Northern Europe')
        POLYNESIA = 'POLYNESIA', _('Polynesia')
        SOUTH_AMERICA = 'SOUTH AMERICA', _('South America')
        SOUTH_ASIA = 'SOUTH ASIA', _('South Asia')
        SOUTHERN_AFRICA = 'SOUTHERN AFRICA', _('Southern Africa')
        SOUTHERN_EUROPE = 'SOUTHERN EUROPE', _('Southern Europe')
        SOUTHEAST_ASIA = 'SOUTHEAST ASIA', _('Southeast Asia')
        WESTERN_AFRICA = 'WESTERN AFRICA', _('Western Africa')
        WESTERN_EUROPE = 'WESTERN EUROPE', _('Western Europe')

    region_name = models.CharField(
        max_length=50,
        choices=RegionChoices.choices,
        verbose_name=_("Sub-Region Name"),
        unique=True
    )
    code = models.CharField(
        max_length=5,
        verbose_name=_("Sub-Region Code"),
        help_text=_("2-5 character code for the sub-region")
    )
    major_region = models.ForeignKey(
        WorldMajorRegion,
        on_delete=models.CASCADE,
        related_name='sub_regions',
        verbose_name=_("World Major Region")
    )

    class Meta:
        ordering = ['region_name']
        verbose_name = _('World Sub Region')
        verbose_name_plural = _('World Sub Regions')
        constraints = [
            models.UniqueConstraint(
                fields=['major_region', 'code'],
                name='unique_subregion_code_per_major_region'
            ),
            # Removed the name constraint since we're using region_name as the primary identifier
        ]
        indexes = [
            models.Index(fields=['region_name']),
            models.Index(fields=['major_region']),
        ]

    def __str__(self):
        return f"{self.get_region_name_display()} ({self.major_region})"

    def clean(self):
        """Ensure code is uppercase and valid"""
        if self.code:
            self.code = self.code.strip().upper()
        super().clean()


class Country(TimeStampedModel):
    """Model representing countries"""
    
    class MemberStatus(models.TextChoices):
        MEMBER = 'M', _('Member')
        NON_MEMBER = 'NM', _('Non Member')

    country_name = models.CharField(
        max_length=100, 
        verbose_name=_('Country Name'), 
        unique=True
    )
    iso_code = models.CharField(
        max_length=7, 
        verbose_name=_('ISO Code'), 
        unique=True, 
        blank=True, 
        null=True
    )
    member_status = models.CharField(
        max_length=2, 
        choices=MemberStatus.choices, 
        verbose_name=_('Membership Status')
    )
    sub_region = models.ForeignKey(
        WorldSubRegion, 
        on_delete=models.CASCADE, 
        related_name='countries',
        verbose_name=_("World Sub-Region")
    )
    country_flag = models.ImageField(
        upload_to='flags/', 
        blank=True, 
        null=True, 
        verbose_name=_('Country Flag')
    )

    class Meta:
        ordering = ['country_name']
        verbose_name = _('Member Country')
        verbose_name_plural = _('Member Countries')
        constraints = [
            models.UniqueConstraint(
                fields=['country_name'], 
                name='unique_country_name'
            )
        ]

    def __str__(self):
        return self.country_name

    def get_absolute_url(self):
        return reverse('country_detail', kwargs={'pk': self.pk})


class CoffeeVariety(models.Model):
    """Model for coffee varieties"""
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField()

    def __str__(self):
        return self.name

    class Meta:
        verbose_name_plural = _('Coffee Varieties')


class CoffeeGrade(models.Model):
    """Model for coffee grades"""
    name = models.CharField(max_length=50, unique=True, verbose_name=_("Coffee Grade"))
    
    def __str__(self):
        return self.name


class ShipmentMode(models.Model):
    """Model for shipment modes"""
    mode = models.CharField(max_length=20, unique=True, verbose_name=_("Shipment Mode"))

    def __str__(self):
        return self.mode


class Certification(models.Model):
    """Model for certifications"""
    name = models.CharField(max_length=100, unique=True, verbose_name=_("Certification Name"))
    description = models.TextField(verbose_name=_("Description"))

    def __str__(self):
        return self.name


class ExporterCertification(TimeStampedModel):
    """Model for exporter certifications"""
    exporter = models.ForeignKey(Exporter, on_delete=models.CASCADE, related_name='certifications', verbose_name=_("Exporter"))
    certification = models.ForeignKey(Certification, on_delete=models.CASCADE, verbose_name=_("Certification"))
    issue_date = models.DateField(verbose_name=_("Issue Date"))
    expiry_date = models.DateField(verbose_name=_("Expiry Date"))
    certificate_number = models.CharField(max_length=50, verbose_name=_("Certificate Number"))

    class Meta:
        unique_together = ('exporter', 'certification')
        verbose_name = _("Exporter Certification")
        verbose_name_plural = _("Exporter Certifications")

    def __str__(self):
        return f"{self.exporter} - {self.certification}"


class CoffeeContractManager(models.Manager):
    """Manager for coffee contracts with optimized queries"""
    def get_queryset(self):
        return super().get_queryset().select_related(
            'exporter', 'member_country', 'country_of_destination', 'coffee_grade', 'shipment_mode'
        )


class CoffeeContract(TimeStampedModel, QRGeneratorMixin):
    """Consolidated model for all coffee contracts with quality control"""
    
    class ContractType(models.TextChoices):
        PROFORMA_A1 = 'A1', _('Proforma A1')
        PROFORMA_A2 = 'A2', _('Proforma A2')
    
    class ContractStatus(models.TextChoices):
        DRAFT = 'DR', _('Draft')
        NEW = 'N', _('New')
        REQUESTED = 'RE', _('Requested')
        PENDING = 'PE', _('Pending')
        APPROVED = 'AP', _('Approved')
        COMPLETED = 'CO', _('Completed')
        EXPORTED = 'EX', _('Exported')
        CANCELLED = 'CA', _('Cancelled')
        VOID = 'VO', _('Void')
    
    class PackagingMode(models.TextChoices):
        JUTE_BAG = 'JB', _('Jute Bag')
        GRAIN_PRO = 'GP', _('GrainPro Bag')
        VACUUM_PACK = 'VP', _('Vacuum Pack')
        BULK = 'BK', _('Bulk')
        LINED_JUTE_BAG = 'LJB', _('Lined Jute Bag')
        POLY_BAG = 'PB', _('Poly Bag')
        MULTIPLY_BAG = 'MB', _('Multiply Bag')
        HEAT_SEAL_BAG = 'HSB', _('Heat Seal Bag')
        PLASTIC_CRATE = 'PC', _('Plastic Crate')
        WOODEN_CRATE = 'WC', _('Wooden Crate')
        METAL_DRUM = 'MD', _('Metal Drum')
    
    class ProcessingMethods(models.TextChoices):
        WASHED = 'W', _('Washed (or Wet) Process')
        NATURAL = 'N', _('Natural (or Dry) Process')
        HONEY = 'H', _('Honey (or Semi-Washed) Process')
        PULPED_NATURAL = 'P', _('Pulped Natural (or Semi-Washed) Process')
        WET_HULLED = 'W-H', _('Wet-Hulled (or Giling Basah)')
        MONSOON = 'M', _('Monsoon Process')
        DRYING_ON_TREE = 'D-T', _('Drying on the Tree')
        FERMENTATION = 'F', _('Fermentation (Natural or Controlled)')

    # Contract Identification
    contract_type = models.CharField(max_length=2, choices=ContractType.choices, verbose_name=_("Contract Type"))
    cic_contract_number = models.CharField(max_length=50, unique=True, verbose_name=_("CIC Contract Number"))
    overseas_contract_number = models.CharField(max_length=50, blank=True, null=True, verbose_name=_("Overseas Contract Number"))
    series_counter = models.PositiveIntegerField(editable=False, verbose_name=_("Series Counter"))
    contract_id = models.CharField(max_length=100, unique=True, editable=False, verbose_name=_("Contract ID"))
    qr_code = models.ImageField(upload_to='qr_codes/', blank=True, null=True, editable=False, verbose_name=_("QR Code"))
    
    # Parties
    exporter = models.ForeignKey(Exporter, on_delete=models.PROTECT, related_name='coffee_contracts', verbose_name=_("Exporter"))
    member_country = models.ForeignKey(Country, on_delete=models.PROTECT, related_name='country_contracts', verbose_name=_("Member Country"))
    buyer = models.CharField(max_length=100, verbose_name=_("Buyer"))
    buyer_location = models.CharField(max_length=100, verbose_name=_("Buyer Location"))
    country_of_destination = models.ForeignKey(Country, on_delete=models.PROTECT, related_name='destination_contracts', verbose_name=_("Country of Destination"))
    
    # Coffee Details
    coffee_grade = models.ForeignKey(CoffeeGrade, on_delete=models.PROTECT, verbose_name=_("Coffee Grade"), related_name="coffee_grade_contracts")
    coffee_variety = models.ForeignKey(CoffeeVariety, on_delete=models.SET_NULL, null=True, blank=True, verbose_name=_("Coffee Variety"))
    packaging_mode = models.CharField(max_length=3, choices=PackagingMode.choices, verbose_name=_("Packaging Mode"))
    quantity_in_bags = models.DecimalField(max_digits=10, decimal_places=2, verbose_name=_("Quantity in Bags"))
    total_kg_per_bag = models.DecimalField(max_digits=10, decimal_places=2, verbose_name=_("Total Kg per Bag"))
    
    # Pricing
    diff_against_terminal = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True, verbose_name=_("Differential Against Terminal"))
    level_fixed = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True, verbose_name=_("Level Fixed"))
    date_contract_fixed = models.DateField(blank=True, null=True, verbose_name=_("Date Contract Fixed"))
    outright_purchase = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True, verbose_name=_("Outright Purchase"))
    exchange_rate = models.DecimalField(max_digits=10, decimal_places=4, blank=True, null=True, verbose_name=_("Exchange Rate"))
    fob_price_pgk = models.DecimalField(max_digits=12, decimal_places=2, verbose_name=_("FOB Price (PGK)"))
    
    # Shipping Details
    shipment_mode = models.ForeignKey(ShipmentMode, on_delete=models.PROTECT, verbose_name=_("Shipment Mode"))
    port_of_loading = models.CharField(max_length=100, verbose_name=_("Port of Loading"))
    port_of_destination = models.CharField(max_length=100, verbose_name=_("Port of Destination"))
    
    # Dates
    date_of_contract = models.DateField(verbose_name=_("Date of Contract"))
    month_of_export = models.DateField(verbose_name=_("Month of Export"))
    estimated_shipment_date = models.DateField(verbose_name=_("Estimated Shipment Date"))
    actual_shipment_date = models.DateField(null=True, blank=True, verbose_name=_("Actual Shipment Date"))
    
    # Status
    status = models.CharField(max_length=2, choices=ContractStatus.choices, default=ContractStatus.DRAFT, verbose_name=_("Contract Status"))
    
    # Proforma A2 Specific Fields
    farmer = models.CharField(max_length=100, blank=True, null=True, verbose_name=_("Farmer Name"))
    province = models.CharField(max_length=50, blank=True, null=True, verbose_name=_("Province"))
    certificate_number = models.CharField(max_length=50, blank=True, null=True, unique=True, verbose_name=_("Certificate Number"))
    specialty_label = models.CharField(max_length=100, blank=True, verbose_name=_("Specialty Label"))
    
    # Quality Control Fields
    quality_check_date = models.DateField(null=True, blank=True, verbose_name=_('Quality Check Date'))
    sampling_date = models.DateField(null=True, blank=True, verbose_name=_('Sampling Date'))
    testing_date = models.DateField(null=True, blank=True, verbose_name=_('Testing Date'))
    processing_method = models.CharField(max_length=10, choices=ProcessingMethods.choices, null=True, blank=True, verbose_name=_('Processing Method'))
    screen_size = models.CharField(max_length=10, blank=True, null=True, verbose_name=_('Screen Size'))
    moisture_content = models.DecimalField(max_digits=5, decimal_places=2, blank=True, null=True, verbose_name=_("Moisture Content (%)"))
    
    # Cupping Scores
    fragrance_aroma = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], null=True, blank=True, verbose_name=_('Fragrance/Aroma'))
    flavor = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], null=True, blank=True, verbose_name=_('Flavor'))
    aftertaste = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], null=True, blank=True, verbose_name=_('Aftertaste'))
    acidity = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], null=True, blank=True, verbose_name=_('Acidity'))
    body = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], null=True, blank=True, verbose_name=_('Body'))
    balance = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], null=True, blank=True, verbose_name=_('Balance'))
    uniformity = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], null=True, blank=True, verbose_name=_('Uniformity'))
    clean_cup = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], null=True, blank=True, verbose_name=_('Clean Cup'))
    sweetness = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], null=True, blank=True, verbose_name=_('Sweetness'))
    overall = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], null=True, blank=True, verbose_name=_('Overall'))
    
    # Additional Information
    comments = models.TextField(blank=True, null=True, verbose_name=_("Comments"))
    
    # Automated fields
    year = models.PositiveIntegerField(editable=False, verbose_name=_("Year"))
    month = models.PositiveIntegerField(editable=False, verbose_name=_("Month"))

    objects = CoffeeContractManager()

    class Meta:
        ordering = ['-created']
        verbose_name = _("Coffee Contract")
        verbose_name_plural = _("Coffee Contracts")
        indexes = [
            models.Index(fields=['contract_type']),
            models.Index(fields=['date_of_contract']),
            models.Index(fields=['status']),
            models.Index(fields=['exporter']),
            models.Index(fields=['modified']),
            models.Index(fields=['year']),
            models.Index(fields=['month']),
            models.Index(fields=['status', 'contract_type']),
            models.Index(fields=['exporter', 'member_country']),
        ]

    def save(self, *args, **kwargs):
        if not self.pk:
            self.set_series_counter()
            self.generate_contract_id()
        
        # Set year and month based on the modified date
        self.year = self.modified.year
        self.month = self.modified.month

        super().save(*args, **kwargs)
        
        if not self.qr_code:
            self.generate_qr_code()
            super().save(update_fields=['qr_code'])

    def set_series_counter(self):
        last_contract = CoffeeContract.objects.filter(
            exporter=self.exporter
        ).order_by('-series_counter').first()
        self.series_counter = (last_contract.series_counter + 1) if last_contract else 1

    def generate_contract_id(self):
        member_prefix = 'M' if self.member_country.member_status == 'MEMBER' else 'NM'
        contract_date = self.date_of_contract or timezone.now().date()
        base_id = f"{member_prefix}{self.series_counter}-{self.exporter.id_number}-{contract_date.month}-{contract_date.year}"
        
        contract_id = base_id
        counter = 1
        while CoffeeContract.objects.filter(contract_id=contract_id).exists():
            contract_id = f"{base_id}-{counter}"
            counter += 1
        
        self.contract_id = contract_id

    def clean(self):
        super().clean()
        if self.estimated_shipment_date and self.estimated_shipment_date < self.date_of_contract:
            raise ValidationError(_("Estimated shipment date cannot be earlier than the contract date."))
        
        if self.contract_type == 'A2' and not all([self.farmer, self.province, self.certificate_number]):
            raise ValidationError(_("Farmer, Province, and Certificate Number are required for Proforma A2."))
            
        if self.quality_check_date and self.sampling_date and self.testing_date:
            if self.quality_check_date < self.sampling_date:
                raise ValidationError(_("Quality check date cannot be before the sampling date."))
            if self.quality_check_date < self.testing_date:
                raise ValidationError(_("Quality check date cannot be before the testing date."))
            if self.sampling_date > self.testing_date:
                raise ValidationError(_("Sampling date cannot be after the testing date."))
    
    # Add this property
    @property
    def is_active(self):
        return self.status in [self.ContractStatus.APPROVED, self.ContractStatus.EXPORTED]
    
    @property
    def total_weight(self):
        """Calculate total weight in kilograms"""
        return self.quantity_in_bags * self.total_kg_per_bag

    @property
    def total_cup_points(self):
        """Calculate total cup quality points"""
        return sum(getattr(self, attr) or 0 for attr in [
            'fragrance_aroma', 'flavor', 'aftertaste', 'acidity', 
            'body', 'balance', 'uniformity', 'clean_cup', 
            'sweetness', 'overall'
        ])

    @property
    def total_contract_value_pgk(self):
        """Calculate total contract value in PGK"""
        return self.fob_price_pgk * self.total_weight

    @property
    def days_until_shipment(self):
        """Calculate days until estimated shipment"""
        if self.estimated_shipment_date:
            return (self.estimated_shipment_date - timezone.now().date()).days
        return None

    @property
    def is_approved(self):
        """Check if contract is approved"""
        return self.status == 'AP'

    @property
    def can_be_edited(self):
        """Check if contract can be edited"""
        return self.status in ['DR', 'N', 'RE']

    @property
    def is_specialty_coffee(self):
        """Check if this is a specialty coffee contract"""
        return self.contract_type == 'A2' and bool(self.specialty_label)

    @property
    def is_recent_contract(self):
        """Check if contract was created recently (within 30 days)"""
        return (timezone.now().date() - self.date_of_contract).days <= 30

    @property
    def month_year_export(self):
        """Format month of export as 'MMM-YYYY'"""
        return self.month_of_export.strftime('%b-%Y')

    def __str__(self):
        return self.contract_id


class ContractCertification(models.Model):
    """Model for contract certifications"""
    contract = models.ForeignKey(CoffeeContract, on_delete=models.CASCADE, related_name='certifications', verbose_name=_("Contract"))
    certification = models.ForeignKey(Certification, on_delete=models.CASCADE, verbose_name=_("Certification"))

    class Meta:
        unique_together = ('contract', 'certification')
        verbose_name = _("Contract Certification")
        verbose_name_plural = _("Contract Certifications")

    def __str__(self):
        return f"{self.contract} - {self.certification}"


class Shipment(TimeStampedModel):
    """Model for coffee shipments"""
    contract = models.ForeignKey(CoffeeContract, on_delete=models.CASCADE, related_name='shipments', verbose_name=_("Contract"))
    shipment_date = models.DateField(verbose_name=_("Shipment Date"))
    vessel_name = models.CharField(max_length=100, verbose_name=_("Vessel Name"))
    bill_of_lading = models.CharField(max_length=50, verbose_name=_("Bill of Lading Number"))
    quantity_shipped = models.DecimalField(max_digits=10, decimal_places=2, verbose_name=_("Quantity Shipped (kg)"))

    class Meta:
        ordering = ['-shipment_date']
        verbose_name = _("Shipment")
        verbose_name_plural = _("Shipments")
    
    # Add validation for quantity_shipped
    def clean(self):
        if self.quantity_shipped > self.contract.total_weight:
            raise ValidationError(_("Shipped quantity cannot exceed contract quantity"))
    
    # Add this property
    @property
    def shipment_value(self):
        return self.quantity_shipped * self.contract.fob_price_pgk

    def __str__(self):
        return f"Shipment for {self.contract} on {self.shipment_date}"


class Payment(TimeStampedModel):
    """Model for contract payments"""

    # Add status field
    class PaymentStatus(models.TextChoices):
        PENDING = 'P', _('Pending')
        COMPLETED = 'C', _('Completed')
        FAILED = 'F', _('Failed')
    
    status = models.CharField(max_length=1, choices=PaymentStatus.choices, default='P')

    # Add payment reference field
    payment_reference = models.CharField(max_length=50, unique=True, blank=True, null=True)

    contract = models.ForeignKey(CoffeeContract, on_delete=models.CASCADE, related_name='payments', verbose_name=_("Contract"))
    amount = models.DecimalField(max_digits=12, decimal_places=2, verbose_name=_("Amount (USD)"))
    payment_date = models.DateField(verbose_name=_("Payment Date"))
    payment_method = models.CharField(max_length=50, verbose_name=_("Payment Method"))
    transaction_id = models.CharField(max_length=100, verbose_name=_("Transaction ID"))

    class Meta:
        ordering = ['-payment_date']
        verbose_name = _("Payment")
        verbose_name_plural = _("Payments")

    def __str__(self):
        return f"Payment of ${self.amount} for {self.contract}"


class ContractAmendment(TimeStampedModel):
    """Model for contract amendments"""
    contract = models.ForeignKey(CoffeeContract, on_delete=models.CASCADE, related_name='amendments', verbose_name=_("Contract"))
    amendment_date = models.DateField(verbose_name=_("Amendment Date"))
    description = models.TextField(verbose_name=_("Amendment Description"))
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='approved_amendments', verbose_name=_("Approved By"))

    class Meta:
        ordering = ['-amendment_date']
        verbose_name = _("Contract Amendment")
        verbose_name_plural = _("Contract Amendments")

    def __str__(self):
        return f"Amendment for {self.contract} on {self.amendment_date}"


class Levy(TimeStampedModel):
    """Model for export levies"""
    contract = models.OneToOneField(CoffeeContract, on_delete=models.CASCADE, related_name='levy', verbose_name=_("Contract"))
    levy_type = models.CharField(max_length=14, choices=[('EXPORTER', 'Exporter'), ('CONSIGNEE', 'Consignee'), ('BOTH', 'Both')], verbose_name=_("Levy Type"))
    levy_rate = models.DecimalField(max_digits=7, decimal_places=2, verbose_name=_("Levy Rate (%)"))
    levy_amount = models.DecimalField(max_digits=14, decimal_places=2, verbose_name=_("Levy Amount (USD)"))
    levy_date = models.DateField(verbose_name=_("Levy Date"))
    revenue_account = models.CharField(max_length=50, verbose_name=_("Revenue Account"))
    payment_method = models.CharField(max_length=50, verbose_name=_("Payment Method"))
    transaction_id = models.CharField(max_length=100, verbose_name=_("Transaction ID"))
    reconciliation_status = models.CharField(max_length=21, choices=[('RECONCILED', 'Reconciled'), ('UNRECONCILED', 'Unreconciled'), ('UNKNOWN', 'Unknown')], verbose_name=_("Reconciliation Status"))

    class Meta:
        ordering = ['-levy_date']
        verbose_name = _("Levy")
        verbose_name_plural = _("Levies")

    def __str__(self):
        return f"Levy for {self.contract} on {self.levy_date}"


class EconomicalAspect(models.Model):
    """Comprehensive economic analysis model for coffee contracts"""
    
    class CurrencyChoices(models.TextChoices):
        USD = 'USD', _('US Dollar')
        PGK = 'PGK', _('Papua New Guinean Kina')
        EUR = 'EUR', _('Euro')
        JPY = 'JPY', _('Japanese Yen')
        AUD = 'AUD', _('Australian Dollar')
        GBP = 'GBP', _('British Pound')
        CNY = 'CNY', _('Chinese Yuan')
    
    class PaymentMethodChoices(models.TextChoices):
        LC = 'LC', _('Letter of Credit')
        TT = 'TT', _('Telegraphic Transfer')
        DA = 'DA', _('Documents Against Acceptance')
        DP = 'DP', _('Documents Against Payment')
        OA = 'OA', _('Open Account')
        CAD = 'CAD', _('Cash Against Documents')
        CR = 'CR', _('Credit')
    
    class SustainabilityCertChoices(models.TextChoices):
        ORGANIC = 'ORG', _('Organic')
        FAIRTRADE = 'FT', _('Fairtrade')
        RAINFOREST = 'RA', _('Rainforest Alliance')
        UTZ = 'UTZ', _('UTZ Certified')
        DIRECT_TRADE = 'DT', _('Direct Trade')
        BIRD_FRIENDLY = 'BF', _('Bird Friendly')
        NONE = 'NO', _('None')

    contract = models.OneToOneField(
        'CoffeeContract',
        on_delete=models.CASCADE,
        related_name='economic_aspect',
        verbose_name=_("Coffee Contract")
    )

    # ===== Financial Section =====
    forex_earnings = MoneyField(
        max_digits=14,
        decimal_places=2,
        default_currency='USD',
        verbose_name=_("Forex Earnings")
    )
    exchange_rate = models.DecimalField(
        max_digits=10,
        decimal_places=4,
        verbose_name=_("Exchange Rate")
    )
    exchange_fluctuation = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        verbose_name=_("Exchange Fluctuation %"),
        null=True,
        blank=True
    )

    # ===== Payment Details =====
    payment_currency = models.CharField(
        max_length=3,
        choices=CurrencyChoices.choices,
        default='USD',
        verbose_name=_("Payment Currency")
    )
    payment_method = models.CharField(
        max_length=3,
        choices=PaymentMethodChoices.choices,
        verbose_name=_("Payment Method")
    )
    payment_terms = models.CharField(
        max_length=100,
        verbose_name=_("Payment Terms")
    )

    # ===== Taxes and Duties =====
    export_duty = MoneyField(
        max_digits=14,
        decimal_places=2,
        default_currency='PGK',
        verbose_name=_("Export Duty")
    )
    tax_exemptions = MoneyField(
        max_digits=14,
        decimal_places=2,
        default_currency='PGK',
        verbose_name=_("Tax Exemptions"),
        null=True,
        blank=True
    )

    # ===== Local Economic Impact =====
    local_transport_cost = MoneyField(
        max_digits=14,
        decimal_places=2,
        default_currency='PGK',
        verbose_name=_("Local Transport Cost")
    )
    processing_cost = MoneyField(
        max_digits=14,
        decimal_places=2,
        default_currency='PGK',
        verbose_name=_("Processing Cost")
    )
    farmer_income = MoneyField(
        max_digits=14,
        decimal_places=2,
        default_currency='PGK',
        verbose_name=_("Farmer Income")
    )

    # ===== Value Chain Analysis =====
    value_addition = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(0)],
        verbose_name=_("Value Addition %")
    )
    value_chain_efficiency = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        verbose_name=_("Value Chain Efficiency %"),
        null=True,
        blank=True
    )

    # ===== Employment =====
    direct_jobs = models.PositiveIntegerField(
        default=0,
        verbose_name=_("Direct Jobs")
    )
    indirect_jobs = models.PositiveIntegerField(
        default=0,
        verbose_name=_("Indirect Jobs")
    )

    # ===== Sustainability =====
    sustainability_premium = MoneyField(
        max_digits=14,
        decimal_places=2,
        default_currency='USD',
        verbose_name=_("Sustainability Premium")
    )
    certification = models.CharField(
        max_length=3,
        choices=SustainabilityCertChoices.choices,
        default='NO',
        verbose_name=_("Certification")
    )

    # ===== Meta Information =====
    notes = models.TextField(
        blank=True,
        verbose_name=_("Economic Notes")
    )
    documents = models.FileField(
        upload_to='economic_docs/',
        blank=True,
        null=True,
        verbose_name=_("Supporting Documents"),
        validators=[FileExtensionValidator(['pdf', 'doc', 'xls'])]
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("Economic Aspect")
        verbose_name_plural = _("Economic Aspects")
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['payment_currency']),
            models.Index(fields=['certification']),
        ]

    def __str__(self):
        return f"Economic Analysis for {self.contract}"

    @property
    def total_local_costs(self):
        return (self.local_transport_cost or 0) + (self.processing_cost or 0)

    @property
    def net_taxes(self):
        return (self.export_duty or 0) - (self.tax_exemptions or 0)

    @property
    def net_forex(self):
        if self.exchange_rate:
            return (self.forex_earnings or 0) - (self.total_local_costs / Decimal(self.exchange_rate))
        return self.forex_earnings or 0

    @property
    def total_jobs(self):
        return (self.direct_jobs or 0) + (self.indirect_jobs or 0)

    def clean(self):
        super().clean()
        if self.value_addition and self.value_addition > 100:
            raise ValidationError(_("Value addition cannot exceed 100%"))
        if self.value_chain_efficiency and self.value_chain_efficiency > 100:
            raise ValidationError(_("Value chain efficiency cannot exceed 100%"))

    def save(self, *args, **kwargs):
        if not self.exchange_rate and hasattr(self.contract, 'exchange_rate'):
            self.exchange_rate = self.contract.exchange_rate
        super().save(*args, **kwargs)


class AuditLog(models.Model):
    action = models.CharField(max_length=50)
    model = models.CharField(max_length=50)
    record_id = models.PositiveIntegerField()
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    timestamp = models.DateTimeField(auto_now_add=True)
    changes = models.JSONField()


class DocumentAttachment(models.Model):
    contract = models.ForeignKey(CoffeeContract, on_delete=models.CASCADE, related_name='attachments')
    file = models.FileField(upload_to='contract_docs/')
    description = models.CharField(max_length=200)
    uploaded_at = models.DateTimeField(auto_now_add=True)


# restored 

class CoffeeExport(TimeStampedModel):
    PROFORMA_CHOICES = [
        ('A1', 'Proforma A1'),
        ('A2', 'Proforma A2'),
    ]

    GRADE_CHOICES = [
        ('A', 'Grade A'),
        ('B', 'Grade B'),
        ('C', 'Grade C'),
        ('Y', 'Grade Y'),
        ('Y2', 'Grade Y2'),
        ('Y3', 'Grade Y3'),
        ('PB', 'Peaberry'),
        ('Other', 'Other'),
    ]

    SHIPMENT_MODE_CHOICES = [
        ('SEA', 'Sea'),
        ('AIR', 'Air'),
        ('LAND', 'Land'),
    ]

    STATUS_CHOICES = [
        ('DRAFT', 'Draft'),
        ('SUBMITTED', 'Submitted'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
        ('CANCELLED', 'Cancelled'),
    ]

    proforma_type = models.CharField(max_length=2, choices=PROFORMA_CHOICES, verbose_name=_("Proforma Type"))
    exporter = models.ForeignKey('Exporter', on_delete=models.PROTECT, related_name='coffee_exports', verbose_name=_("Exporter"))
    member_country = models.ForeignKey('Country', on_delete=models.PROTECT, related_name='coffee_exports', verbose_name=_("Member Country"))
    cic_contract_number = models.CharField(max_length=50, unique=True, verbose_name=_("CIC Contract Number"))
    overseas_contract_number = models.CharField(max_length=50, verbose_name=_("Overseas Contract Number"))
    date_of_contract = models.DateField(verbose_name=_("Date of Contract"))
    quantity_in_bags = models.PositiveSmallIntegerField(default=320, validators=[MinValueValidator(1)], verbose_name=_("Quantity in Bags"))
    total_kg_per_bag = models.PositiveSmallIntegerField(default=60, validators=[MinValueValidator(1)], verbose_name=_("Total KG per Bag"))
    grade = models.CharField(max_length=10, choices=GRADE_CHOICES, verbose_name=_("Coffee Grade"))
    diff_against_terminal = models.DecimalField(max_digits=10, decimal_places=2, verbose_name=_("Differential Against Terminal"))
    level_fixed = models.DecimalField(max_digits=10, decimal_places=2, verbose_name=_("Level Fixed"))
    date_contract_fixed = models.DateField(verbose_name=_("Date Contract Fixed"))
    outright_purchase = models.DecimalField(max_digits=10, decimal_places=2, verbose_name=_("Outright Purchase"))
    exchange_rate = models.DecimalField(max_digits=10, decimal_places=4, verbose_name=_("Exchange Rate"))
    fob_price_pgk = models.DecimalField(max_digits=14, decimal_places=2, verbose_name=_("FOB Price PGK"))
    buyer = models.CharField(max_length=100, verbose_name=_("Buyer"))
    buyer_location = models.CharField(max_length=100, verbose_name=_("Buyer Location"))
    port_of_destination = models.CharField(max_length=100, verbose_name=_("Port of Destination"))
    country_of_destination = models.ForeignKey('Country', on_delete=models.PROTECT, related_name='destination_coffee_exports', verbose_name=_("Country of Destination"))
    month_of_export = models.DateField(verbose_name=_("Month of Export"))
    shipment_mode = models.CharField(max_length=4, choices=SHIPMENT_MODE_CHOICES, default='SEA', verbose_name=_("Shipment Mode"))
    estimated_shipment_date = models.DateField(null=True, blank=True, verbose_name=_("Estimated Shipment Date"))
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='DRAFT', verbose_name=_("Contract Status"))
    moisture_content = models.DecimalField(max_digits=4, decimal_places=2, validators=[MinValueValidator(0), MaxValueValidator(100)], verbose_name=_("Moisture Content (%)"))
    comments = models.TextField(blank=True, verbose_name=_("Additional Comments"))

    # Fields specific to ProformaA2
    farmer = models.CharField(max_length=100, blank=True, null=True, verbose_name=_("Farmer Name"))
    province = models.CharField(max_length=50, blank=True, null=True, verbose_name=_("Province"))
    certificate_number = models.CharField(max_length=50, blank=True, null=True, unique=True, verbose_name=_("Certificate Number"))
    specialty_label = models.CharField(max_length=100, blank=True, verbose_name=_("Specialty Label"))

    # Fields for ContractID functionality
    series_counter = models.PositiveIntegerField(editable=False, verbose_name=_("Series Counter"))
    contract_id = models.SlugField(unique=True, editable=False, verbose_name=_("Contract ID"))

    class Meta:
        verbose_name = _("Coffee Export")
        verbose_name_plural = _("Coffee Exports")
        ordering = ['-created', 'exporter', 'series_counter']
        indexes = [
            models.Index(fields=['proforma_type']),
            models.Index(fields=['date_of_contract']),
            models.Index(fields=['exporter']),
            models.Index(fields=['buyer']),
            models.Index(fields=['month_of_export']),
            models.Index(fields=['status']),
            models.Index(fields=['farmer']),
            models.Index(fields=['province']),
            models.Index(fields=['certificate_number']),
        ]
        unique_together = ['exporter', 'member_country', 'series_counter']

    def save(self, *args, **kwargs):
        if not self.pk:
            self.set_series_counter()
            self.generate_contract_id()
        if not self.month_of_export:
            self.month_of_export = timezone.now().replace(day=1)
        self.full_clean()
        super().save(*args, **kwargs)

    def set_series_counter(self):
        last_export = CoffeeExport.objects.filter(
            exporter=self.exporter,
            member_country__member_status=self.member_country.member_status
        ).order_by('-series_counter').first()
        self.series_counter = (last_export.series_counter + 1) if last_export else 1

    def generate_contract_id(self):
        current_date = timezone.now()
        member_prefix = 'M' if self.member_country.member_status == Country.MemberStatus.MEMBER else 'NM'
        base_id = f"{member_prefix}{self.series_counter}-{self.exporter.id_number}-{current_date.month}-{current_date.year}"
        
        contract_id = base_id
        counter = 1
        while CoffeeExport.objects.filter(contract_id=contract_id).exists():
            contract_id = f"{base_id}-{counter}"
            counter += 1
        
        self.contract_id = contract_id
    
    def __str__(self):
        return self.contract_id
    
    class Meta:
        ordering = ['-created']
        verbose_name = "Coffee Export"
        verbose_name_plural = "Coffee Exports"

    def get_total_quantity_kg(self):
        return self.quantity_in_bags * self.total_kg_per_bag

    def clean(self):
        super().clean()
        if self.estimated_shipment_date and self.estimated_shipment_date < self.date_of_contract:
            raise ValidationError(_("Estimated shipment date cannot be earlier than the contract date."))
        
        if self.proforma_type == 'A2' and not all([self.farmer, self.province, self.certificate_number]):
            raise ValidationError(_("Farmer, Province, and Certificate Number are required for Proforma A2."))

    @property
    def total_contract_value_pgk(self):
        return self.fob_price_pgk * self.get_total_quantity_kg()

    @property
    def days_until_shipment(self):
        if self.estimated_shipment_date:
            return (self.estimated_shipment_date - timezone.now().date()).days
        return None

    @property
    def is_approved(self):
        return self.status == 'APPROVED'

    @property
    def can_be_edited(self):
        return self.status in ['DRAFT', 'SUBMITTED']

    @property
    def is_specialty_coffee(self):
        return self.proforma_type == 'A2' and bool(self.specialty_label)

    @property
    def is_recent_contract(self):
        return (timezone.now().date() - self.date_of_contract).days <= 30

    @property
    def month_year_export(self):
        return self.month_of_export.strftime('%b-%Y')


class ContractManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().select_related('member_country', 'exporter')


class Contract(TimeStampedModel):
    class ContractType(models.TextChoices):
        TYPE_A = 'A', _('Proforma A(i)')
        TYPE_B = 'B', _('Proforma A(ii)')

    class CoffeeGrade(models.TextChoices):
        SPECIALTY = 'SP', _('Specialty')
        PREMIUM = 'PR', _('Premium')
        COMMERCIAL = 'CM', _('Commercial')
        ROBUSTA = 'RB', _('Robusta')

    class ContractStatus(models.TextChoices):
        DRAFT = 'DR', _('Draft')
        NEW = 'N', _('New')
        REQUESTED = 'RE', _('Requested')
        PENDING = 'PE', _('Pending')
        APPROVED = 'AP', _('Approved')
        COMPLETED = 'CO', _('Completed')
        EXPORTED = 'EX', _('Exported')
        CANCELLED = 'CA', _('Cancelled')

    class PackagingMode(models.TextChoices):
        JUTE_BAG = 'JB', _('Jute Bag')
        GRAIN_PRO = 'GP', _('GrainPro Bag')
        VACUUM_PACK = 'VP', _('Vacuum Pack')
        BULK = 'BK', _('Bulk')
        LINED_JUTE_BAG = 'LJB', _('Lined Jute Bag')
        POLY_BAG = 'PB', _('Poly Bag')
        MULTIPLY_BAG = 'MB', _('Multiply Bag')
        HEAT_SEAL_BAG = 'HSB', _('Heat Seal Bag')
        PLASTIC_CRATE = 'PC', _('Plastic Crate')
        WOODEN_CRATE = 'WC', _('Wooden Crate')
        METAL_DRUM = 'MD', _('Metal Drum')

    exporter = models.ForeignKey('Exporter', on_delete=models.CASCADE, related_name='contracts', verbose_name=_("Exporter"))
    member_country = models.ForeignKey('Country', on_delete=models.CASCADE, related_name='contracts', verbose_name=_("Member Country"))
    contract_type = models.CharField(max_length=1, choices=ContractType.choices, verbose_name=_("Contract Type"))
    coffee_grade = models.CharField(max_length=2, choices=CoffeeGrade.choices, verbose_name=_("Coffee Grade"))
    contract_status = models.CharField(max_length=2, choices=ContractStatus.choices, default=ContractStatus.DRAFT, verbose_name=_("Contract Status"))
    packaging_mode = models.CharField(max_length=3, choices=PackagingMode.choices, verbose_name=_("Packaging Mode"))
    quantity = models.DecimalField(max_digits=10, decimal_places=2, verbose_name=_("Quantity (kg)"))
    unit_price = models.DecimalField(max_digits=10, decimal_places=2, verbose_name=_("Unit Price (USD/kg)"))
    total_value = models.DecimalField(max_digits=12, decimal_places=2, verbose_name=_("Total Value (USD)"))
    coffee_variety = models.ForeignKey('CoffeeVariety', on_delete=models.SET_NULL, null=True, related_name='contracts', verbose_name=_("Coffee Variety"))
    shipment_date = models.DateField(verbose_name=_("Shipment Date"))
    port_of_loading = models.CharField(max_length=100, verbose_name=_("Port of Loading"))
    port_of_destination = models.CharField(max_length=100, verbose_name=_("Port of Destination"))
    buyer_name = models.CharField(max_length=100, verbose_name=_("Buyer Name"))
    buyer_address = models.TextField(verbose_name=_("Buyer Address"))
    buyer_country = models.ForeignKey('Country', on_delete=models.SET_NULL, null=True, related_name='buyer_contracts', verbose_name=_("Buyer Country"))
    
    # New fields for ContractID functionality
    series_counter = models.PositiveIntegerField(editable=False, verbose_name=_("Series Counter"))
    contract_id = models.SlugField(unique=True, editable=False, verbose_name=_("Contract ID"))

    objects = ContractManager()

    def save(self, *args, **kwargs):
        if not self.pk:
            self.set_series_counter()
            self.generate_contract_id()
        super().save(*args, **kwargs)

    def set_series_counter(self):
        last_contract = Contract.objects.filter(
            exporter=self.exporter,
            member_country__member_status=self.member_country.member_status
        ).order_by('-series_counter').first()
        self.series_counter = (last_contract.series_counter + 1) if last_contract else 1

    def generate_contract_id(self):
        current_date = datetime.now()
        member_prefix = 'M' if self.member_country.member_status == Country.MemberStatus.MEMBER else 'NM'
        base_id = f"{member_prefix}{self.series_counter}-{self.exporter.id_number}-{current_date.month}-{current_date.year}"
        
        contract_id = base_id
        counter = 1
        while Contract.objects.filter(contract_id=contract_id).exists():
            contract_id = f"{base_id}-{counter}"
            counter += 1
        
        self.contract_id = contract_id

    def __str__(self):
        return self.contract_id

    class Meta:
        ordering = ['-created', 'exporter', 'series_counter']
        verbose_name = _('Contract')
        verbose_name_plural = _('Contracts')
        unique_together = ['exporter', 'member_country', 'series_counter']

class ContractID(TimeStampedModel):
    class ContractStatus(models.TextChoices):
        DRAFT = 'DR', _('Draft')

    exporter = models.ForeignKey(
        'Exporter',
        on_delete=models.CASCADE,
        related_name='contract_ids',
        verbose_name=_("Exporter"),
        editable=False
    )
    country = models.ForeignKey(
        'Country',
        on_delete=models.CASCADE,
        related_name='contract_ids',
        verbose_name=_("Country")
    )
    status = models.CharField(
        max_length=2,
        choices=ContractStatus.choices,
        default=ContractStatus.DRAFT,
        verbose_name=_('Contract Status'),
        editable=False
    )
    series_counter = models.PositiveIntegerField(
        editable=False,
        verbose_name=_("Series Counter")
    )
    slug = models.SlugField(
        unique=True,
        blank=True,
        null=True,
        verbose_name="Contract ID"
    )

    def save(self, *args, **kwargs):
        if not self.pk:
            self.set_series_counter()
            self.generate_slug()
        super().save(*args, **kwargs)

    def set_series_counter(self):
        last_contractid = ContractID.objects.filter(
            exporter=self.exporter,
            country__member_status=self.country.member_status
        ).order_by('-series_counter').first()
        self.series_counter = (last_contractid.series_counter + 1) if last_contractid else 1

    def generate_slug(self):
        current_date = datetime.now()
        member_prefix = 'M' if self.country.member_status == Country.MemberStatus.MEMBER else 'NM'
        base_slug = f"{member_prefix}{self.series_counter}-{self.exporter.id_number}-{current_date.month}-{current_date.year}"
        
        slug = base_slug
        counter = 1
        while ContractID.objects.filter(slug=slug).exists():
            slug = f"{base_slug}-{counter}"
            counter += 1
        
        self.slug = slug

    def __str__(self):
        return self.slug

    class Meta:
        ordering = ['-created', 'exporter', 'series_counter']
        verbose_name = _('Contract ID')
        verbose_name_plural = _('Contract IDs')
        unique_together = ['exporter', 'country', 'series_counter']


class QcVerifiedContractManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().select_related('country', 'exporter')

class QcVerifiedContract(TimeStampedModel):
    STATUS_CHOICES = [
        ('DRAFT', 'Draft'),
        ('NEW', 'New'),
        ('REQUESTED', 'Requested'),
        ('PENDING', 'Pending'),
        ('SUBMITTED', 'Submitted'),
        ('APPROVED', 'Approved'),
        ('EXPORTED', 'Exported'),
        ('REJECTED', 'Rejected'),
        ('CANCELLED', 'Cancelled'),
        ('VOID', 'Void'),
    ]

    GRADE_CHOICES = [
        ('A', 'Grade A'),
        ('B', 'Grade B'),
        ('C', 'Grade C'),
        ('Y', 'Grade Y'),
        ('Y2', 'Grade Y2'),
        ('Y3', 'Grade Y3'),
        ('PB', 'Peaberry'),
        ('Other', 'Other'),
    ]

    SHIPMENT_MODE_CHOICES = [
        ('SEA', 'Sea'),
        ('AIR', 'Air'),
        ('LAND', 'Land'),
    ]

    class PackagingMode(models.TextChoices):
        JUTE_BAG = 'JB', _('Jute Bag')
        GRAIN_PRO = 'GP', _('GrainPro Bag')
        VACUUM_PACK = 'VP', _('Vacuum Pack')
        BULK = 'BK', _('Bulk')
        LINED_JUTE_BAG = 'LJB', _('Lined Jute Bag')
        POLY_BAG = 'PB', _('Poly Bag')
        MULTIPLY_BAG = 'MB', _('Multiply Bag')
        HEAT_SEAL_BAG = 'HSB', _('Heat Seal Bag')
        PLASTIC_CRATE = 'PC', _('Plastic Crate')
        WOODEN_CRATE = 'WC', _('Wooden Crate')
        METAL_DRUM = 'MD', _('Metal Drum')

    # Contract Details
    proforma_type = models.CharField(max_length=2, choices=[('A1', 'Proforma A1'), ('A2', 'Proforma A2')], verbose_name=_("Proforma Type"))
    exporter = models.ForeignKey('Exporter', on_delete=models.PROTECT, related_name='qc_verified_contracts', verbose_name=_("Exporter"), blank=True, null=True)
    country = models.ForeignKey('Country', on_delete=models.PROTECT, related_name='qc_verified_contracts', verbose_name=_("Country"))
    cic_contract_number = models.CharField(max_length=50, unique=True, verbose_name=_("CIC Contract Number"))
    overseas_contract_number = models.CharField(max_length=50, blank=True, null=True, verbose_name=_("Overseas Contract Number"))
    coffee_grade = models.CharField(max_length=10, choices=GRADE_CHOICES, verbose_name=_("Coffee Grade"))
    shipment_mode = models.CharField(max_length=4, choices=SHIPMENT_MODE_CHOICES, default='SEA', verbose_name=_("Shipment Mode"))
    packaging_mode = models.CharField(max_length=3, choices=PackagingMode.choices, verbose_name=_("Packaging Mode"))
    
    # Quantity and Pricing
    quantity_in_bags = models.DecimalField(max_digits=10, decimal_places=2, verbose_name=_("Quantity in Bags"))
    total_kg_per_bag = models.DecimalField(max_digits=10, decimal_places=2, verbose_name=_("Total Kg per Bag"))
    diff_against_terminal = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True, verbose_name=_("Differential Against Terminal"))
    level_fixed = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True, verbose_name=_("Level Fixed"))
    date_contract_fixed = models.DateField(blank=True, null=True, verbose_name=_("Date Contract Fixed"))
    outright_purchase = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True, verbose_name=_("Outright Purchase"))
    exchange_rate = models.DecimalField(max_digits=10, decimal_places=4, blank=True, null=True, verbose_name=_("Exchange Rate"))
    fob_price_pgk = models.DecimalField(max_digits=12, decimal_places=2, verbose_name=_("FOB Price (PGK)"))

    # Buyer and Shipping Details
    buyer = models.CharField(max_length=100, verbose_name=_("Buyer"))
    buyer_location = models.CharField(max_length=100, verbose_name=_("Buyer Location"))
    port_of_loading = models.CharField(max_length=100, verbose_name=_("Port of Loading"))
    port_of_destination = models.CharField(max_length=100, verbose_name=_("Port of Destination"))
    country_of_destination = models.ForeignKey('Country', on_delete=models.PROTECT, related_name='qc_verified_contracts_destination', verbose_name=_("Country of Destination"))
    
    # Dates and Status
    month_of_export = models.DateField(verbose_name=_("Month of Export"))
    date_of_contract = models.DateField(verbose_name=_("Date of Contract"))
    estimated_shipment_date = models.DateField(verbose_name=_("Estimated Shipment Date"))
    actual_shipment_date = models.DateField(null=True, blank=True, verbose_name=_("Actual Shipment Date"))
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='DRAFT', verbose_name=_("Contract Status"))

    # Additional Details
    comments = models.TextField(blank=True, null=True, verbose_name=_("Comments"))
    qr_code = models.ImageField(upload_to='qr_codes/', blank=True, null=True, editable=False, verbose_name=_("QR Code"))

    # Quality Control fields
    class ProcessingMethods(models.TextChoices):
        WASHED = 'W', _('Washed (or Wet) Process')
        NATURAL = 'N', _('Natural (or Dry) Process')
        HONEY = 'H', _('Honey (or Semi-Washed) Process')
        PULPED_NATURAL = 'P', _('Pulped Natural (or Semi-Washed) Process')
        WET_HULLED = 'W-H', _('Wet-Hulled (or Giling Basah)')
        MONSOON = 'M', _('Monsoon Process')
        DRYING_ON_TREE = 'D-T', _('Drying on the Tree')
        FERMENTATION = 'F', _('Fermentation (Natural or Controlled)')

    quality_check_date = models.DateField(null=True, blank=True, verbose_name=_('Quality Check Date'))
    sampling_date = models.DateField(null=True, blank=True, verbose_name=_('Sampling Date'))
    testing_date = models.DateField(null=True, blank=True, verbose_name=_('Testing Date'))
    processing_method = models.CharField(max_length=10, choices=ProcessingMethods.choices, null=True, blank=True, verbose_name=_('Processing Method'))
    screen_size = models.CharField(max_length=10, blank=True, null=True, verbose_name=_('Screen Size'))
    moisture_content = models.DecimalField(max_digits=5, decimal_places=2, blank=True, null=True, verbose_name=_("Moisture Content (%)"))

    # Cupping Scores
    fragrance_aroma = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], null=True, blank=True, verbose_name=_('Fragrance/Aroma'))
    flavor = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], null=True, blank=True, verbose_name=_('Flavor'))
    aftertaste = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], null=True, blank=True, verbose_name=_('Aftertaste'))
    acidity = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], null=True, blank=True, verbose_name=_('Acidity'))
    body = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], null=True, blank=True, verbose_name=_('Body'))
    balance = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], null=True, blank=True, verbose_name=_('Balance'))
    uniformity = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], null=True, blank=True, verbose_name=_('Uniformity'))
    clean_cup = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], null=True, blank=True, verbose_name=_('Clean Cup'))
    sweetness = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], null=True, blank=True, verbose_name=_('Sweetness'))
    overall = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], null=True, blank=True, verbose_name=_('Overall'))

    # New fields for ContractID functionality
    series_counter = models.PositiveIntegerField(editable=False, verbose_name=_("Series Counter"))
    contract_id = models.CharField(max_length=100, unique=True, editable=False, verbose_name=_("Contract ID"))
    
    # New automated fields for year and month
    year = models.PositiveIntegerField(editable=False, verbose_name=_("Year"))
    month = models.PositiveIntegerField(editable=False, verbose_name=_("Month"))

    objects = QcVerifiedContractManager()

    def save(self, *args, **kwargs):
        if not self.pk:
            self.set_series_counter()
            self._generate_unique_contract_id()
        
        # Set year and month based on the modified date
        self.year = self.modified.year
        self.month = self.modified.month

        super().save(*args, **kwargs)
        if not self.qr_code:
            self.generate_qr_code()
            super().save(update_fields=['qr_code'])

    def set_series_counter(self):
        last_contract = QcVerifiedContract.objects.filter(
            exporter=self.exporter
        ).order_by('-series_counter').first()
        self.series_counter = (last_contract.series_counter + 1) if last_contract else 1

    def _generate_unique_contract_id(self):
        member_prefix = 'M' if self.country.member_status == 'MEMBER' else 'NM'
        contract_date = self.date_of_contract or timezone.now().date()
        base_id = f"{member_prefix}{self.series_counter}-{self.exporter.id_number}-{contract_date.month}-{contract_date.year}"
        
        contract_id = base_id
        counter = 1
        while QcVerifiedContract.objects.filter(contract_id=contract_id).exists():
            contract_id = f"{base_id}-{counter}"
            counter += 1
        
        self.contract_id = contract_id

    def generate_qr_code(self):
        qr_url = f"{settings.SITE_URL}/coffee_export/{self.pk}/"
        qr_img = qrcode.make(qr_url)
        buffer = BytesIO()
        qr_img.save(buffer, format="PNG")
        buffer.seek(0)
        file_name = f"qr_code_{self.pk}.png"
        self.qr_code.save(file_name, File(buffer), save=False)

    def clean(self):
        super().clean()
        if self.estimated_shipment_date and self.estimated_shipment_date < self.date_of_contract:
            raise ValidationError(_("Estimated shipment date cannot be earlier than the contract date."))
        if self.quality_check_date and self.sampling_date and self.testing_date:
            if self.quality_check_date < self.sampling_date:
                raise ValidationError(_("Quality check date cannot be before the sampling date."))
            if self.quality_check_date < self.testing_date:
                raise ValidationError(_("Quality check date cannot be before the testing date."))
            if self.sampling_date > self.testing_date:
                raise ValidationError(_("Sampling date cannot be after the testing date."))

    
    @property
    def total_weight(self):
        return self.quantity_in_bags * self.total_kg_per_bag

    @property
    def total_cup_points(self):
        return sum(getattr(self, attr) or 0 for attr in ['fragrance_aroma', 'flavor', 'aftertaste', 'acidity', 'body', 'balance', 'uniformity', 'clean_cup', 'sweetness', 'overall'])

    def get_status_display(self):
        return dict(self.STATUS_CHOICES).get(self.status, self.status)

    def is_editable(self):
        return self.status in ['DRAFT', 'NEW', 'REQUESTED']

    def __str__(self):
        return self.contract_id

    class Meta:
        verbose_name = _('QC Verified Contract')
        verbose_name_plural = _('QC Verified Contracts')
        ordering = ['-created']
        indexes = [
            models.Index(fields=['modified']),
            models.Index(fields=['year']),
            models.Index(fields=['month']),
            models.Index(fields=['coffee_grade']),
            models.Index(fields=['status']),
            models.Index(fields=['date_of_contract']),
        ]

class QualityControl(TimeStampedModel):
    """Model for quality control of coffee shipments."""
    PROCESSING_METHODS = [
        ('W', 'Washed (or Wet) Process'),
        ('N', 'Natural (or Dry) Process'),
        ('H', 'Honey (or Semi-Washed) Process'),
        ('P', 'Pulped Natural (or Semi-Washed) Process'),
        ('W-H', 'Wet-Hulled (or Giling Basah)'),
        ('M', 'Monsoon Process'),
        ('D-T', 'Drying on the Tree'),
        ('F', 'Fermentation (Natural or Controlled)'),
    ]
    contract = models.OneToOneField(Contract, on_delete=models.CASCADE, related_name='contracts', verbose_name='Contract ID Number', blank="True", null="True")
    quality_check_date = models.DateField(verbose_name='Quality Check Date')
    sampling_date = models.DateField(verbose_name='Sampling Date')
    testing_date = models.DateField(verbose_name='Testing Date')
    processing_method = models.CharField(max_length=10, choices=PROCESSING_METHODS, verbose_name='Processing Method')
    fragrance_aroma = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], verbose_name='Fragrance/Aroma')
    flavor = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], verbose_name='Flavor')
    aftertaste = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], verbose_name='Aftertaste')
    acidity = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], verbose_name='Acidity')
    body = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], verbose_name='Body')
    balance = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], verbose_name='Balance')
    uniformity = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], verbose_name='Uniformity')
    clean_cup = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], verbose_name='Clean Cup')
    sweetness = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], verbose_name='Sweetness')
    overall = models.PositiveIntegerField(validators=[MinValueValidator(0), MaxValueValidator(10)], verbose_name='Overall')

    @property
    def total_cup_points(self):
        return sum([
            self.fragrance_aroma, self.flavor, self.aftertaste, self.acidity,
            self.body, self.balance, self.uniformity, self.clean_cup,
            self.sweetness, self.overall
        ])

    def __str__(self):
        return f"{self.contract}-Qv"

    class Meta:
        verbose_name = 'Quality Control'
        verbose_name_plural = 'Quality Controls'
        ordering = ['-quality_check_date']


