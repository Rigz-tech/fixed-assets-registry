import datetime
import os
import re
from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO

import qrcode
from barcode.writer import ImageWriter
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files import File
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Avg, Count, Index, Sum
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _


class Category(models.Model):
    ASSET_TYPE_CHOICES = [
        ('VEHICLES', 'Vehicles'),
        ('BUILDINGS_AND_PROPERTY', 'Buildings & Property'),
        ('EQUIPMENT_AND_MACHINERY', 'Equipment & Machinery'),
        ('FURNITURE_AND_FIXTURES', 'Furniture & Fixtures'),
        ('IT_AND_ELECTRONICS', 'IT & Electronics'),
        ('MEDIA_AND_COMMUNICATIONS', 'Media & Communications'),
        ('OTHER', 'Other'),
    ]

    # Map asset types to default codes
    ASSET_TYPE_CODES = {
        'VEHICLES': 'VEH',
        'BUILDINGS_AND_PROPERTY': 'BLD',
        'EQUIPMENT_AND_MACHINERY': 'EQP',
        'FURNITURE_AND_FIXTURES': 'FUR',
        'IT_AND_ELECTRONICS': 'IT',
        'MEDIA_AND_COMMUNICATIONS': 'MED',
        'OTHER': 'OTH'
    }

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='category_inventory_items')
    name = models.CharField(max_length=200)
    code = models.CharField(max_length=10, blank=True, help_text="Category code for SKU, e.g., VEH for Vehicle")
    parent = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='subcategories')
    description = models.TextField(blank=True)
    asset_type = models.CharField(max_length=30, choices=ASSET_TYPE_CHOICES, default='OTHER', help_text="Type of asset category")

    class Meta:
        verbose_name_plural = 'categories'
        ordering = ['name']
        indexes = [
            models.Index(fields=['name']),
            models.Index(fields=['asset_type']),
            models.Index(fields=['code']),  # Added for better querying
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'code'],
                name='unique_user_category_code'
            ),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        """Save with auto-generated code if not provided"""
        # Generate code before saving if it's empty
        if not self.code or self.code.strip() == '':
            self.code = self.generate_optimal_code()
        
        # Ensure code is unique for this user
        self._make_code_unique()
        
        # Clean and validate before saving
        self.clean()
        
        super().save(*args, **kwargs)
    
    def generate_optimal_code(self):
        """Generate the best possible code using multiple strategies"""
        
        # Strategy 1: Use asset type mapping
        asset_code = self.ASSET_TYPE_CODES.get(self.asset_type)
        if asset_code:
            return asset_code
        
        # Strategy 2: If it's a subcategory, incorporate parent info
        if self.parent and self.parent.code:
            base_code = self.parent.code
            # Find the next available suffix for this parent
            return self._get_next_subcategory_code(base_code)
        
        # Strategy 3: Generate from name
        return self.generate_code_from_name()
    
    def _get_next_subcategory_code(self, base_code):
        """Get next available code for subcategories under a parent"""
        # Get existing subcategory codes for this parent
        existing_codes = Category.objects.filter(
            parent=self.parent,
            user=self.user
        ).exclude(pk=self.pk).values_list('code', flat=True)
        
        # Find existing suffixes
        used_suffixes = set()
        for code in existing_codes:
            if code.startswith(base_code):
                suffix = code[len(base_code):]
                if suffix and suffix.isalpha() and len(suffix) == 1:
                    used_suffixes.add(suffix)
        
        # Find first available letter suffix
        for letter in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ':
            if letter not in used_suffixes:
                return f"{base_code}{letter}"
        
        # If all letters used, use numbers
        for i in range(1, 100):
            candidate = f"{base_code}{i}"
            if candidate not in existing_codes:
                return candidate
        
        return f"{base_code}X"
    
    def generate_code_from_name(self):
        """Generate code from category name intelligently"""
        if not self.name:
            return 'GEN'
        
        # Clean the name: remove special chars, extra spaces
        cleaned_name = re.sub(r'[^\w\s]', '', self.name.upper().strip())
        words = cleaned_name.split()
        
        if not words:
            return 'GEN'
        
        # Remove common words
        common_words = {'AND', 'THE', 'OF', 'FOR', 'WITH', 'WITHOUT', '&'}
        meaningful_words = [word for word in words if word not in common_words]
        
        if not meaningful_words:
            meaningful_words = words  # Use all words if all are common
        
        if len(meaningful_words) == 1:
            word = meaningful_words[0]
            # For single words, prefer first 3 letters
            if len(word) <= 3:
                return word
            else:
                # Try to get meaningful abbreviation
                # Take first letter + next two consonants if possible
                consonants = ''.join([c for c in word if c not in 'AEIOU'])
                if len(consonants) >= 2:
                    return word[0] + consonants[:2]
                else:
                    return word[:3]
        else:
            # For multiple words, use first letters
            code = ''.join(word[0] for word in meaningful_words[:3])
            return code if len(code) >= 2 else self._pad_code(code)
    
    def _pad_code(self, code):
        """Pad short codes to minimum 2 characters"""
        if len(code) == 0:
            return 'XX'
        elif len(code) == 1:
            return code + 'X'
        return code
    
    def _make_code_unique(self):
        """Ensure the code is unique across categories for this user"""
        if not self.code:
            return
        
        original_code = self.code.upper().strip()
        self.code = original_code
        
        # Check for duplicates for this user
        counter = 1
        while Category.objects.filter(
            user=self.user, 
            code=self.code
        ).exclude(pk=self.pk).exists():
            
            if len(original_code) >= 8:  # Code is getting too long
                # Truncate and add number
                base_code = original_code[:6]
                self.code = f"{base_code}{counter}"
            else:
                self.code = f"{original_code}{counter}"
            
            counter += 1
            
            # Safety break
            if counter > 999:
                self.code = f"{original_code}{self.pk or 'X'}"
                break
    
    @property
    def is_vehicle_related(self):
        """Check if this category is vehicle-related"""
        return self.asset_type == 'VEHICLES'
    
    @property 
    def is_building_related(self):
        """Check if this category is building/property-related"""
        return self.asset_type == 'BUILDINGS_AND_PROPERTY'
    
    @property
    def full_hierarchy_name(self):
        """Get full category hierarchy as string"""
        if self.parent:
            return f"{self.parent.full_hierarchy_name} > {self.name}"
        return self.name
    
    @property
    def subcategory_count(self):
        """Get number of direct subcategories"""
        return self.subcategories.count()
    
    @property
    def item_count(self):
        """Get number of inventory items in this category"""
        from your_app.models import InventoryItem  # Replace with your actual app
        return InventoryItem.objects.filter(category=self, is_deleted=False).count()

    def get_all_descendants(self):
        """Get all descendant categories (children, grandchildren, etc.)"""
        descendants = []
        for child in self.subcategories.all():
            descendants.append(child)
            descendants.extend(child.get_all_descendants())
        return descendants

    def clean(self):
        """Validate the category instance"""
        errors = {}
        
        # Validate asset_type
        if self.asset_type not in [choice[0] for choice in self.ASSET_TYPE_CHOICES]:
            errors['asset_type'] = f"Invalid asset type. Must be one of: {', '.join([choice[0] for choice in self.ASSET_TYPE_CHOICES])}"
        
        # Prevent circular parent relationships
        if self.parent:
            if self.parent == self:
                errors['parent'] = "A category cannot be its own parent."
            elif self.pk and self.parent in self.get_all_descendants():
                errors['parent'] = "Cannot set parent to a descendant category (would create circular relationship)."
        
        # Validate code format
        if self.code:
            if not re.match(r'^[A-Z0-9]{2,10}$', self.code):
                errors['code'] = "Code must be 2-10 uppercase alphanumeric characters."
        
        if errors:
            raise ValidationError(errors)
        
        super().clean()

    @classmethod
    def get_asset_type_choices_with_codes(cls):
        """Get asset types with their default codes for forms"""
        return [
            (choice[0], f"{choice[1]} ({cls.ASSET_TYPE_CODES.get(choice[0], 'GEN')})")
            for choice in cls.ASSET_TYPE_CHOICES
        ]

    @classmethod
    def generate_category_report(cls, user):
        """Generate a report of categories and their usage"""
        categories = cls.objects.filter(user=user).select_related('parent')
        
        report = []
        for category in categories:
            report.append({
                'name': category.name,
                'code': category.code,
                'asset_type': category.get_asset_type_display(),
                'parent': category.parent.name if category.parent else 'None',
                'subcategory_count': category.subcategory_count,
                'item_count': category.item_count,
                'full_hierarchy': category.full_hierarchy_name,
            })
        
        return report


class Program(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='program_inventory_items')
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    
    class Meta:
        ordering = ['name']
        indexes = [models.Index(fields=['name'])]
        verbose_name_plural = 'programs'
    
    def __str__(self):
        return self.name
    

class Office(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='office_inventory_items')
    name = models.CharField(max_length=200)
    acronym = models.CharField(max_length=10, blank=True, help_text="Office acronym for SKU, e.g., HQ for Head Office")
    
    class Meta:
        ordering = ['name']
        indexes = [models.Index(fields=['name'])]
        verbose_name_plural = 'offices'
    
    def __str__(self):
        return self.name


class Supplier(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='supplier_inventory_items')
    name = models.CharField(max_length=200)
    contact_person = models.CharField(max_length=100, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=20, validators=[
        RegexValidator(regex=r'^\+?1?\d{9,15}$', message="Phone number format: '+999999999'")])
    address = models.TextField(blank=True)

    def __str__(self):
        return self.name


class Unit(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='Unit_inventory_items')
    name = models.CharField(max_length=50)  # e.g., "Piece"
    abbreviation = models.CharField(max_length=10)  # e.g., "pc"

    def __str__(self):
        return f"{self.name} ({self.abbreviation})"


class Location(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='location_inventory_items')
    name = models.CharField(max_length=100)  # e.g., "Goroka", "Aiyura"
    description = models.TextField(blank=True)

    def __str__(self):
        return self.name


