from datetime import date, datetime
from io import BytesIO
from math import floor

import qrcode
from django.contrib.auth.models import AbstractUser, User
from django.core.files.base import ContentFile
from django.core.validators import RegexValidator
from django.db import models
from django.db.models.signals import post_save
from django.db.utils import IntegrityError
from django.dispatch import receiver
from django.urls import reverse  # added for canonical url
from django.utils import timezone
from django.utils.text import slugify


class PngPhoneNumberField(models.CharField):
    default_validators = [
        RegexValidator(
            regex=r'^\(\+675\)\d{8}$',
            message='Phone number must be in the format "(+675)XXXXXXXX".',
            code='invalid_phone_number'
        ),
    ]

    def __init__(self, *args, **kwargs):
        kwargs['max_length'] = 15  # "(+675)XXXXXXXX" has 15 characters
        super().__init__(*args, **kwargs)



class Region(models.Model):
    id = models.AutoField(primary_key=True)
    
    REGIONS_LIST = (
        ('HIGHLANDS', 'Highlands'),
        ('MOMASE', 'Momase'),
        ('SOUTHERN', 'Southern'),
        ('NGI', 'NGI'),
    )

    name = models.CharField(max_length=14, 
                            choices=REGIONS_LIST, 
                            unique=True, 
                            blank=True, 
                            verbose_name="Region",
                            )
    
    def __str__(self):
        return self.name
    
    objects = models.Manager()


class Province(models.Model):
    id = models.AutoField(primary_key=True)

    region = models.ForeignKey(Region, on_delete=models.CASCADE, default=1)
    name = models.CharField(max_length=255,unique=True)
    
    def __str__(self):
        return self.name
    
    objects = models.Manager()


class District(models.Model):
    id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=255)
    province = models.ForeignKey(Province, on_delete=models.CASCADE, default=1)  # need to give defauult province

    slug = models.SlugField(unique=True, blank=True, 
                            verbose_name="District Unique ID",
                            )

    def save(self, *args, **kwargs):
        # Generate the slug by concatenating id and name
        if not self.slug:
            self.slug = slugify(f"{self.name}-{self.province.name}")
        super().save(*args, **kwargs)

    def __str__(self):
        return self.slug
    
    objects = models.Manager()


class Ward(models.Model):
    id = models.AutoField(primary_key=True)
    ward_number = models.IntegerField(blank=True, verbose_name = "Ward Number")
    name = models.CharField(max_length=255, verbose_name="Name of Ward", blank=True)
    district = models.ForeignKey(District, on_delete=models.CASCADE, default=1)
    # province = models.ForeignKey(Province, on_delete=models.DO_NOTHING, default=1)
    
    slug = models.SlugField(unique=True, blank=True, 
                            verbose_name="District Unique ID",
                            )

    def save(self, *args, **kwargs):
        # Generate the slug by concatenating id and name
        if not self.slug:
            self.slug = slugify(f"{str(self.ward_number)}-{self.name}-{self.district.slug}")
        super().save(*args, **kwargs)

    def __str__(self):
        return self.slug
    
    objects = models.Manager()


class Village(models.Model):
    id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=255, verbose_name="Name of Village")
    ward = models.ForeignKey(Ward, on_delete=models.CASCADE, default=1)
    # district = models.ForeignKey(District, on_delete=models.DO_NOTHING, default=1)
    # province = models.ForeignKey(Province, on_delete=models.DO_NOTHING, default=1)
    
    slug = models.SlugField(unique=True, 
                            blank=True, 
                            verbose_name="Village Unique ID",
                            )

    def save(self, *args, **kwargs):
        # Generate the slug by concatenating id and name
        if not self.slug:
            self.slug = slugify(f"{self.name}-{self.ward.slug}")
        super().save(*args, **kwargs)

    def __str__(self):
        return self.slug
    
    objects = models.Manager()


