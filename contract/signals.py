# contracts/signals.py
import logging

from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import CustomUser

logger = logging.getLogger(__name__)

@receiver(post_save, sender=CustomUser)
def generate_user_qr_code(sender, instance, created, **kwargs):
    if created and not instance.qr_code:
        try:
            instance.generate_qr_code()
            instance.save()
        except Exception as e:
            logger.error(f"Failed to generate QR code for user {instance.pk}: {str(e)}")