class Tender(models.Model):
    TENDER_STATUS_CHOICES = [
        ('DRAFT', 'Draft'),
        ('PUBLISHED', 'Published'),
        ('OPEN', 'Open for Bidding'),
        ('UNDER_REVIEW', 'Under Review'),
        ('AWARDED', 'Awarded'),
        ('COMPLETED', 'Completed'),
        ('CANCELLED', 'Cancelled'),
    ]
    
    BID_TYPE_CHOICES = [
        ('OPEN', 'Open Bidding'),
        ('SELECTIVE', 'Selective Bidding'),
        ('LIMITED', 'Limited Bidding'),
    ]
    
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='tenders')
    tender_number = models.CharField(max_length=100, unique=True, help_text="Unique tender identification number")
    title = models.CharField(max_length=500, help_text="Title of the tender")
    description = models.TextField(blank=True, help_text="Detailed description of the tender")
    
    publication_date = models.DateField(default=date.today, help_text="Date when tender was published")
    bid_opening_date = models.DateField(help_text="Date when bids will be opened")
    bid_closing_date = models.DateField(help_text="Last date for bid submission")
    award_date = models.DateField(null=True, blank=True, help_text="Date when tender was awarded")
    completion_date = models.DateField(null=True, blank=True, help_text="Date when tender process completed")
    
    status = models.CharField(max_length=20, choices=TENDER_STATUS_CHOICES, default='DRAFT')
    bid_type = models.CharField(max_length=20, choices=BID_TYPE_CHOICES, default='OPEN')
    estimated_value = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True, help_text="Estimated value of tender")
    security_deposit = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True, help_text="Bid security deposit amount")
    tender_document = models.FileField(upload_to='tender_documents/', null=True, blank=True, help_text="Tender document file")
    
    budget_allocation = models.CharField(max_length=200, blank=True, help_text="Budget source or allocation")
    financial_year = models.CharField(max_length=9, blank=True, help_text="Financial year e.g., 2024-2025")
    
    tender_authority = models.CharField(max_length=300, help_text="Name of tender issuing authority")
    contact_person = models.CharField(max_length=100, blank=True)
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=20, blank=True, validators=[
        RegexValidator(regex=r'^\+?1?\d{9,15}$', message="Phone number format: '+999999999'")])
    
    created_date = models.DateTimeField(auto_now_add=True)
    last_updated = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True)
    
    class Meta:
        ordering = ['-publication_date']
        indexes = [
            models.Index(fields=['tender_number']),
            models.Index(fields=['status']),
            models.Index(fields=['bid_closing_date']),
        ]
        verbose_name_plural = 'Tenders'
    
    def __str__(self):
        return f"{self.tender_number} - {self.title}"
    
    @property
    def is_open_for_bids(self):
        today = date.today()
        return (self.status in ['PUBLISHED', 'OPEN'] and 
                self.bid_closing_date >= today)
    
    @property
    def days_remaining(self):
        if self.bid_closing_date:
            delta = self.bid_closing_date - date.today()
            return max(0, delta.days)
        return 0
    
    @property
    def total_items(self):
        return self.tender_items.count()
    
    @property
    def total_reserve_value(self):
        total = self.tender_items.aggregate(
            total=Sum('tender_reserve_price')
        )['total']
        return total or 0
    
    @property
    def items_sold_count(self):
        return self.tender_items.filter(tender_status='TENDER_SOLD').count()
    
    @property
    def total_sale_value(self):
        total = self.tender_items.filter(tender_status='TENDER_SOLD').aggregate(
            total=Sum('tender_sale_price')
        )['total']
        return total or 0
    
    def close_tender(self):
        if self.status != 'COMPLETED':
            self.status = 'COMPLETED'
            self.completion_date = date.today()
            self.save()
            
            unsold_items = self.tender_items.exclude(tender_status='TENDER_SOLD')
            for item in unsold_items:
                item.tender_status = 'TENDER_CANCELLED'
                item.save()
    
    def cancel_tender(self):
        if self.status != 'CANCELLED':
            self.status = 'CANCELLED'
            self.completion_date = date.today()
            self.save()
            
            for item in self.tender_items.all():
                item.cancel_tender()


class InventoryTransaction(models.Model):
    TRANSACTION_TYPE_CHOICES = [
        ('PURCHASE', 'Purchase'),
        ('SALE', 'Sale'),
        ('ADJUSTMENT', 'Adjustment'),
        ('TENDER_SALE', 'Tender Sale'),
        ('DISPOSAL', 'Disposal'),
    ]

    item = models.ForeignKey('InventoryItem', on_delete=models.CASCADE, related_name='transactions')
    transaction_type = models.CharField(max_length=20, choices=TRANSACTION_TYPE_CHOICES)
    quantity = models.IntegerField(validators=[MinValueValidator(1)])
    unit_cost = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    transaction_date = models.DateField(default=date.today)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    note = models.TextField(blank=True)

    class Meta:
        ordering = ['transaction_date']
        indexes = [
            models.Index(fields=['item', 'transaction_date']),
            models.Index(fields=['transaction_type']),
        ]

    def __str__(self):
        return f"{self.transaction_type} - {self.item.name} ({self.quantity} units)"


class VehicleMaintenance(models.Model):
    MAINTENANCE_TYPE_CHOICES = [
        ('OIL_CHANGE', 'Oil Change'),
        ('TIRE_REPLACEMENT', 'Tire Replacement'),
        ('BRAKE_SERVICE', 'Brake Service'),
        ('ENGINE_REPAIR', 'Engine Repair'),
        ('GENERAL_SERVICE', 'General Service'),
        ('OTHER', 'Other'),
    ]

    CADENCE_CHOICES = [
        ('once', 'One-Time'),
        ('daily', 'Daily'),
        ('weekly', 'Weekly'),
        ('monthly', 'Monthly'),
        ('quarterly', 'Quarterly'),
        ('biannually', 'Biannually'),
        ('annually', 'Annually'),
    ]

    item = models.ForeignKey('InventoryItem', on_delete=models.CASCADE, related_name='maintenance_records')
    maintenance_type = models.CharField(max_length=20, choices=MAINTENANCE_TYPE_CHOICES, default='GENERAL_SERVICE')
    service_date = models.DateField(default=date.today)
    cost = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)], null=True, blank=True)
    service_provider = models.CharField(max_length=200, blank=True, help_text="Name of the service provider")
    description = models.TextField(blank=True, help_text="Details of the maintenance performed")
    odometer_reading = models.PositiveIntegerField(null=True, blank=True, help_text="Odometer reading at time of service")
    next_service_date = models.DateField(null=True, blank=True, help_text="Scheduled date for next service")
    is_scheduled = models.BooleanField(default=False, help_text="Is this a recurring scheduled maintenance?")
    cadence = models.CharField(max_length=20, choices=CADENCE_CHOICES, default='once', help_text="Frequency of recurring maintenance")
    interval_days = models.PositiveIntegerField(null=True, blank=True, help_text="Custom interval in days for recurring maintenance")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    created_date = models.DateTimeField(auto_now_add=True)
    last_updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-service_date']
        indexes = [
            models.Index(fields=['item', 'service_date']),
            models.Index(fields=['maintenance_type']),
            models.Index(fields=['next_service_date']),
            models.Index(fields=['is_scheduled']),
        ]

    def __str__(self):
        return f"{self.get_maintenance_type_display()} for {self.item.name} on {self.service_date}"

    def calculate_next_service_date(self):
        if not self.is_scheduled or not self.service_date:
            return None

        if self.cadence == 'once':
            return None
        elif self.cadence == 'daily':
            return self.service_date + timedelta(days=1)
        elif self.cadence == 'weekly':
            return self.service_date + timedelta(days=7)
        elif self.cadence == 'monthly':
            return self.service_date + timedelta(days=30)
        elif self.cadence == 'quarterly':
            return self.service_date + timedelta(days=90)
        elif self.cadence == 'biannually':
            return self.service_date + timedelta(days=180)
        elif self.cadence == 'annually':
            return self.service_date + timedelta(days=365)
        elif self.interval_days:
            return self.service_date + timedelta(days=self.interval_days)

        return None

    def save(self, *args, **kwargs):
        if self.is_scheduled and not self.next_service_date:
            self.next_service_date = self.calculate_next_service_date()
        super().save(*args, **kwargs)

        if self.pk:
            InventoryHistory.objects.create(
                item=self.item,
                action='MAINTENANCE',
                quantity_before=self.item.quantity,
                quantity_after=self.item.quantity,
                note=f"{self.get_maintenance_type_display()} performed: {self.description}",
                user=self.user,
                maintenance_record=self
            )


