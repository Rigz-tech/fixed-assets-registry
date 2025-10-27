from datetime import date, timedelta

from django.core.management.base import BaseCommand

from inventory.models import InventoryItem, VehicleMaintenance


class Command(BaseCommand):
    help = 'Check for upcoming vehicle registrations and maintenance'

    def handle(self, *args, **kwargs):
        today = date.today()
        # Check vehicle registrations
        items = InventoryItem.objects.filter(
            category__asset_type__in=['VEHICLE', 'MOTOR_BIKE'],
            registration_expiry_date__lte=today + timedelta(days=30),
            registration_expiry_date__gte=today
        )
        for item in items:
            item.full_clean()  # Trigger signal via save
            item.save()

        # Check maintenance
        maintenance_records = VehicleMaintenance.objects.filter(
            is_scheduled=True,
            next_service_date__lte=today + timedelta(days=30),
            next_service_date__gte=today
        )
        for record in maintenance_records:
            record.save()  # Trigger signal