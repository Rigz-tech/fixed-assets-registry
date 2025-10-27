from django.contrib.postgres.fields import JSONField
from django.db import models

from pharmacy.models import (
    Dispensation,
    Drug,
    DrugBatch,
    PatientProfile,
    Prescription,
    StaffProfile,
    StockAlert,
)

# Remove this import:
# from django.contrib.postgres.fields import JSONField

class DashboardCache(models.Model):
    """Cached data for dashboard performance"""
    cache_key = models.CharField(max_length=255, unique=True)
    data = models.JSONField()  # Changed from JSONField to models.JSONField
    last_updated = models.DateTimeField(auto_now=True)
    expires_at = models.DateTimeField()

    class Meta:
        verbose_name = "Dashboard Cache"
        verbose_name_plural = "Dashboard Caches"
        indexes = [
            models.Index(fields=['cache_key']),
            models.Index(fields=['expires_at']),
        ]

    def __str__(self):
        return f"Cache for {self.cache_key}"

class DashboardConfiguration(models.Model):
    """Configuration for dashboard display"""
    name = models.CharField(max_length=100, unique=True)
    settings = models.JSONField(default=dict)  # Changed from JSONField to models.JSONField
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name = "Dashboard Configuration"
        verbose_name_plural = "Dashboard Configurations"

    def __str__(self):
        return self.name