class InventoryItem(models.Model):
    """A model representing an inventory item with support for asset management, depreciation, tender processes, and reporting.

    This model tracks various attributes of inventory items, including basic details (name, SKU, quantity),
    organizational details (program, office), vehicle-specific fields, depreciation information,
    tender status, and disposal details. It includes methods for calculating costs, depreciation,
    managing tenders, scheduling maintenance, and generating reports.

    Attributes:
        sku (SlugField): Unique identifier for the item, auto-generated.
        barcode_image (ImageField): Barcode image for the item.
        asset_register_no (CharField): Asset register number from external records.
        name (CharField): Name of the item.
        description (TextField): Description of the item.
        quantity (IntegerField): Current quantity in stock.
        reorder_level (IntegerField): Minimum quantity before reorder is needed.
        unit (ForeignKey): Unit of measurement for the item.
        category (ForeignKey): Category of the item (e.g., vehicle, equipment).
        location (ForeignKey): Physical location of the item.
        supplier (ForeignKey): Supplier of the item.
        cost_price (DecimalField): Purchase cost of the item.
        selling_price (DecimalField): Current selling price, often based on depreciation.
        barcode (CharField): Barcode string for the item.
        expiry_date (DateField): Expiry date for perishable items.
        date_created (DateTimeField): When the item was created.
        last_updated (DateTimeField): When the item was last updated.
        is_deleted (BooleanField): Soft delete flag.
        user (ForeignKey): User who owns or manages the item.
        qr_code (ImageField): QR code image linking to the item's detail page.
        program (ForeignKey): Division or section the item belongs to.
        office (ForeignKey): Specific office or room location.
        picture (ImageField): Image of the item.
        receipt_file (FileField): Receipt or purchase document.
        officer (ForeignKey): Officer responsible for the item.
        vehicle_registration (CharField): Registration number for vehicles.
        registration_expiry_date (DateField): Vehicle registration expiry.
        engine_number (CharField): Engine number for vehicles.
        service_routing (CharField): Service routing details for vehicles.
        mechanical_identifiers (TextField): Additional vehicle identifiers.
        model_number (CharField): Model number of the item.
        serial_number (CharField): Serial number of the item.
        warranty_expiration (DateField): Warranty expiry date.
        purchased_via_procurement (BooleanField): Whether purchased via procurement.
        current_condition (CharField): Current condition of the item (e.g., NEW, GOOD).
        section (CharField): Property register section for buildings/land.
        allotment (CharField): Property register allotment for buildings/land.
        is_wip (BooleanField): Whether the asset is work in progress.
        white_goods (TextField): Details of associated white goods for housing assets.
        property_components (TextField): Property-related components for housing assets.
        purchase_date (DateField): Date of purchase for depreciation calculations.
        salvage_value (DecimalField): Residual value after depreciation.
        useful_life_years (PositiveIntegerField): Expected useful life in years.
        depreciation_rate (DecimalField): Annual depreciation rate for declining balance.
        depreciation_method (CharField): Depreciation method (STRAIGHT_LINE or DECLINING_BALANCE).
        inventory_valuation_method (CharField): Valuation method (FIFO, LIFO, WEIGHTED_AVERAGE).
        tender_eligibility (CharField): Whether the item is eligible for tender.
        tender_status (CharField): Current tender status of the item.
        tender (ForeignKey): Associated tender, if any.
        tender_proposal_date (DateField): Date when proposed for tender.
        tender_award_date (DateField): Date when tender was awarded.
        tender_sale_price (DecimalField): Sale price from tender.
        tender_buyer (CharField): Buyer information from tender.
        tender_notes (TextField): Notes about the tender process.
        tender_reserve_price (DecimalField): Minimum reserve price for tender.
        tender_conditions (TextField): Specific conditions for tender.
        pre_tender_quantity (IntegerField): Quantity before tender.
        pre_tender_location (ForeignKey): Location before tender.
        pre_tender_officer (CharField): Officer in charge before tender.
        asset_status (CharField): Current status of the asset (e.g., ACTIVE, DISPOSED).
        status_document (FileField): Documentation for status changes.
        disposal_date (DateField): Date when the asset was disposed.
        disposal_reason (CharField): Reason for disposal.
        disposal_notes (TextField): Additional notes about disposal.
    """

    TENDER_ELIGIBILITY_CHOICES = [
        ('NOT_ELIGIBLE', 'Not Tender Eligible'),
        ('ELIGIBLE', 'Tender Eligible'),
    ]
    
    TENDER_STATUS_CHOICES = [
        ('NOT_ON_TENDER', 'Not on Tender'),
        ('TENDER_PROPOSED', 'Proposed for Tender'),
        ('ON_TENDER', 'On Tender'),
        ('TENDER_SOLD', 'Sold via Tender'),
        ('TENDER_CANCELLED', 'Tender Cancelled'),
        ('TENDER_RETURNED', 'Returned from Tender'),
    ]
    
    DEPRECIATION_METHOD_CHOICES = [
        ('STRAIGHT_LINE', 'Straight Line'),
        ('DECLINING_BALANCE', 'Declining Balance'),
    ]
    
    VALUATION_METHOD_CHOICES = [
        ('FIFO', 'First-In, First-Out'),
        ('LIFO', 'Last-In, First-Out'),
        ('WEIGHTED_AVERAGE', 'Weighted Average'),
    ]
    
    CURRENT_CONDITION_CHOICES = [
        ('NEW', 'New'),
        ('GOOD', 'Good'),
        ('FAIR', 'Fair'),
        ('POOR', 'Poor'),
        ('DAMAGED', 'Damaged'),
        ('BROKEN', 'Broken'),
    ]
    
    ASSET_STATUS_CHOICES = [
        ('ACTIVE', 'Active'),
        ('FAULTY', 'Faulty'),
        ('DISPOSED', 'Disposed'),
        ('DESTROYED', 'Destroyed'),
        ('TENDERED', 'Tendered'),
        ('MARKED_FOR_DISPOSAL', 'Marked for Disposal'),
    ]
    
    DISPOSAL_REASON_CHOICES = [
        ('OBSOLETE', 'Obsolete'),
        ('DAMAGED', 'Damaged'),
        ('UNSERVICEABLE', 'Unserviceable'),
        ('END_OF_LIFE', 'End of Life'),
        ('LOST', 'Lost'),
        ('STOLEN', 'Stolen'),
        ('OTHER', 'Other'),
    ]

    # Basic Fields
    sku = models.SlugField(max_length=50, unique=True, editable=False)
    barcode_image = models.ImageField(upload_to='barcodes/', blank=True, null=True)
    asset_register_no = models.CharField(max_length=50, blank=True, null=True, help_text="Asset Register Number from Excel")
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    quantity = models.IntegerField(validators=[MinValueValidator(0)], default=1)
    reorder_level = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    unit = models.ForeignKey('Unit', on_delete=models.SET_NULL, null=True, blank=True)
    category = models.ForeignKey('Category', on_delete=models.SET_NULL, null=True, blank=True)
    location = models.ForeignKey('Location', on_delete=models.SET_NULL, null=True, blank=True)
    supplier = models.ForeignKey('Supplier', on_delete=models.SET_NULL, null=True, blank=True)
    cost_price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(1000)])
    selling_price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    barcode = models.CharField(max_length=100, blank=True, unique=True, null=True)
    expiry_date = models.DateField(null=True, blank=True)
    date_created = models.DateTimeField(auto_now_add=True)
    last_updated = models.DateTimeField(auto_now=True)
    is_deleted = models.BooleanField(default=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='inventory_items')
    qr_code = models.ImageField(upload_to='qr_codes/', blank=True, null=True)

    # Organizational Fields
    program = models.ForeignKey('Program', on_delete=models.SET_NULL, null=True, blank=True, related_name='inventory_programs', help_text="Division/Section")
    office = models.ForeignKey('Office', on_delete=models.SET_NULL, null=True, blank=True, related_name='inventory_office', help_text="Room or specific location")
    picture = models.ImageField(upload_to='item_pictures/', blank=True, null=True)
    receipt_file = models.FileField(upload_to='item_receipts/', blank=True, null=True)
    officer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_assets', help_text="Officer in charge or recipient of the item")
    
    # Vehicle Specific Fields
    vehicle_registration = models.CharField(max_length=20, blank=True, null=True, help_text="Registration for vehicles (if applicable)")
    registration_expiry_date = models.DateField(null=True, blank=True, help_text="Vehicle registration expiry date")
    engine_number = models.CharField(max_length=50, blank=True, null=True, help_text="Engine number for vehicles")
    service_routing = models.CharField(max_length=200, blank=True, null=True, help_text="Service routing for vehicles")
    mechanical_identifiers = models.TextField(blank=True, help_text="Other mechanical identifiers for vehicles")
    
    # Asset Identification
    model_number = models.CharField(max_length=100, blank=True, null=True)
    serial_number = models.CharField(max_length=100, blank=True, null=True)
    warranty_expiration = models.DateField(null=True, blank=True)
    purchased_via_procurement = models.BooleanField(default=False, help_text="Was Asset Purchased via Procurement?")
    current_condition = models.CharField(max_length=20, choices=CURRENT_CONDITION_CHOICES, blank=True, null=True)
    
    # Property Register Fields
    section = models.CharField(max_length=50, blank=True, null=True, help_text="Section from property register")
    allotment = models.CharField(max_length=50, blank=True, null=True, help_text="Allotment from property register")
    is_wip = models.BooleanField(default=False, help_text="Is this asset Work In Progress?")
    white_goods = models.TextField(blank=True, help_text="Details of associated white goods for housing assets")
    property_components = models.TextField(blank=True, help_text="Property-related components for housing assets")
    
    # Depreciation Fields
    purchase_date = models.DateField(null=True, blank=True)
    salvage_value = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    useful_life_years = models.PositiveIntegerField(null=True, blank=True)
    depreciation_rate = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, help_text="Annual depreciation rate in percent for declining balance")
    depreciation_method = models.CharField(max_length=20, choices=DEPRECIATION_METHOD_CHOICES, default='STRAIGHT_LINE')
    inventory_valuation_method = models.CharField(max_length=20, choices=VALUATION_METHOD_CHOICES, default='FIFO')
    
    # Tender Fields
    tender_eligibility = models.CharField(
        max_length=20, 
        choices=TENDER_ELIGIBILITY_CHOICES, 
        default='NOT_ELIGIBLE',
        help_text="Tender eligibility status of the asset"
    )
    
    tender_status = models.CharField(
        max_length=20, 
        choices=TENDER_STATUS_CHOICES, 
        blank=True,
        null=True,
        default='NOT_ON_TENDER',
        help_text="Tender status of the asset"
    )
    
    tender = models.ForeignKey(
        'Tender', 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True, 
        related_name='tender_items', 
        help_text="Associated tender"
    )
    
    tender_proposal_date = models.DateField(null=True, blank=True, help_text="Date when item was proposed for tender")
    tender_award_date = models.DateField(null=True, blank=True, help_text="Date when item was awarded/sold via tender")
    tender_sale_price = models.DecimalField(
        max_digits=15, 
        decimal_places=2, 
        null=True, 
        blank=True, 
        help_text="Final sale price through tender"
    )
    tender_buyer = models.CharField(max_length=300, blank=True, help_text="Buyer information if sold via tender")
    tender_notes = models.TextField(blank=True, help_text="Additional notes about tender process")
    tender_reserve_price = models.DecimalField(
        max_digits=15, 
        decimal_places=2, 
        null=True, 
        blank=True, 
        help_text="Minimum reserve price for tender"
    )
    tender_conditions = models.TextField(blank=True, help_text="Specific conditions for tender of this asset")
    
    # Pre-tender backup fields
    pre_tender_quantity = models.IntegerField(default=0, help_text="Quantity before being put on tender")
    pre_tender_location = models.ForeignKey(
        'Location', 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True, 
        related_name='pre_tender_items',
        help_text="Location before being put on tender"
    )
    pre_tender_officer = models.CharField(max_length=100, blank=True, help_text="Officer in charge before tender")

    # Asset Status Fields
    asset_status = models.CharField(
        max_length=20,
        choices=ASSET_STATUS_CHOICES,
        default='ACTIVE',
        help_text="Status of the asset"
    )
    status_document = models.FileField(upload_to='status_documents/', null=True, blank=True, help_text="Documentation for asset status changes")
    
    # Disposal Fields
    disposal_date = models.DateField(null=True, blank=True, help_text="Date when asset was disposed")
    disposal_reason = models.CharField(
        max_length=20,
        choices=DISPOSAL_REASON_CHOICES,
        null=True,
        blank=True,
        help_text="Reason for asset disposal"
    )
    disposal_notes = models.TextField(blank=True, help_text="Additional notes about disposal")

    def get_absolute_url(self):
        """Returns the URL to access the detail view of this inventory item.

        Returns:
            str: The absolute URL for the item's detail page.
        """
        return reverse('inventory:item_detail', kwargs={'sku': self.sku})

    def generate_qr_code(self):
        """Generates and saves a QR code image linking to the item's detail page.

        The QR code is generated using the `qrcode` library and saved to the `qr_code` field.
        Requires the `qrcode` and `Pillow` libraries to be installed.

        Raises:
            ImportError: If the `qrcode` or `Pillow` libraries are not installed.
            OSError: If there is an error saving the QR code image.
        """
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        
        base_url = os.getenv('BASE_URL', 'http://localhost:8000')
        full_url = f"{base_url.rstrip('/')}{self.get_absolute_url()}"
        
        qr.add_data(full_url)
        qr.make(fit=True)
        
        img = qr.make_image(fill_color="black", back_color="white")
        
        buffer = BytesIO()
        img.save(buffer, format='PNG')
        
        filename = f"qr_{self.sku}.png"
        self.qr_code.save(filename, File(buffer), save=False)
        buffer.close()

    def generate_barcode(self):
        """Generates and saves a barcode image for the item's SKU.

        The barcode is generated using the `python-barcode` library with Code128 format
        and saved to the `barcode_image` field. Requires the `python-barcode` and `Pillow`
        libraries to be installed.

        Raises:
            ImportError: If the `python-barcode` or `Pillow` libraries are not installed.
            OSError: If there is an error saving the barcode image.
        """
        from barcode.codex import Code128
        code = Code128(str(self.sku), writer=ImageWriter())
        buffer = BytesIO()
        code.write(buffer)
        filename = f"barcode_{self.sku}.png"
        self.barcode_image.save(filename, File(buffer), save=False)
        buffer.close()
    
    def clean_tender_fields(self):
        """Ensures tender-related fields are reset if the item is not eligible for tender.

        If `tender_eligibility` is 'NOT_ELIGIBLE', this method clears all tender-related
        fields to their default values to maintain data consistency.
        """
        if self.tender_eligibility == 'NOT_ELIGIBLE':
            self.tender_status = 'NOT_ON_TENDER'
            self.tender = None
            self.tender_proposal_date = None
            self.tender_award_date = None
            self.tender_sale_price = None
            self.tender_buyer = ''
            self.tender_reserve_price = None
    
    def clean(self):
        """Validates the item based on its category's asset type.

        Ensures that fields specific to certain asset types (e.g., vehicles, buildings)
        are correctly set or unset based on the category's `asset_type`. Raises validation
        errors if the fields do not comply with the expected configuration.

        Raises:
            ValidationError: If validation rules for the asset type are not met.
        """
        if self.category:
            asset_type = self.category.asset_type
            errors = {}

            if asset_type in ['VEHICLE', 'MOTOR_BIKE']:
                if not self.vehicle_registration:
                    errors['vehicle_registration'] = "Vehicle registration is required for vehicles or motorbikes."
                if not self.registration_expiry_date:
                    errors['registration_expiry_date'] = "Registration expiry date is required for vehicles or motorbikes."
                if self.section or self.allotment:
                    errors['section'] = "Section and allotment should not be set for vehicles or motorbikes."
                    errors['allotment'] = "Section and allotment should not be set for vehicles or motorbikes."
                if self.white_goods or self.property_components:
                    errors['white_goods'] = "White goods and property components should not be set for vehicles or motorbikes."
                    errors['property_components'] = "White goods and property components should not be set for vehicles or motorbikes."

            elif asset_type in ['BUILDING', 'LAND', 'LAND_LEASE', 'LAND_IMPROVEMENT']:
                if not self.section or not self.allotment:
                    errors['section'] = "Section and allotment are required for buildings, land, land leases, or land improvements."
                    errors['allotment'] = "Section and allotment are required for buildings, land, land leases, or land improvements."
                if self.vehicle_registration:
                    errors['vehicle_registration'] = "Vehicle registration should not be set for buildings, land, or related assets."
                if self.registration_expiry_date:
                    errors['registration_expiry_date'] = "Registration expiry date should not be set for buildings or land."
                if self.engine_number or self.service_routing or self.mechanical_identifiers:
                    errors['engine_number'] = "Vehicle-specific fields should not be set for buildings or land."
                    errors['service_routing'] = "Vehicle-specific fields should not be set for buildings or land."
                    errors['mechanical_identifiers'] = "Vehicle-specific fields should not be set for buildings or land."

            elif asset_type in ['PLANT_EQUIPMENT', 'OTHER']:
                if self.vehicle_registration:
                    errors['vehicle_registration'] = "Vehicle registration should not be set for plant/equipment or other assets."
                if self.registration_expiry_date:
                    errors['registration_expiry_date'] = "Registration expiry date should not be set for plant/equipment or other assets."
                if self.section or self.allotment:
                    errors['section'] = "Section and allotment should not be set for plant/equipment or other assets."
                    errors['allotment'] = "Section and allotment should not be set for plant/equipment or other assets."
                if self.white_goods or self.property_components:
                    errors['white_goods'] = "White goods and property components should not be set for plant/equipment or other assets."
                    errors['property_components'] = "White goods and property components should not be set for plant/equipment or other assets."
                if self.engine_number or self.service_routing or self.mechanical_identifiers:
                    errors['engine_number'] = "Vehicle-specific fields should not be set for plant/equipment or other assets."
                    errors['service_routing'] = "Vehicle-specific fields should not be set for plant/equipment or other assets."
                    errors['mechanical_identifiers'] = "Vehicle-specific fields should not be set for plant/equipment or other assets."

            if errors:
                raise ValidationError(errors)
        
        super().clean()

    def calculate_cost_price(self):
        """Calculates the cost price of the item based on its inventory valuation method.

        Uses purchase transactions to compute the cost price based on FIFO, LIFO, or
        WEIGHTED_AVERAGE valuation methods. If no transactions exist, returns the stored
        cost price or a default of 1000.

        Returns:
            Decimal: The calculated cost price per unit.
        """
        transactions = self.transactions.filter(transaction_type='PURCHASE').order_by('transaction_date')
        
        if not transactions.exists():
            return self.cost_price or Decimal('1000')
        
        if self.inventory_valuation_method == 'FIFO':
            remaining_quantity = self.quantity
            total_cost = Decimal('0')
            for transaction in transactions:
                if remaining_quantity <= 0:
                    break
                qty_to_use = min(remaining_quantity, transaction.quantity)
                total_cost += qty_to_use * transaction.unit_cost
                remaining_quantity -= qty_to_use
            return total_cost / self.quantity if self.quantity > 0 else Decimal('1000')
        
        elif self.inventory_valuation_method == 'LIFO':
            remaining_quantity = self.quantity
            total_cost = Decimal('0')
            for transaction in transactions.order_by('-transaction_date'):
                if remaining_quantity <= 0:
                    break
                qty_to_use = min(remaining_quantity, transaction.quantity)
                total_cost += qty_to_use * transaction.unit_cost
                remaining_quantity -= qty_to_use
            return total_cost / self.quantity if self.quantity > 0 else Decimal('1000')
        
        elif self.inventory_valuation_method == 'WEIGHTED_AVERAGE':
            total_quantity = transactions.aggregate(total_qty=Sum('quantity'))['total_qty'] or 0
            if total_quantity == 0:
                return Decimal('1000')
            total_cost = sum(t.quantity * t.unit_cost for t in transactions)
            return total_cost / total_quantity if total_quantity > 0 else Decimal('1000')
        
        return Decimal('1000')

    def calculate_depreciated_value(self, as_of_date=None):
        """Calculates the depreciated value of the asset as of a given date.

        Supports STRAIGHT_LINE and DECLINING_BALANCE depreciation methods. Returns a
        dictionary with the depreciated value, accumulated depreciation, remaining life,
        and any errors.

        Args:
            as_of_date (date, optional): The date for which to calculate depreciation.
                Defaults to today's date.

        Returns:
            dict: A dictionary containing:
                - depreciated_value (Decimal): Current value after depreciation.
                - accumulated_depreciation (Decimal): Total depreciation applied.
                - remaining_life_years (Decimal): Years remaining in useful life.
                - is_fully_depreciated (bool): Whether the asset is fully depreciated.
                - error (str or None): Error message, if any.
                - annual_depreciation (Decimal or None): Annual depreciation amount (if applicable).
        """
        if not self.purchase_date or not self.useful_life_years or self.asset_status in ['DISPOSED', 'DESTROYED']:
            return {
                'depreciated_value': self.cost_price or Decimal('0'),
                'accumulated_depreciation': Decimal('0'),
                'remaining_life_years': self.useful_life_years or 0,
                'is_fully_depreciated': True,
                'error': 'Missing purchase date, useful life, or asset is disposed/destroyed'
            }

        as_of_date = as_of_date or date.today()
        age_days = (as_of_date - self.purchase_date).days
        age_years = Decimal(str(age_days / 365.25))

        cost_price = self.cost_price or Decimal('1000')
        salvage = self.salvage_value or Decimal('0')
        useful_life = Decimal(str(self.useful_life_years))

        result = {
            'depreciated_value': cost_price,
            'accumulated_depreciation': Decimal('0'),
            'remaining_life_years': max(0, Decimal(str(self.useful_life_years)) - age_years),
            'is_fully_depreciated': False,
            'error': None
        }

        if age_years >= useful_life:
            result.update({
                'depreciated_value': salvage,
                'accumulated_depreciation': cost_price - salvage,
                'is_fully_depreciated': True
            })
            return result

        if self.depreciation_method == 'STRAIGHT_LINE':
            annual_depreciation = (cost_price - salvage) / useful_life
            accumulated_depreciation = annual_depreciation * age_years
            depreciated_value = cost_price - accumulated_depreciation
            result.update({
                'depreciated_value': max(depreciated_value, salvage),
                'accumulated_depreciation': accumulated_depreciation,
                'annual_depreciation': annual_depreciation
            })

        elif self.depreciation_method == 'DECLINING_BALANCE':
            if not self.depreciation_rate:
                result.update({'error': 'Depreciation rate is required for declining balance method'})
                return result
            rate = Decimal(str(self.depreciation_rate / 100))
            depreciated_value = cost_price * (Decimal('1') - rate) ** age_years
            accumulated_depreciation = cost_price - depreciated_value
            result.update({
                'depreciated_value': max(depreciated_value, salvage),
                'accumulated_depreciation': accumulated_depreciation,
                'annual_depreciation': cost_price * rate if age_years <= 1 else None
            })

        return result

    def calculate_annual_depreciation(self, year=None):
        """Calculates the depreciation expense for a specific year.

        Supports STRAIGHT_LINE and DECLINING_BALANCE methods. If the year is outside
        the asset's useful life or data is missing, returns zero depreciation with an error.

        Args:
            year (int, optional): The year for which to calculate depreciation. Defaults to current year.

        Returns:
            dict: A dictionary containing:
                - annual_depreciation (Decimal): Depreciation expense for the year.
                - year (int): The year for which depreciation was calculated.
                - error (str or None): Error message, if any.
        """
        if not self.purchase_date or not self.useful_life_years or self.asset_status in ['DISPOSED', 'DESTROYED']:
            return {
                'annual_depreciation': Decimal('0'),
                'year': year or date.today().year,
                'error': 'Missing purchase date, useful life, or asset is disposed/destroyed'
            }

        year = year or date.today().year
        purchase_year = self.purchase_date.year
        if year < purchase_year or year > (purchase_year + self.useful_life_years):
            return {
                'annual_depreciation': Decimal('0'),
                'year': year,
                'error': 'Year is outside the asset\'s useful life'
            }

        cost_price = self.cost_price or Decimal('1000')
        salvage = self.salvage_value or Decimal('0')
        useful_life = Decimal(str(self.useful_life_years))

        result = {
            'annual_depreciation': Decimal('0'),
            'year': year,
            'error': None
        }

        if self.depreciation_method == 'STRAIGHT_LINE':
            annual_depreciation = (cost_price - salvage) / useful_life
            result['annual_depreciation'] = annual_depreciation

        elif self.depreciation_method == 'DECLINING_BALANCE':
            if not self.depreciation_rate:
                result['error'] = 'Depreciation rate is required for declining balance method'
                return result
            rate = Decimal(str(self.depreciation_rate / 100))
            years_elapsed = year - purchase_year
            book_value_start = cost_price * (Decimal('1') - rate) ** years_elapsed
            book_value_end = cost_price * (Decimal('1') - rate) ** (years_elapsed + 1)
            result['annual_depreciation'] = book_value_start - max(book_value_end, salvage)

        return result
    
    def mark_for_disposal(self, reason, notes="", user=None):
        """Marks the asset for disposal and logs the action.

        Updates the asset status to 'MARKED_FOR_DISPOSAL', sets the disposal reason,
        and logs the action in `InventoryHistory`. If a user is provided, creates a
        notification and sends an email to the assigned officer.

        Args:
            reason (str): The reason for disposal (from DISPOSAL_REASON_CHOICES).
            notes (str, optional): Additional notes about the disposal. Defaults to empty string.
            user (User, optional): The user performing the action. Defaults to None.

        Raises:
            ValueError: If the asset is already disposed/destroyed or has zero quantity.
        """
        if self.asset_status in ['DISPOSED', 'DESTROYED']:
            raise ValueError("Asset is already disposed or destroyed")
        if self.quantity <= 0:
            raise ValueError("Cannot mark asset with zero quantity for disposal")
        
        self.asset_status = 'MARKED_FOR_DISPOSAL'
        self.disposal_reason = reason
        self.disposal_notes = notes
        self.save()
        
        if user:
            from .models import InventoryHistory, Notification
            
            InventoryHistory.objects.create(
                item=self,
                action='MARKED_FOR_DISPOSAL',
                quantity_before=self.quantity,
                quantity_after=self.quantity,
                note=f"Asset marked for disposal: {reason}. Notes: {notes}",
                user=user
            )
            
            Notification.objects.create(
                user=user,
                notification_type='ASSET_MARKED_FOR_DISPOSAL',
                message=f"Asset {self.name} (SKU: {self.sku}) marked for disposal: {reason}",
                item=self
            )
            if self.officer and self.officer.email:
                from django.core.mail import send_mail
                send_mail(
                    subject='Asset Marked for Disposal',
                    message=f"Asset {self.name} (SKU: {self.sku}) has been marked for disposal: {reason}. Notes: {notes}",
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[self.officer.email],
                    fail_silently=True
                )
    
    def dispose_asset(self, disposal_date=None, notes="", user=None):
        """Disposes the asset and logs the action.

        Updates the asset status to 'DISPOSED', sets the disposal date, clears the officer,
        and sets quantity to zero. Logs the action in `InventoryHistory` and `InventoryTransaction`.
        If a user is provided, creates a notification and sends an email.

        Args:
            disposal_date (date, optional): The date of disposal. Defaults to today.
            notes (str, optional): Additional notes about the disposal. Defaults to empty string.
            user (User, optional): The user performing the action. Defaults to None.

        Raises:
            ValueError: If the asset is not marked for disposal.
        """
        if self.asset_status != 'MARKED_FOR_DISPOSAL':
            raise ValueError("Asset must be marked for disposal before it can be disposed")
        
        self.asset_status = 'DISPOSED'
        self.disposal_date = disposal_date or date.today()
        self.quantity = 0
        self.officer = None
        self.save()
        
        if user:
            from .models import InventoryHistory, InventoryTransaction, Notification
            
            InventoryHistory.objects.create(
                item=self,
                action='DISPOSAL',
                quantity_before=self.quantity,
                quantity_after=0,
                note=f"Asset disposed: {self.disposal_reason}. Notes: {notes}",
                user=user
            )
            
            InventoryTransaction.objects.create(
                item=self,
                transaction_type='DISPOSAL',
                quantity=1,
                unit_cost=0,
                user=user,
                note=f"Asset disposal: {self.disposal_reason}. Notes: {notes}"
            )
            
            Notification.objects.create(
                user=user,
                notification_type='ASSET_DISPOSED',
                message=f"Asset {self.name} (SKU: {self.sku}) has been disposed: {self.disposal_reason}",
                item=self
            )
            if user.email:
                from django.core.mail import send_mail
                send_mail(
                    subject='Asset Disposed',
                    message=f"Asset {self.name} (SKU: {self.sku}) has been disposed: {self.disposal_reason}. Notes: {notes}",
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[user.email],
                    fail_silently=True
                )
    
    def save(self, *args, **kwargs):
        """Saves the inventory item with automatic SKU generation, cost calculation, and tender handling.

        Generates a unique SKU if not set, calculates cost price, updates selling price based
        on depreciation, handles tender status changes, and generates QR/barcode images.

        Args:
            *args: Positional arguments passed to the parent save method.
            **kwargs: Keyword arguments passed to the parent save method.

        Raises:
            ValidationError: If the clean method fails due to invalid field configurations.
        """
        if not self.sku:
            if not self.pk:
                super().save(*args, **kwargs)
            
            category_code = self.category.code if self.category and self.category.code else 'UNK'
            office_acronym = self.office.acronym if self.office and self.office.acronym else 'UNK'
            year = self.purchase_date.year if self.purchase_date else date.today().year
            auto_increment = self.pk
            
            self.sku = f"{category_code}-{office_acronym}-{year}-{auto_increment:03d}"
            self.barcode = self.sku
            
            generate_codes = True
        else:
            generate_codes = False
        
        if self.category and self.category.is_vehicle_related and not self.useful_life_years:
            self.useful_life_years = 15
        
        self.clean_tender_fields()
        
        self.cost_price = self.calculate_cost_price()
        
        dep_info = self.calculate_depreciated_value()
        self.selling_price = dep_info['depreciated_value']
        
        if self.tender_status in ['TENDER_PROPOSED', 'ON_TENDER'] and not self.tender_reserve_price:
            self.tender_reserve_price = self.selling_price
        
        self._handle_tender_status_change()
        
        super().save(*args, **kwargs)
        
        if generate_codes:
            self.generate_qr_code()
            self.generate_barcode()
            super().save(update_fields=['qr_code', 'barcode_image'])
    
    def _handle_tender_status_change(self):
        """Handles changes in tender status, updating related fields and backups.

        Detects changes in `tender_status` and performs actions like backing up pre-tender
        data, disposing the asset on tender sale, or restoring data on tender return.

        Raises:
            InventoryItem.DoesNotExist: If the previous instance cannot be retrieved.
        """
        if self.pk:
            try:
                old_item = InventoryItem.objects.get(pk=self.pk)
                old_status = old_item.tender_status
                new_status = self.tender_status
                
                if old_status != new_status:
                    if new_status == 'ON_TENDER' and old_status != 'ON_TENDER':
                        self._backup_pre_tender_data()
                    
                    elif new_status == 'TENDER_SOLD' and old_status != 'TENDER_SOLD':
                        self.quantity = 0
                        self.asset_status = 'DISPOSED'
                    
                    elif new_status == 'TENDER_RETURNED' and old_status != 'TENDER_RETURNED':
                        self._restore_pre_tender_data()
                        
            except InventoryItem.DoesNotExist:
                pass
    
    def _backup_pre_tender_data(self):
        """Backs up quantity, location, and officer before putting the item on tender.

        Stores pre-tender data in `pre_tender_quantity`, `pre_tender_location`, and
        `pre_tender_officer` fields and sets the asset status to 'TENDERED'.
        """
        if not self.pre_tender_quantity and self.quantity > 0:
            self.pre_tender_quantity = self.quantity
        if not self.pre_tender_location and self.location:
            self.pre_tender_location = self.location
        if not self.pre_tender_officer and self.officer:
            self.pre_tender_officer = self.officer.get_full_name() if self.officer else ''
        
        self.quantity = 0
        self.asset_status = 'TENDERED'
    
    def _restore_pre_tender_data(self):
        """Restores pre-tender data when the item is returned or cancelled from tender.

        Restores quantity, location, and clears tender-related fields, setting the
        asset status back to 'ACTIVE'.
        """
        if self.pre_tender_quantity > 0:
            self.quantity = self.pre_tender_quantity
        if self.pre_tender_location:
            self.location = self.pre_tender_location
        if self.pre_tender_officer:
            self.officer = None
        
        self.tender = None
        self.tender_proposal_date = None
        self.tender_reserve_price = None
        self.tender_conditions = ""
        self.tender_notes = ""
        self.asset_status = 'ACTIVE'
    
    def propose_for_tender(self, reserve_price=None, conditions="", notes=""):
        """Proposes the item for tender, updating relevant fields.

        Sets the tender status to 'TENDER_PROPOSED', updates eligibility and reserve price,
        and sets the asset status to 'TENDERED'.

        Args:
            reserve_price (Decimal, optional): The minimum reserve price. Defaults to selling price.
            conditions (str, optional): Specific conditions for the tender. Defaults to empty string.
            notes (str, optional): Additional notes about the tender process. Defaults to empty string.
        """
        if reserve_price is None:
            reserve_price = self.selling_price
        self.tender_status = 'TENDER_PROPOSED'
        self.tender_proposal_date = date.today()
        self.tender_reserve_price = reserve_price
        if conditions:
            self.tender_conditions = conditions
        if notes:
            self.tender_notes = notes
        self.tender_eligibility = 'ELIGIBLE'
        self.asset_status = 'TENDERED'
        self.save()
    
    def put_on_tender(self, tender, reserve_price=None, conditions="", notes=""):
        """Places the item on an active tender.

        Updates tender status to 'ON_TENDER', associates the item with a tender,
        backs up pre-tender data, and sets the asset status to 'TENDERED'.

        Args:
            tender (Tender): The tender to associate with the item.
            reserve_price (Decimal, optional): The minimum reserve price. Defaults to selling price.
            conditions (str, optional): Specific conditions for the tender. Defaults to empty string.
            notes (str, optional): Additional notes about the tender process. Defaults to empty string.

        Raises:
            ValueError: If the item has zero quantity.
        """
        if self.quantity <= 0:
            raise ValueError("Cannot put item with zero quantity on tender")
        
        if reserve_price is None:
            reserve_price = self.selling_price
        
        self.tender_status = 'ON_TENDER'
        self.tender = tender
        self.tender_proposal_date = date.today()
        self.tender_reserve_price = reserve_price
        if conditions:
            self.tender_conditions = conditions
        if notes:
            self.tender_notes = notes
        self.tender_eligibility = 'ELIGIBLE'
        self.asset_status = 'TENDERED'
        
        self._backup_pre_tender_data()
        self.save()
    
    def award_tender(self, sale_price, buyer_info, award_date=None, notes=""):
        """Awards the tender, marking the item as sold.

        Updates tender status to 'TENDER_SOLD', records sale price and buyer,
        logs the action, and sets the asset status to 'DISPOSED'.

        Args:
            sale_price (Decimal): The final sale price of the item.
            buyer_info (str): Information about the buyer.
            award_date (date, optional): The date the tender was awarded. Defaults to today.
            notes (str, optional): Additional notes about the tender process. Defaults to empty string.

        Raises:
            ValueError: If the item is not in 'ON_TENDER' status.
        """
        if self.tender_status != 'ON_TENDER':
            raise ValueError("Item must be on tender before it can be awarded")
        
        self.tender_status = 'TENDER_SOLD'
        self.tender_sale_price = sale_price
        self.tender_buyer = buyer_info
        self.tender_award_date = award_date or date.today()
        if notes:
            self.tender_notes = notes
        self.quantity = 0
        self.asset_status = 'DISPOSED'
        self.save()
        
        from .models import InventoryHistory, InventoryTransaction, Notification
        
        InventoryHistory.objects.create(
            item=self,
            action='TENDER_SOLD',
            quantity_before=self.pre_tender_quantity,
            quantity_after=0,
            note=f"Item sold via tender {self.tender.tender_number} to {buyer_info} for {sale_price}. Notes: {notes}",
            user=self.user
        )
        
        InventoryTransaction.objects.create(
            item=self,
            transaction_type='TENDER_SALE',
            quantity=self.pre_tender_quantity,
            unit_cost=sale_price,
            user=self.user,
            note=f"Tender sale for {self.tender.tender_number}. Notes: {notes}"
        )
        
        Notification.objects.create(
            user=self.user,
            notification_type='TENDER_SOLD',
            message=f"Asset {self.name} (SKU: {self.sku}) sold via tender to {buyer_info} for {sale_price}",
            item=self
        )
        if self.user.email:
            from django.core.mail import send_mail
            send_mail(
                subject='Asset Sold via Tender',
                message=f"Asset {self.name} (SKU: {self.sku}) sold via tender to {buyer_info} for {sale_price}. Notes: {notes}",
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[self.user.email],
                fail_silently=True
            )
    
    def cancel_tender(self, notes=""):
        """Cancels the tender process for the item.

        If the item is 'ON_TENDER', sets status to 'TENDER_RETURNED' and restores
        pre-tender data. Otherwise, sets status to 'TENDER_CANCELLED' and clears tender fields.

        Args:
            notes (str, optional): Additional notes about the tender cancellation. Defaults to empty string.
        """
        if self.tender_status == 'ON_TENDER':
            self.tender_status = 'TENDER_RETURNED'
            self._restore_pre_tender_data()
        else:
            self.tender_status = 'TENDER_CANCELLED'
            self.tender = None
            self.asset_status = 'ACTIVE'
        
        if notes:
            self.tender_notes = notes
        self.save()
    
    def return_from_tender(self, notes=""):
        """Returns the item from tender, restoring pre-tender data.

        Sets tender status to 'TENDER_RETURNED', restores pre-tender quantity and location,
        and clears tender-related fields.

        Args:
            notes (str, optional): Additional notes about the tender return. Defaults to empty string.
        """
        self.tender_status = 'TENDER_RETURNED'
        self._restore_pre_tender_data()
        if notes:
            self.tender_notes = notes
        self.save()
    
    def schedule_maintenance(self, maintenance_type, cadence, start_date=None, interval_days=None, service_provider="", description="", cost=None):
        """Schedules maintenance for vehicle-related assets.

        Creates a `VehicleMaintenance` record for the item. Only applicable to
        items with a category where `is_vehicle_related` is True.

        Args:
            maintenance_type (str): The type of maintenance (from VehicleMaintenance choices).
            cadence (str): The maintenance schedule cadence (e.g., MONTHLY, ANNUAL).
            start_date (date, optional): The start date for maintenance. Defaults to today.
            interval_days (int, optional): Interval between maintenance in days. Defaults to None.
            service_provider (str, optional): The service provider name. Defaults to empty string.
            description (str, optional): Description of the maintenance. Defaults to empty string.
            cost (Decimal, optional): Cost of the maintenance. Defaults to None.

        Returns:
            VehicleMaintenance: The created maintenance record.

        Raises:
            ValueError: If the item is not a vehicle or motorbike.
        """
        if not self.category or not self.category.is_vehicle_related:
            raise ValueError("Maintenance scheduling is only available for vehicles or motorbikes")
        
        start_date = start_date or date.today()
        from .models import VehicleMaintenance
        maintenance = VehicleMaintenance.objects.create(
            item=self,
            maintenance_type=maintenance_type,
            service_date=start_date,
            cost=cost,
            service_provider=service_provider,
            description=description,
            is_scheduled=True,
            cadence=cadence,
            interval_days=interval_days,
            user=self.user
        )
        return maintenance

    def get_upcoming_maintenance(self):
        """Retrieves upcoming maintenance records for the item.

        Returns maintenance records with a `next_service_date` on or after today,
        ordered by the next service date.

        Returns:
            QuerySet: A QuerySet of `VehicleMaintenance` records.
        """
        today = date.today()
        return self.maintenance_records.filter(
            is_scheduled=True,
            next_service_date__gte=today
        ).order_by('next_service_date')

    @classmethod
    def generate_depreciation_report(cls, user, start_date=None, end_date=None):
        """Generates a detailed depreciation report for active assets.

        Filters assets by user, excluding deleted items and those with missing
        purchase date or useful life. Calculates depreciation details for each item
        as of the specified end date.

        Args:
            user (User): The user whose assets to include in the report.
            start_date (date, optional): The start date for the report. Defaults to today.
            end_date (date, optional): The end date for depreciation calculations. Defaults to start_date.

        Returns:
            dict: A dictionary containing:
                - report (list): List of dictionaries with item depreciation details.
                - total_cost_price (Decimal): Total cost price of all items.
                - total_depreciated_value (Decimal): Total depreciated value of all items.
                - total_accumulated_depreciation (Decimal): Total accumulated depreciation.
                - report_date (date): The date of the report (end_date).
        """
        items = cls.objects.filter(
            user=user,
            is_deleted=False,
            purchase_date__isnull=False,
            useful_life_years__isnull=False,
            asset_status__in=['ACTIVE', 'FAULTY', 'TENDERED', 'MARKED_FOR_DISPOSAL']
        ).select_related('category')

        start_date = start_date or date.today()
        end_date = end_date or start_date

        report = []
        total_cost_price = Decimal('0')
        total_depreciated_value = Decimal('0')
        
        for item in items:
            dep_info = item.calculate_depreciated_value(as_of_date=end_date)
            annual_dep = item.calculate_annual_depreciation(year=end_date.year)
            
            total_cost_price += item.cost_price or Decimal('0')
            total_depreciated_value += dep_info['depreciated_value']
            
            report.append({
                'sku': item.sku,
                'name': item.name,
                'category': item.category.name if item.category else 'Uncategorized',
                'purchase_date': item.purchase_date,
                'cost_price': item.cost_price,
                'salvage_value': item.salvage_value,
                'useful_life_years': item.useful_life_years,
                'depreciation_method': item.get_depreciation_method_display(),
                'depreciated_value': dep_info['depreciated_value'],
                'accumulated_depreciation': dep_info['accumulated_depreciation'],
                'remaining_life_years': dep_info['remaining_life_years'],
                'is_fully_depreciated': dep_info['is_fully_depreciated'],
                'annual_depreciation': annual_dep['annual_depreciation'],
                'asset_status': item.get_asset_status_display(),
                'error': dep_info.get('error') or annual_dep.get('error')
            })

        return {
            'report': report,
            'total_cost_price': total_cost_price,
            'total_depreciated_value': total_depreciated_value,
            'total_accumulated_depreciation': total_cost_price - total_depreciated_value,
            'report_date': end_date
        }

    @property
    def is_on_tender(self):
        """Checks if the item is currently on tender.

        Returns:
            bool: True if the tender status is 'ON_TENDER', False otherwise.
        """
        return self.tender_status == 'ON_TENDER'
    
    @property
    def was_sold_via_tender(self):
        """Checks if the item was sold via tender.

        Returns:
            bool: True if the tender status is 'TENDER_SOLD', False otherwise.
        """
        return self.tender_status == 'TENDER_SOLD'
    
    @property
    def is_tender_eligible_status(self):
        """Checks if the item is eligible for tender based on its status.

        Returns:
            bool: True if the item has quantity > 0, is not deleted, is tender-eligible,
                and has a tender status of 'NOT_ON_TENDER' or 'TENDER_RETURNED'.
        """
        return (self.quantity > 0 and 
                not self.is_deleted and 
                self.tender_eligibility == 'ELIGIBLE' and 
                self.tender_status in ['NOT_ON_TENDER', 'TENDER_RETURNED'])
        
    @property
    def is_tender_eligible(self):
        """Checks if the item is marked as tender-eligible.

        Returns:
            bool: True if `tender_eligibility` is 'ELIGIBLE', False otherwise.
        """
        return self.tender_eligibility == 'ELIGIBLE'
    
    @is_tender_eligible.setter
    def is_tender_eligible(self, value):
        """Sets the tender eligibility status of the item.

        Args:
            value (bool): True to set as 'ELIGIBLE', False for 'NOT_ELIGIBLE'.
        """
        self.tender_eligibility = 'ELIGIBLE' if value else 'NOT_ELIGIBLE'
    
    @property
    def tender_profit_loss(self):
        """Calculates the profit or loss from a tender sale.

        Returns:
            Decimal or None: The difference between tender sale price and cost price,
                            or None if not sold via tender.
        """
        if self.tender_sale_price and self.cost_price:
            return self.tender_sale_price - self.cost_price
        return None
    
    @property
    def tender_profit_loss_percentage(self):
        """Calculates the profit or loss percentage from a tender sale.

        Returns:
            Decimal or None: The profit/loss as a percentage of cost price,
                            or None if not sold via tender or cost price is zero.
        """
        if self.tender_profit_loss is not None and self.cost_price > 0:
            return (self.tender_profit_loss / self.cost_price) * 100
        return None

    @property
    def needs_reorder(self):
        """Checks if the item needs reordering based on quantity and reorder level.

        Returns:
            bool: True if quantity is at or below reorder level, False otherwise.
        """
        return self.quantity <= self.reorder_level

    @property
    def needs_maintenance(self):
        """Checks if the item has overdue or upcoming maintenance.

        Returns:
            bool: True if any maintenance record has a next service date on or before today,
                False otherwise.
        """
        maintenance_records = self.maintenance_records.filter(next_service_date__isnull=False)
        if maintenance_records.exists():
            today = date.today()
            return any(record.next_service_date <= today for record in maintenance_records)
        return False

    @property
    def registration_due_soon(self):
        """Checks if vehicle registration is due within 30 days.

        Returns:
            bool: True if the item is a vehicle and registration expires within 30 days,
                False otherwise.
        """
        if self.category and self.category.is_vehicle_related and self.registration_expiry_date:
            today = date.today()
            delta = self.registration_expiry_date - today
            return 0 <= delta.days <= 30
        return False

    def _has_changed(self, field):
        """Checks if a field has changed compared to the saved instance.

        Args:
            field (str): The name of the field to check.

        Returns:
            bool: True if the field has changed or the item is new, False otherwise.

        Raises:
            InventoryItem.DoesNotExist: If the instance cannot be retrieved from the database.
        """
        if not self.pk:
            return True
        old_value = getattr(InventoryItem.objects.get(pk=self.pk), field)
        return getattr(self, field) != old_value

    def delete(self, *args, **kwargs):
        """Deletes the item and removes associated QR code file.

        Args:
            *args: Positional arguments passed to the parent delete method.
            **kwargs: Keyword arguments passed to the parent delete method.
        """
        if self.qr_code:
            self.qr_code.delete()
        super().delete(*args, **kwargs)

    @classmethod
    def generate_inventory_summary_report(cls, user):
        """Generates a summary report of inventory items for a user.

        Includes total items, quantity, cost value, selling value, and a breakdown by category.

        Args:
            user (User): The user whose inventory items to include.

        Returns:
            dict: A dictionary containing:
                - total_items (int): Total number of items.
                - total_quantity (int): Total quantity across all items.
                - total_cost_value (Decimal): Total cost price of all items.
                - total_selling_value (Decimal): Total selling price of all items.
                - by_category (QuerySet): Aggregated data by category (item count, quantity, cost, selling price).
        """
        items = cls.objects.filter(user=user, is_deleted=False)
        report = {
            'total_items': items.count(),
            'total_quantity': items.aggregate(total_qty=Sum('quantity'))['total_qty'] or 0,
            'total_cost_value': items.aggregate(total_cost=Sum('cost_price'))['total_cost'] or Decimal('0'),
            'total_selling_value': items.aggregate(total_selling=Sum('selling_price'))['total_selling'] or Decimal('0'),
            'by_category': items.values('category__name').annotate(
                item_count=Count('id'),
                total_quantity=Sum('quantity'),
                total_cost=Sum('cost_price'),
                total_selling=Sum('selling_price')
            ).order_by('category__name')
        }
        return report

    @classmethod
    def generate_low_stock_report(cls, user):
        """Generates a report of items with low stock levels.

        Includes items where quantity is at or below the reorder level but greater than zero.

        Args:
            user (User): The user whose inventory items to include.

        Returns:
            list: A list of dictionaries containing:
                - sku (str): Item SKU.
                - name (str): Item name.
                - category (str): Category name or 'Uncategorized'.
                - quantity (int): Current quantity.
                - reorder_level (int): Reorder level.
                - location (str): Location name or 'No Location'.
                - unit (str): Unit abbreviation or 'N/A'.
        """
        items = cls.objects.filter(
            user=user, 
            is_deleted=False, 
            quantity__lte=models.F('reorder_level'),
            quantity__gt=0
        ).select_related('category', 'location', 'unit')
        return [{
            'sku': item.sku,
            'name': item.name,
            'category': item.category.name if item.category else 'Uncategorized',
            'quantity': item.quantity,
            'reorder_level': item.reorder_level,
            'location': item.location.name if item.location else 'No Location',
            'unit': item.unit.abbreviation if item.unit else 'N/A'
        } for item in items]

    @classmethod
    def generate_tender_status_report(cls, user):
        """Generates a report of items involved in tender processes.

        Includes items with tender status 'TENDER_PROPOSED', 'ON_TENDER', or 'TENDER_SOLD'.

        Args:
            user (User): The user whose inventory items to include.

        Returns:
            list: A list of dictionaries containing:
                - sku (str): Item SKU.
                - name (str): Item name.
                - category (str): Category name or 'Uncategorized'.
                - tender_status (str): Display name of the tender status.
                - tender_number (str): Tender number or 'N/A'.
                - tender_reserve_price (Decimal): Reserve price for the tender.
                - tender_sale_price (Decimal): Sale price if sold.
                - tender_buyer (str): Buyer information or 'N/A'.
        """
        items = cls.objects.filter(
            user=user,
            is_deleted=False,
            tender_status__in=['TENDER_PROPOSED', 'ON_TENDER', 'TENDER_SOLD']
        ).select_related('tender', 'category')
        return [{
            'sku': item.sku,
            'name': item.name,
            'category': item.category.name if item.category else 'Uncategorized',
            'tender_status': item.get_tender_status_display(),
            'tender_number': item.tender.tender_number if item.tender else 'N/A',
            'tender_reserve_price': item.tender_reserve_price,
            'tender_sale_price': item.tender_sale_price,
            'tender_buyer': item.tender_buyer or 'N/A'
        } for item in items]

    @classmethod
    def generate_valuation_report(cls, user):
        """Generates a report of inventory items grouped by valuation method.

        Includes item count, total quantity, cost, and selling price for each valuation method.

        Args:
            user (User): The user whose inventory items to include.

        Returns:
            dict: A dictionary containing:
                - by_valuation_method (QuerySet): Aggregated data by valuation method
                (item count, quantity, cost, selling price).
        """
        items = cls.objects.filter(user=user, is_deleted=False)
        report = {
            'by_valuation_method': items.values('inventory_valuation_method').annotate(
                item_count=Count('id'),
                total_quantity=Sum('quantity'),
                total_cost=Sum('cost_price'),
                total_selling=Sum('selling_price')
            ).order_by('inventory_valuation_method')
        }
        return report

    @classmethod
    def generate_maintenance_report(cls, user):
        """Generates a maintenance report for vehicle-related assets.

        Includes maintenance history for items with `is_vehicle_related` category.

        Args:
            user (User): The user whose inventory items to include.

        Returns:
            list: A list of dictionaries containing:
                - sku (str): Item SKU.
                - name (str): Item name.
                - vehicle_registration (str): Vehicle registration number.
                - category (str): Category name or 'Uncategorized'.
                - maintenance_history (list): List of maintenance record details.
        """
        items = cls.objects.filter(
            user=user,
            is_deleted=False,
            category__is_vehicle_related=True
        ).select_related('category').prefetch_related('maintenance_records')
        return [{
            'sku': item.sku,
            'name': item.name,
            'vehicle_registration': item.vehicle_registration,
            'category': item.category.name if item.category else 'Uncategorized',
            'maintenance_history': [{
                'maintenance_type': record.get_maintenance_type_display(),
                'service_date': record.service_date,
                'cost': record.cost,
                'service_provider': record.service_provider,
                'description': record.description,
                'odometer_reading': record.odometer_reading,
                'next_service_date': record.next_service_date,
                'is_scheduled': record.is_scheduled,
                'cadence': record.get_cadence_display(),
                'interval_days': record.interval_days
            } for record in item.maintenance_records.all()]
        } for item in items]

    @classmethod
    def generate_officer_asset_checklist(cls, officer):
        """Generates a checklist of assets assigned to a specific officer.

        Includes details like SKU, name, category, location, and status for each asset.

        Args:
            officer (User): The officer whose assigned assets to include.

        Returns:
            list: A list of dictionaries containing:
                - sku (str): Item SKU.
                - name (str): Item name.
                - category (str): Category name or 'Uncategorized'.
                - location (str): Location name or 'No Location'.
                - asset_status (str): Display name of the asset status.
                - current_condition (str): Display name of the condition or 'N/A'.
                - vehicle_registration (str): Vehicle registration or 'N/A'.
                - section (str): Property section or 'N/A'.
                - allotment (str): Property allotment or 'N/A'.
        """
        items = cls.objects.filter(
            officer=officer,
            is_deleted=False
        ).select_related('category', 'location', 'unit')
        return [{
            'sku': item.sku,
            'name': item.name,
            'category': item.category.name if item.category else 'Uncategorized',
            'location': item.location.name if item.location else 'No Location',
            'asset_status': item.get_asset_status_display(),
            'current_condition': item.get_current_condition_display() if item.current_condition else 'N/A',
            'vehicle_registration': item.vehicle_registration if item.vehicle_registration else 'N/A',
            'section': item.section if item.section else 'N/A',
            'allotment': item.allotment if item.allotment else 'N/A',
        } for item in items]

    class Meta:
        """Meta options for the InventoryItem model."""
        ordering = ['name']
        indexes = [
            models.Index(fields=['sku']),
            models.Index(fields=['name']),
            models.Index(fields=['expiry_date']),
            models.Index(fields=['tender_status']),
            models.Index(fields=['tender']),
            models.Index(fields=['tender_eligibility']),
            models.Index(fields=['registration_expiry_date']),
            models.Index(fields=['asset_status']),
            models.Index(fields=['disposal_date']),
        ]

    def __str__(self):
        """Returns a string representation of the item.

        Returns:
            str: The item name and SKU in the format 'name (sku)'.
        """
        return f"{self.name} ({self.sku})"