class CoffeeGrowerProfile(models.Model):
    json_data = models.FileField(upload_to='json_data/', null=True, blank=True)
    
    # Farmer Information
    given_name = models.CharField(max_length=100, verbose_name="Given Name")
    surname = models.CharField(max_length=100, verbose_name="Surname")
    middle_name = models.CharField(max_length=100, verbose_name="Middle Name", blank=True)
    name = models.CharField(max_length=100, verbose_name="Full Name of Coffee Grower", blank=True)
    slug = models.SlugField(unique=True, blank=True, verbose_name="Grower Unique ID", null=True)
    
    GENDER_CHOICES = (
        ('Male', 'Male'),
        ('Female', 'Female'),
    )
    gender = models.CharField(max_length=7, choices=GENDER_CHOICES)

    date_of_birth = models.DateField(verbose_name="Date of Birth", blank=True, null=True)  # Already present
    age = models.IntegerField(blank=True, null=True)  # Automatically calculated
    farm_name = models.CharField(max_length=255, blank=True, verbose_name="Farm Name")
    farmer_group = models.CharField(max_length=255, blank=True, verbose_name="Farmer Group")  

    email = models.EmailField(verbose_name="Email", blank=True, unique=True, null=True)
    phone_number = PngPhoneNumberField(blank=True, verbose_name="Phone Number")
    profile_pic = models.ImageField(upload_to='profile_pics/', verbose_name="Profile Picture", blank=True)
    qr_code = models.ImageField(upload_to='qr_codes/', blank=True, verbose_name="QR Code")

    # Farm Information
    farm_location = models.CharField(max_length=255, blank=True, verbose_name="Farm Location")
    gps_coordinates = models.CharField(max_length=50, blank=True, verbose_name="GPS Coordinates")  

    # Grower Status
    GROWER_STATUS_CHOICES = (
        ('Genuine', 'Genuine'),
        ('Prospect', 'Prospect'),
    )
    grower_status = models.CharField(
        max_length=10, 
        choices=GROWER_STATUS_CHOICES, 
        default='Genuine',
        verbose_name="Grower Status",
    )

    village = models.ForeignKey(Village, on_delete=models.CASCADE, blank=True, null=True, verbose_name="Village")
    address = models.CharField(max_length=255, blank=True)

    # Coffee Block Type
    COFFEE_BLOCK_TYPE_CHOICES = (
        ('Smallholder', 'Smallholder'),
        ('Plantation', 'Plantation'),
        ('Block', 'Block'),
    )
    coffee_block_type = models.CharField(
        max_length=20, 
        choices=COFFEE_BLOCK_TYPE_CHOICES, 
        default='block',
        verbose_name="Type of Coffee Block",
    )

    coffee_ha = models.DecimalField(max_digits=3, decimal_places=1, verbose_name="Coffee Hectares", blank=True, null=True)
    coffee_trees = models.PositiveIntegerField(verbose_name="Number of Coffee Trees", blank=True, null=True)

    # Coffee Type
    COFFEE_TYPE_CHOICES = (
        ('Arabica', 'Arabica'),
        ('Robusta', 'Robusta'),
        ('Liberica', 'Liberica'),
        ('Other', 'Other'),
    )
    coffee_type = models.CharField(
        max_length=10, 
        choices=COFFEE_TYPE_CHOICES, 
        default='Arabica',
        verbose_name="Type of Coffee",
    )

    parchment_yield_per_annum = models.IntegerField(verbose_name="Parchment Coffee Yield per Annum (Kg)", blank=True, null=True)
    greenbean_bags_per_annum = models.DecimalField(
        max_digits=5,
        decimal_places=1,
        verbose_name="Greenbean Bags (60kg Equivalent)",
        blank=True,
        null=True,
    )
    
    cherry_sold_to = models.CharField(max_length=255, blank=True, verbose_name="Cherry Coffee Sold To")
    parchment_sold_to = models.CharField(max_length=255, blank=True, verbose_name="Parchment Coffee Sold To")

    # Certification and Compliance
    CERTIFICATION_CHOICES = (
        ('Organic Certification', 'Organic Certification'),
        ('Fair Trade Certification', 'Fair Trade Certification'),
        ('Other Certification', 'Other Certification'),
    )
    certification_type = models.CharField(
        max_length=25,
        choices=CERTIFICATION_CHOICES,
        default='Organic Certification',
        verbose_name="Certification and Compliance",
    )

    organic_certified = models.BooleanField(default=True, null=True)
    registration_number = models.CharField(max_length=100, blank=True, verbose_name="Registration Number")
    renewal_date = models.DateField(blank=True, null=True, verbose_name="Renewal Date")
    farmer_signature = models.ImageField(upload_to='signatures/', blank=True, verbose_name="Signature of Farmer")
    
    # Bank Account Information
    bank_name = models.CharField(max_length=255, blank=True, verbose_name="Bank Name")
    account_number = models.CharField(max_length=20, blank=True, verbose_name="Account Number")
    account_name = models.CharField(max_length=255, blank=True, verbose_name="Account Name")

    # Official Use Only
    verified_by = models.CharField(max_length=100, blank=True, verbose_name="Verified By")
    position = models.CharField(max_length=100, blank=True, verbose_name="Position")
    date_of_verification = models.DateField(blank=True, null=True, verbose_name="Date of Verification")

    # Dates
    registration_date = models.DateField(auto_now_add=False, verbose_name="Date of Registration", blank=True, null=True)
    expiry_date = models.DateField(auto_now_add=False, verbose_name="Expiry Date", blank=True, null=True)
    date_updated = models.DateField(auto_now_add=True, verbose_name="Date Updated", blank=True, null=True)
    year = models.PositiveIntegerField(editable=False, null=True, blank=True)

    def save(self, *args, **kwargs):
        # Automatically generate and set the name field
        self.name = f"{self.given_name} {self.middle_name} {self.surname}".strip()
        
        if self.date_updated:
            self.year = self.date_updated.year
        today = date.today()
        self.age = today.year - self.date_of_birth.year - (
            (today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day)
        )

        # Generate slug
        if not self.slug:
            self.slug = slugify(f'{self.id}-{self.name}')

        # Generate QR Code
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(self.slug)
        qr.make(fit=True)

        qr_img = qr.make_image(fill_color="black", back_color="white")
        img_io = BytesIO()
        qr_img.save(img_io, 'PNG')
        self.qr_code.save(f'qr_{self.slug}.png', ContentFile(img_io.getvalue()), save=False)

        # Calculate greenbean_bags_per_annum
        if self.parchment_yield_per_annum:
            self.greenbean_bags_per_annum = round((0.7 * self.parchment_yield_per_annum) / 60, 1)

        # Generate address
        components = []
        if self.village:
            components.append(str(self.village.name))  # Add village name
            if self.village.ward:
                components.append(self.village.ward.name)
                if self.village.ward.district:
                    components.append(self.village.ward.district.name)
                    if self.village.ward.district.province:
                        components.append(self.village.ward.district.province.name)

        self.address = ', '.join(components)

        super().save(*args, **kwargs)

    def __str__(self):
        return self.name if self.name else "CoffeeGrowerProfile"



