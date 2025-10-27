import logging
from decimal import Decimal

from django.core.validators import (
    MaxValueValidator,
    MinValueValidator,
    RegexValidator,
)
from django.db import models
from django.db.models import Index, UniqueConstraint
from django.utils.translation import gettext_lazy as _

logger = logging.getLogger(__name__)

class Province(models.Model):
    name = models.CharField(
        max_length=100, 
        unique=True, 
        verbose_name=_("Province Name")
    )
    code = models.CharField(
        max_length=2,
        unique=True,
        verbose_name=_("Province Code"),
        validators=[RegexValidator(r'^[A-Z0-9]{2}$')]
    )

    class Meta:
        verbose_name_plural = _("Provinces")
        constraints = [
            UniqueConstraint(
                models.functions.Lower('name'),
                name='unique_province_name_ci'
            )
        ]
        indexes = [
            Index(fields=['code'], name='province_code_idx')
        ]
        verbose_name = _("Province")
        verbose_name_plural = _("Provinces")

    def __str__(self):
        return self.name

class District(models.Model):
    province = models.ForeignKey(
        Province,
        on_delete=models.CASCADE,
        related_name='districts',
        verbose_name=_("Province")
    )
    name = models.CharField(max_length=100, verbose_name=_("District Name"))
    code = models.CharField(
        max_length=4,
        verbose_name=_("District Code"),
        validators=[RegexValidator(r'^[A-Z0-9]{4}$')]
    )

    class Meta:
        ordering = ['province', 'name']
        unique_together = ('name', 'province')
        verbose_name = _("District")
        verbose_name_plural = _("Districts")
        indexes = [
            Index(fields=['province', 'name'], name='district_province_name_idx')
        ]
    
    def __str__(self):
        return f"{self.name}, {self.province.name}"

class LLGWard(models.Model):
    district = models.ForeignKey(
        District,
        on_delete=models.CASCADE,
        related_name='llg_wards',
        verbose_name=_("District")
    )
    name = models.CharField(
        max_length=100, 
        verbose_name=_("LLG/Ward Name")
    )
    code = models.CharField(
        max_length=6,
        unique=True,  # Ensure the code is unique globally
        verbose_name=_("LLG/Ward Code"),
        validators=[RegexValidator(r'^[A-Z0-9]{6}$')]
    )

    class Meta:
        ordering = ['district', 'name']
        constraints = [
            UniqueConstraint(
                fields=['name', 'district'], 
                name='unique_llgward_name_per_district'
            ),
            UniqueConstraint(
                models.functions.Lower('name'),
                'district',
                name='unique_llgward_name_ci'
            ),
        ]
        indexes = [
            Index(fields=['name'], name='llgward_name_idx'),
            Index(fields=['district', 'name'], name='llgward_district_name_idx'),
        ]
        verbose_name = _("LLG/Ward")
        verbose_name_plural = _("LLG/Wards")

    def __str__(self):
        return f"{self.name} ({self.district})"


class Village(models.Model):
    llg_ward = models.ForeignKey(
        LLGWard,
        on_delete=models.CASCADE,
        related_name='villages',
        verbose_name=_("Village Ward")
    )
    name = models.CharField(max_length=100, verbose_name=_("Village Name"))
    code = models.CharField(
        max_length=8,
        unique=True,  # Ensure the code is unique globally
        verbose_name=_("Village Code"),
        validators=[RegexValidator(r'^[A-Z0-9]{8}$')]
    )
    latitude = models.DecimalField(
        max_digits=9, 
        decimal_places=6,
        null=True,
        blank=True,
        verbose_name=_("Latitude"),
        validators=[
            MinValueValidator(Decimal('-90')),
            MaxValueValidator(Decimal('90'))
        ]
    )
    longitude = models.DecimalField(
        max_digits=9, 
        decimal_places=6,
        null=True,
        blank=True,
        verbose_name=_("Longitude"),
        validators=[
            MinValueValidator(Decimal('-180')),
            MaxValueValidator(Decimal('180'))
        ]
    )

    class Meta:
        ordering = ['llg_ward', 'name']
        constraints = [
            UniqueConstraint(
                fields=['name', 'llg_ward'], 
                name='unique_village_name'
            )
        ]
        indexes = [
            Index(fields=['name'], name='village_name_idx'),
            Index(fields=['llg_ward', 'name'], name='village_llgward_name_idx'),
            Index(fields=['latitude', 'longitude'], name='village_lat_lon_idx'),
        ]
        verbose_name = _("Village")
        verbose_name_plural = _("Villages")

    def __str__(self):
        return f"{self.name} Village, {self.llg_ward}"