class TenderBid(models.Model):
    BID_STATUS_CHOICES = [
        ('SUBMITTED', 'Submitted'),
        ('UNDER_EVALUATION', 'Under Evaluation'),
        ('SHORTLISTED', 'Shortlisted'),
        ('AWARDED', 'Awarded'),
        ('REJECTED', 'Rejected'),
        ('WITHDRAWN', 'Withdrawn'),
    ]
    
    tender = models.ForeignKey(Tender, on_delete=models.CASCADE, related_name='bids')
    bidder_name = models.CharField(max_length=300, help_text="Name of bidding company/individual")
    bidder_contact = models.CharField(max_length=100, blank=True, help_text="Contact person")
    bidder_email = models.EmailField(help_text="Contact email")
    bidder_phone = models.CharField(max_length=20, validators=[
        RegexValidator(regex=r'^\+?1?\d{9,15}$', message="Phone number format: '+999999999'")])
    bidder_address = models.TextField(blank=True, help_text="Bidder's address")
    
    bid_amount = models.DecimalField(max_digits=15, decimal_places=2, help_text="Bid amount offered")
    bid_security = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True, help_text="Bid security amount")
    bid_document = models.FileField(upload_to='bid_documents/', null=True, blank=True, help_text="Bid document file")
    
    status = models.CharField(max_length=20, choices=BID_STATUS_CHOICES, default='SUBMITTED')
    submission_date = models.DateTimeField(auto_now_add=True)
    evaluation_notes = models.TextField(blank=True, help_text="Evaluation committee notes")
    
    bid_items = models.ManyToManyField(
        InventoryItem, 
        through='BidItem', 
        related_name='bids_received',
        blank=True,
        help_text="Specific items this bid applies to"
    )
    
    class Meta:
        ordering = ['-submission_date']
        indexes = [
            models.Index(fields=['tender']),
            models.Index(fields=['status']),
            models.Index(fields=['bidder_name']),
        ]
        verbose_name_plural = 'Tender Bids'
    
    def __str__(self):
        return f"Bid from {self.bidder_name} for {self.tender.tender_number}"
    
    @property
    def is_winning_bid(self):
        return self.status == 'AWARDED'
    
    def award_bid(self):
        self.status = 'AWARDED'
        self.save()
        
        for bid_item in self.bid_items.all():
            if bid_item.tender_status == 'ON_TENDER':
                bid_item.award_tender(
                    sale_price=self.bid_amount,
                    buyer_info=self.bidder_name,
                    award_date=date.today()
                )


