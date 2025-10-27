# yourapp/management/commands/load_sample_data.py

import random
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from contract.models import Country, Exporter, QcVerifiedContract


class Command(BaseCommand):
    help = 'Loads sample data into the QcVerifiedContract model'

    def handle(self, *args, **kwargs):
        # Create sample exporters
        exporters = [
            Exporter.objects.create(exporter_name=f"Exporter {i}", id_number=f"{i:03d}")
            for i in range(1, 6)
        ]

        # Create sample countries
        countries = [
            Country.objects.create(country_name=name, member_status=status)
            for name, status in [
                ("USA", "MEMBER"),
                ("China", "NON_MEMBER"),
                ("Brazil", "MEMBER"),
                ("Germany", "MEMBER"),
                ("India", "NON_MEMBER")
            ]
        ]

        # Sample data for QcVerifiedContract
        for i in range(50):  # Create 50 sample contracts
            contract = QcVerifiedContract(
                proforma_type=random.choice(['A1', 'A2']),
                exporter=random.choice(exporters),
                country=random.choice(countries),
                cic_contract_number=f"CIC{i:04d}",
                overseas_contract_number=f"OVS{i:04d}",
                coffee_grade=random.choice(['A', 'B', 'C', 'Y', 'Y2', 'Y3', 'PB', 'Other']),
                shipment_mode=random.choice(['SEA', 'AIR', 'LAND']),
                packaging_mode=random.choice(['JB', 'GP', 'VP', 'BK', 'LJB', 'PB', 'MB', 'HSB', 'PC', 'WC', 'MD']),
                quantity_in_bags=Decimal(random.uniform(100, 1000)).quantize(Decimal('0.01')),
                total_kg_per_bag=Decimal(random.uniform(50, 100)).quantize(Decimal('0.01')),
                exchange_rate=Decimal(random.uniform(0.25, 0.35)).quantize(Decimal('0.0001')),
                fob_price_pgk=Decimal(random.uniform(1000, 5000)).quantize(Decimal('0.01')),
                buyer=f"Buyer {random.randint(1, 10)}",
                buyer_location=f"City {random.randint(1, 20)}",
                port_of_loading="Port Moresby",
                port_of_destination=f"Port {random.randint(1, 5)}",
                country_of_destination=random.choice(countries),
                month_of_export=timezone.now() - timezone.timedelta(days=random.randint(0, 365)),
                date_of_contract=timezone.now() - timezone.timedelta(days=random.randint(0, 180)),
                estimated_shipment_date=timezone.now() + timezone.timedelta(days=random.randint(30, 90)),
                status=random.choice(['DRAFT', 'NEW', 'REQUESTED', 'PENDING', 'SUBMITTED', 'APPROVED', 'EXPORTED', 'REJECTED', 'CANCELLED', 'VOID']),
                processing_method=random.choice(['W', 'N', 'H', 'P', 'W-H', 'M', 'D-T', 'F']),
            )
            contract.save()

        self.stdout.write(self.style.SUCCESS('Successfully loaded sample data'))
        