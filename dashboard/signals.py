# dashboard/signals.py
from django.db.models.signals import post_save
from django.dispatch import receiver

from pharmacy.models import Prescription

from .views import send_dashboard_update


@receiver(post_save, sender=Prescription)
def prescription_created(sender, instance, created, **kwargs):
    if created:
        send_dashboard_update()