class BidItem(models.Model):
    bid = models.ForeignKey(TenderBid, on_delete=models.CASCADE)
    item = models.ForeignKey(InventoryItem, on_delete=models.CASCADE)
    bid_price_for_item = models.DecimalField(
        max_digits=15, 
        decimal_places=2, 
        help_text="Bid price specifically for this item"
    )
    notes = models.TextField(blank=True, help_text="Specific notes about this item in the bid")
    
    class Meta:
        unique_together = ['bid', 'item']
        verbose_name = 'Bid Item'
        verbose_name_plural = 'Bid Items'
    
    def __str__(self):
        return f"{self.bid.bidder_name} - {self.item.name}"


class InventoryHistory(models.Model):
    ACTION_CHOICES = [
        ('STOCK_IN', 'Stock In'),
        ('STOCK_OUT', 'Stock Out'),
        ('ADJUSTMENT', 'Adjustment'),
        ('NEW', 'New Item'),
        ('EDIT', 'Edit'),
        ('DELETE', 'Delete'),
        ('TENDER_PROPOSED', 'Proposed for Tender'),
        ('TENDER_LISTED', 'Put on Tender'),
        ('TENDER_SOLD', 'Sold via Tender'),
        ('TENDER_CANCELLED', 'Tender Cancelled'),
        ('TENDER_RETURNED', 'Returned from Tender'),
        ('MAINTENANCE', 'Maintenance Performed'),
        ('CHECKLIST_CREATED', 'Checklist Created'),
        ('CHECKLIST_SUBMITTED', 'Checklist Submitted'),
        ('CHECKLIST_APPROVED', 'Checklist Approved'),
        ('CHECKLIST_REJECTED', 'Checklist Rejected'),
        ('MARKED_FOR_DISPOSAL', 'Marked for Disposal'),
        ('DISPOSAL', 'Disposed'),
    ]

    item = models.ForeignKey(InventoryItem, on_delete=models.CASCADE, related_name='history')
    action = models.CharField(max_length=20, choices=ACTION_CHOICES)
    quantity_before = models.IntegerField()
    quantity_after = models.IntegerField()
    note = models.TextField(blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='history_inventory_items')
    
    tender = models.ForeignKey(Tender, on_delete=models.SET_NULL, null=True, blank=True)
    tender_bid = models.ForeignKey(TenderBid, on_delete=models.SET_NULL, null=True, blank=True)
    maintenance_record = models.ForeignKey(VehicleMaintenance, on_delete=models.SET_NULL, null=True, blank=True)
    checklist = models.ForeignKey('OfficerChecklist', on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        ordering = ['-timestamp']
        verbose_name_plural = 'Inventory History'

    def __str__(self):
        return f"{self.item.name} - {self.action} ({self.timestamp})"


class Notification(models.Model):
    NOTIFICATION_TYPE_CHOICES = [
        ('VEHICLE_REGISTRATION', 'Vehicle Registration Due'),
        ('MAINTENANCE_DUE', 'Maintenance Due'),
        ('TENDER_PROPOSED', 'Tender Proposed'),
        ('TENDER_LISTED', 'Tender Listed'),
        ('TENDER_SOLD', 'Tender Sold'),
        ('TENDER_CANCELLED', 'Tender Cancelled'),
        ('CHECKLIST_REQUESTED', 'Checklist Requested'),
        ('CHECKLIST_SUBMITTED', 'Checklist Submitted'),
        ('CHECKLIST_APPROVED', 'Checklist Approved'),
        ('CHECKLIST_REJECTED', 'Checklist Rejected'),
        ('ASSET_MARKED_FOR_DISPOSAL', 'Asset Marked for Disposal'),
        ('ASSET_DISPOSED', 'Asset Disposed'),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications')
    notification_type = models.CharField(max_length=50, choices=NOTIFICATION_TYPE_CHOICES)
    message = models.TextField()
    item = models.ForeignKey(InventoryItem, on_delete=models.CASCADE, related_name='notifications', null=True, blank=True)
    checklist = models.ForeignKey('OfficerChecklist', on_delete=models.CASCADE, related_name='notifications', null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    is_read = models.BooleanField(default=False)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'is_read']),
            models.Index(fields=['notification_type']),
        ]

    def __str__(self):
        return f"{self.get_notification_type_display()} for {self.item.name if self.item else 'Checklist'}"


