from datetime import date, timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver
from django.utils import timezone

from .models import InventoryItem, Notification, VehicleMaintenance


@receiver(pre_save, sender=InventoryItem)
def check_vehicle_registration_and_tender(sender, instance, **kwargs):
    """Check for vehicle registration expiry and tender status changes, send notifications."""
    if instance.pk:
        try:
            old_instance = InventoryItem.objects.get(pk=instance.pk)
            today = date.today()
            
            # Check for vehicle registration expiry (within 30 days)
            if (instance.category and instance.category.is_vehicle_related and 
                instance.registration_expiry_date and instance.officer):
                delta = instance.registration_expiry_date - today
                if 0 <= delta.days <= 30:
                    message = (
                        f"Vehicle {instance.name} (Registration: {instance.vehicle_registration}) "
                        f"is due for registration renewal on {instance.registration_expiry_date}."
                    )
                    Notification.objects.create(
                        user=instance.officer,
                        notification_type='VEHICLE_REGISTRATION',
                        message=message,
                        item=instance
                    )
                    if instance.officer.email:
                        send_mail(
                            subject='Vehicle Registration Due',
                            message=message,
                            from_email=settings.DEFAULT_FROM_EMAIL,
                            recipient_list=[instance.officer.email],
                            fail_silently=True
                        )

            # Check for tender status changes
            if old_instance.tender_status != instance.tender_status and instance.officer:
                tender_actions = {
                    'TENDER_PROPOSED': f"Item {instance.name} (SKU: {instance.sku}) has been proposed for tender.",
                    'ON_TENDER': f"Item {instance.name} (SKU: {instance.sku}) is now on tender (Tender: {instance.tender.tender_number}).",
                    'TENDER_SOLD': f"Item {instance.name} (SKU: {instance.sku}) was sold via tender to {instance.tender_buyer} for {instance.tender_sale_price}.",
                    'TENDER_CANCELLED': f"Tender for item {instance.name} (SKU: {instance.sku}) was cancelled."
                }
                action = tender_actions.get(instance.tender_status)
                if action:
                    Notification.objects.create(
                        user=instance.officer,
                        notification_type=instance.tender_status,
                        message=action,
                        item=instance
                    )
                    if instance.officer.email:
                        send_mail(
                            subject=f"Tender Update: {instance.name}",
                            message=action,
                            from_email=settings.DEFAULT_FROM_EMAIL,
                            recipient_list=[instance.officer.email],
                            fail_silently=True
                        )

        except InventoryItem.DoesNotExist:
            pass


@receiver(post_save, sender=VehicleMaintenance)
def check_maintenance_due(sender, instance, created, **kwargs):
    """Check for upcoming maintenance and send notifications."""
    if instance.is_scheduled and instance.next_service_date and instance.item.officer:
        today = date.today()
        delta = instance.next_service_date - today
        if 0 <= delta.days <= 30:
            message = (
                f"Maintenance ({instance.get_maintenance_type_display()}) for {instance.item.name} "
                f"(Registration: {instance.item.vehicle_registration}) is due on {instance.next_service_date}."
            )
            Notification.objects.create(
                user=instance.item.officer,
                notification_type='MAINTENANCE_DUE',
                message=message,
                item=instance.item
            )
            if instance.item.officer.email:
                send_mail(
                    subject='Vehicle Maintenance Due',
                    message=message,
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[instance.item.officer.email],
                    fail_silently=True
                )