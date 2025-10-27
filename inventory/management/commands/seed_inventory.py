# your_app/management/commands/seed_inventory.py
import random
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from contract.models import CustomUser
from inventory.models import (
    Category,
    InventoryItem,
    Location,
    Office,
    Program,
    Supplier,
    Unit,
)


class Command(BaseCommand):
    help = 'Seed sample data for inventory app'

    def handle(self, *args, **kwargs):
        from django.conf import settings
        User = settings.AUTH_USER_MODEL
        user, created = CustomUser.objects.get_or_create(username='admin', defaults={'email': 'admin@example.com'})
        if created:
            user.set_password('password123')
            user.save()
            self.stdout.write(self.style.SUCCESS('Created default admin user'))

        # Seed Units
        units = ['Piece', 'Box', 'Pack', 'Liter', 'Meter']
        unit_objs = []
        for u in units:
            obj, _ = Unit.objects.get_or_create(user=user, name=u, abbreviation=u[:2].lower())
            unit_objs.append(obj)

        # Seed Categories
        categories = ['Electronics', 'Furniture', 'Stationery', 'Vehicles']
        category_objs = []
        for c in categories:
            is_vehicle = True if c == 'Vehicles' else False
            obj, _ = Category.objects.get_or_create(user=user, name=c, is_vehicle=is_vehicle)
            category_objs.append(obj)

        # Seed Locations
        locations = ['Warehouse A', 'Warehouse B', 'Office Storage']
        location_objs = []
        for l in locations:
            obj, _ = Location.objects.get_or_create(user=user, name=l, description=f'{l} description')
            location_objs.append(obj)

        # Seed Suppliers
        suppliers = ['Supplier One', 'Supplier Two', 'Supplier Three']
        supplier_objs = []
        for s in suppliers:
            obj, _ = Supplier.objects.get_or_create(
                user=user,
                name=s,
                contact_person='John Doe',
                email='supplier@example.com',
                phone='+1234567890',
                address='123 Example St'
            )
            supplier_objs.append(obj)

        # Seed Programs
        programs = ['Office Program', 'Logistics Program', 'IT Program']
        program_objs = []
        for p in programs:
            obj, _ = Program.objects.get_or_create(user=user, name=p, description=f'{p} description')
            program_objs.append(obj)

        # Seed Offices
        offices = ['Head Office', 'Branch Office', 'Remote Office']
        office_objs = []
        for o in offices:
            obj, _ = Office.objects.get_or_create(user=user, name=o)
            office_objs.append(obj)

        # Generate 21 Inventory Items
        item_base_names = [
            'Laptop', 'Desk Chair', 'Printer Paper', 'Projector', 'Company Car', 'Whiteboard Marker',
            'Desktop Computer', 'Office Desk', 'Scanner', 'Tablet', 'Filing Cabinet', 'Conference Table',
            'Monitor', 'Mouse', 'Keyboard', 'Router', 'Copier', 'Vehicle Truck', 'Ink Cartridge', 'Pen', 'Stapler'
        ]

        for name in item_base_names[:21]:
            quantity = random.randint(1, 50)
            reorder_level = random.randint(5, 10)
            unit = random.choice(unit_objs)
            category = random.choice(category_objs)
            location = random.choice(location_objs)
            supplier = random.choice(supplier_objs)
            program = random.choice(program_objs)
            office = random.choice(office_objs)
            cost_price = random.uniform(50, 500)
            selling_price = cost_price + random.uniform(10, 200)
            expiry_date = date.today() + timedelta(days=random.randint(30, 365)) if 'Paper' in name or 'Marker' in name else None

            item = InventoryItem(
                user=user,
                name=name,
                description=f'{name} description',
                quantity=quantity,
                reorder_level=reorder_level,
                unit=unit,
                category=category,
                location=location,
                supplier=supplier,
                program=program,
                office=office,
                cost_price=round(cost_price, 2),
                selling_price=round(selling_price, 2),
                expiry_date=expiry_date,
                officer='Officer A',
                vehicle_registration='ABC-123' if category.is_vehicle else None,
            )
            item.save()  # Generates SKU, QR code, and barcode
            self.stdout.write(self.style.SUCCESS(f'Created item: {item.name} ({item.sku})'))

        self.stdout.write(self.style.SUCCESS('Successfully created 21 inventory items!'))