class OfficerChecklist(models.Model):
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('SUBMITTED', 'Submitted'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
    ]

    officer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='checklists')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='created_checklists')
    created_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')
    reason = models.CharField(max_length=200, help_text="Reason for checklist (e.g., termination, resignation, retirement)")
    notes = models.TextField(blank=True, help_text="Additional notes about the checklist")
    items = models.ManyToManyField(InventoryItem, related_name='checklists')
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='reviewed_checklists')

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['officer', 'status']),
            models.Index(fields=['created_at']),
        ]

    def __str__(self):
        return f"Checklist for {self.officer.get_full_name()} - {self.get_status_display()}"

    def initiate_checklist(self):
        """Populate checklist with all assets assigned to the officer and log creation"""
        assets = InventoryItem.objects.filter(officer=self.officer, is_deleted=False)
        self.items.set(assets)
        self.save()

        # Log checklist creation in InventoryHistory
        for item in assets:
            InventoryHistory.objects.create(
                item=item,
                action='CHECKLIST_CREATED',
                quantity_before=item.quantity,
                quantity_after=item.quantity,
                note=f"Checklist created for {self.officer.get_full_name()}: {self.reason}",
                user=self.created_by,
                checklist=self
            )

        # Create notification for officer
        Notification.objects.create(
            user=self.officer,
            notification_type='CHECKLIST_REQUESTED',
            message=f"Asset checklist requested for offboarding: {self.reason}",
            checklist=self
        )
        if self.officer.email:
            from django.core.mail import send_mail
            send_mail(
                subject='Asset Checklist Requested',
                message=f"Please review and submit the asset checklist for offboarding: {self.reason}",
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[self.officer.email],
                fail_silently=True
            )

    def submit_checklist(self, notes=""):
        """Mark checklist as submitted and log the action"""
        self.status = 'SUBMITTED'
        self.submitted_at = timezone.now()
        self.notes = notes
        self.save()

        # Log in history for each item
        for item in self.items.all():
            InventoryHistory.objects.create(
                item=item,
                action='CHECKLIST_SUBMITTED',
                quantity_before=item.quantity,
                quantity_after=item.quantity,
                note=f"Checklist submitted by {self.officer.get_full_name()}: {self.reason}. Notes: {notes}",
                user=self.officer,
                checklist=self
            )

        # Notify reviewer (created_by)
        Notification.objects.create(
            user=self.created_by,
            notification_type='CHECKLIST_SUBMITTED',
            message=f"Asset checklist submitted by {self.officer.get_full_name()} for {self.reason}",
            checklist=self
        )
        if self.created_by.email:
            from django.core.mail import send_mail
            send_mail(
                subject='Asset Checklist Submitted',
                message=f"Asset checklist submitted by {self.officer.get_full_name()} for {self.reason}",
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[self.created_by.email],
                fail_silently=True
            )

    def approve_checklist(self, reviewer, notes=""):
        """Approve the checklist and log the action"""
        self.status = 'APPROVED'
        self.reviewed_at = timezone.now()
        self.reviewed_by = reviewer
        self.notes = notes
        self.save()

        # Log in history for each item
        for item in self.items.all():
            InventoryHistory.objects.create(
                item=item,
                action='CHECKLIST_APPROVED',
                quantity_before=item.quantity,
                quantity_after=item.quantity,
                note=f"Checklist approved for {self.officer.get_full_name()}: {self.reason}. Notes: {notes}",
                user=reviewer,
                checklist=self
            )

        # Notify officer
        Notification.objects.create(
            user=self.officer,
            notification_type='CHECKLIST_APPROVED',
            message=f"Asset checklist approved for {self.reason}",
            checklist=self
        )
        if self.officer.email:
            from django.core.mail import send_mail
            send_mail(
                subject='Asset Checklist Approved',
                message=f"Your asset checklist for {self.reason} has been approved.",
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[self.officer.email],
                fail_silently=True
            )

    def reject_checklist(self, reviewer, notes=""):
        """Reject the checklist and log the action"""
        self.status = 'REJECTED'
        self.reviewed_at = timezone.now()
        self.reviewed_by = reviewer
        self.notes = notes
        self.save()

        # Log in history for each item
        for item in self.items.all():
            InventoryHistory.objects.create(
                item=item,
                action='CHECKLIST_REJECTED',
                quantity_before=item.quantity,
                quantity_after=item.quantity,
                note=f"Checklist rejected for {self.officer.get_full_name()}: {self.reason}. Notes: {notes}",
                user=reviewer,
                checklist=self
            )

        # Notify officer
        Notification.objects.create(
            user=self.officer,
            notification_type='CHECKLIST_REJECTED',
            message=f"Asset checklist rejected for {self.reason}: {notes}",
            checklist=self
        )
        if self.officer.email:
            from django.core.mail import send_mail
            send_mail(
                subject='Asset Checklist Rejected',
                message=f"Your asset checklist for {self.reason} was rejected: {notes}",
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[self.officer.email],
                fail_silently=True
            )

    def mark_assets_for_disposal(self, item_ids, reason, notes="", user=None):
        """Mark selected checklist assets for disposal"""
        items = self.items.filter(id__in=item_ids, is_deleted=False)
        for item in items:
            item.mark_for_disposal(reason=reason, notes=notes, user=user)
        
        # Log checklist-specific action
        InventoryHistory.objects.create(
            item=None,  # No specific item, as this applies to multiple
            action='MARKED_FOR_DISPOSAL',
            quantity_before=0,
            quantity_after=0,
            note=f"Assets marked for disposal in checklist for {self.officer.get_full_name()}: {reason}. Notes: {notes}",
            user=user,
            checklist=self
        )
        
        Notification.objects.create(
            user=self.officer,
            notification_type='ASSET_MARKED_FOR_DISPOSAL',
            message=f"Assets in checklist for {self.reason} marked for disposal: {reason}",
            checklist=self
        )
        if self.officer.email:
            from django.core.mail import send_mail
            send_mail(
                subject='Assets Marked for Disposal',
                message=f"Assets in your checklist for {self.reason} have been marked for disposal: {reason}. Notes: {notes}",
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[self.officer.email],
                fail_silently=True
            )

    def dispose_checklist_assets(self, item_ids, disposal_date=None, notes="", user=None):
        """Dispose selected checklist assets"""
        items = self.items.filter(id__in=item_ids, asset_status='MARKED_FOR_DISPOSAL')
        for item in items:
            item.dispose_asset(disposal_date=disposal_date, notes=notes, user=user)
            self.items.remove(item)  # Remove disposed items from checklist
        
        # Log checklist-specific action
        InventoryHistory.objects.create(
            item=None,
            action='DISPOSAL',
            quantity_before=0,
            quantity_after=0,
            note=f"Assets disposed in checklist for {self.officer.get_full_name()}: {notes}",
            user=user,
            checklist=self
        )
        
        Notification.objects.create(
            user=self.officer,
            notification_type='ASSET_DISPOSED',
            message=f"Assets in checklist for {self.reason} have been disposed",
            checklist=self
        )
        if self.officer.email:
            from django.core.mail import send_mail
            send_mail(
                subject='Assets Disposed',
                message=f"Assets in your checklist for {self.reason} have been disposed. Notes: {notes}",
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[self.officer.email],
                fail_silently=True
            )

    @classmethod
    def generate_audit_trail_report(cls, checklist_id):
        """Generate audit trail report for a specific checklist"""
        checklist = cls.objects.get(id=checklist_id)
        history_entries = InventoryHistory.objects.filter(
            checklist=checklist
        ).select_related('item', 'user').order_by('timestamp')
        return [{
            'timestamp': entry.timestamp,
            'action': entry.get_action_display(),
            'item': entry.item.name if entry.item else 'Checklist',
            'sku': entry.item.sku if entry.item else 'N/A',
            'user': entry.user.get_full_name() if entry.user else 'Unknown',
            'note': entry.note,
        } for entry in history_entries]