class JSONData(models.Model):
    name = models.CharField(max_length=100)
    json_file = models.FileField(upload_to='json_data/')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Jobs(models.Model):
	JOB_TYPES = [('remote', '1'), ('office', '2')]
	job_type = models.CharField(max_length=10, choices=JOB_TYPES, default='office')
	posted_on = models.DateField()
	location = models.CharField(max_length=50)


class Student(models.Model):
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    date_of_birth = models.DateField()
    email = models.EmailField(unique=True)

    def __str__(self):
        return self.first_name + " " + self.last_name


class Product(models.Model):
    name = models.CharField(max_length=100)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    category = models.CharField(max_length=50)

    def __str__(self):
        return self.name

'''
class CoffeePlantation(models.Model):
    name = models.CharField(max_length=100)
    location = models.PointField(geography=True, srid=4326)
    altitude = models.IntegerField()
    area_in_hectares = models.FloatField()
    temperature_celsius = models.DecimalField(max_digits=5, decimal_places=2)
    rainfall_mm_per_year = models.FloatField()
    owner = models.CharField(max_length=100)
    established_date = models.DateField()
    
    def __str__(self):
        return self.name
'''

class Movie(models.Model):
	movie_title = models.CharField(max_length=150)
	release_year = models.IntegerField()
	director = models.CharField(max_length=100)
	movie_poster = models.ImageField(upload_to='images/', blank=True)
	movie_plot = models.TextField()
	

	def __str__(self):
		return self.movie_title


class Dashboard(models.Model):
    name = models.CharField(max_length=250)

