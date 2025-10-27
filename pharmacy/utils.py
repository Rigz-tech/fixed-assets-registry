# utils.py
import logging

from django.db import transaction

from .models import AuditTrail

logger = logging.getLogger(__name__)

def log_audit_action(action, sender, instance, **kwargs):
    """Log actions to the audit trail"""
    try:
        with transaction.atomic():
            AuditTrail.objects.create(
                user=kwargs.get('user'),
                action=action,
                model_name=sender.__name__,
                record_id=instance.pk,
                details={
                    'action': action,
                    'model': sender.__name__,
                    'instance_id': instance.pk,
                    'metadata': kwargs
                },
                ip_address=kwargs.get('ip_address'),
                user_agent=kwargs.get('user_agent', '')[:200]
            )
    except Exception as e:
        logger.error(f"Failed to log audit action: {str(e)}")