import logging

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver
from django.utils import timezone

from pharmacy.models import Dispensation, DrugBatch, PrescriptionItem, StockAlert

logger = logging.getLogger(__name__)

@receiver(post_save, sender=get_user_model())
def handle_user_access(sender, instance, created, **kwargs):
    """
    Signal to handle when a user is added to specific apps
    """
    if created:
        # Here you would add logic for base user creation
        pass

@receiver(pre_save, sender=PrescriptionItem)
def validate_prescription_item(sender, instance, **kwargs):
    """
    Comprehensive validation for prescription items before saving
    """
    # Validate custom dosage
    if instance.dosage == 'custom' and not instance.custom_dosage:
        raise ValidationError("Custom dosage is required when selecting custom dosage.")
    
    # Validate drug expiration
    if instance.drug.expiry_date < timezone.now().date():
        raise ValidationError("Cannot prescribe expired drugs")
    
    # Validate drug stock
    if instance.pk:  # On update
        original = PrescriptionItem.objects.get(pk=instance.pk)
        if original.drug != instance.drug or original.quantity != instance.quantity:
            if instance.drug.stock < instance.quantity:
                raise ValidationError(
                    f"Only {instance.drug.stock} units available (requested {instance.quantity})"
                )
    elif instance.drug.stock < instance.quantity:  # On create
        raise ValidationError(
            f"Only {instance.drug.stock} units available (requested {instance.quantity})"
        )
    
    # Prevent changes to dispensed items
    if instance.pk and PrescriptionItem.objects.filter(
        pk=instance.pk, is_dispensed=True
    ).exists():
        raise ValidationError("Cannot modify dispensed items")

@receiver(post_save, sender=PrescriptionItem)
def log_prescription_item_activity(sender, instance, created, **kwargs):
    """Enhanced activity logging for prescription items"""
    action = 'created' if created else 'updated'
    logger.info(
        f"PrescriptionItem {instance.id} {action} by user {instance.prescription.prescriber.user.username} "
        f"(Prescription: {instance.prescription.id}, Drug: {instance.drug.name}, "
        f"Qty: {instance.quantity}, Dispensed: {instance.is_dispensed})"
    )

@receiver(pre_save, sender=Dispensation)
def validate_dispensation(sender, instance, **kwargs):
    """
    Validate dispensation before saving
    """
    if instance.quantity <= 0:
        raise ValidationError("Dispensation quantity must be positive")
    
    if instance.pk:  # Existing dispensation
        original = Dispensation.objects.get(pk=instance.pk)
        if original.batch != instance.batch or original.quantity != instance.quantity:
            if instance.batch.remaining_quantity < instance.quantity:
                raise ValidationError(
                    f"Batch only has {instance.batch.remaining_quantity} units remaining"
                )
    elif instance.batch.remaining_quantity < instance.quantity:  # New dispensation
        raise ValidationError(
            f"Batch only has {instance.batch.remaining_quantity} units remaining"
        )

@receiver(post_save, sender=Dispensation)
def update_inventory_and_status(sender, instance, created, **kwargs):
    """
    Handle post-save operations for dispensations:
    1. Update batch remaining quantity
    2. Update prescription item status if fully dispensed
    """
    if created:
        with transaction.atomic():
            # Update batch quantity
            instance.batch.remaining_quantity -= instance.quantity
            instance.batch.save()
            
            # Update prescription item status
            item = instance.prescription_item
            if item.remaining_quantity <= 0:
                item.is_dispensed = True
                item.save(update_fields=['is_dispensed'])
            
            logger.info(
                f"Dispensation {instance.id} created for PrescriptionItem {item.id} "
                f"(Batch: {instance.batch.batch_number}, Qty: {instance.quantity})"
            )

@receiver(post_save, sender=DrugBatch)
def check_stock_levels(sender, instance, **kwargs):
    """
    Create or resolve stock alerts when batch quantities change
    """
    try:
        drug = instance.drug
        total_stock = DrugBatch.objects.filter(
            drug=drug,
            is_expired=False
        ).aggregate(
            total=Sum('remaining_quantity')
        )['total'] or 0

        if total_stock < drug.low_stock_threshold:
            # Create or update alert
            StockAlert.objects.update_or_create(
                drug=drug,
                resolved=False,
                defaults={
                    'threshold': drug.low_stock_threshold,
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
        logger.error(f"Error in stock level check for drug {instance.drug_id}: {str(e)}")