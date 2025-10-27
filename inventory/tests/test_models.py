import datetime
from decimal import Decimal
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from inventory.models import (
    Category,
    InventoryHistory,
    InventoryItem,
    InventoryTransaction,
    Location,
    Notification,
    Office,
    Program,
    Supplier,
    Tender,
    Unit,
    VehicleMaintenance,
)


class InventoryItemTests(TestCase):
    """Test cases for the InventoryItem model."""

    def setUp(self):
        """Set up test data before each test."""
        self.CustomUser = get_user_model()
        self.user = self.CustomUser.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='securepassword123',
            user_type='STAFF'
        )
        self.category = Category.objects.create(
            user=self.user,
            name='Equipment',
            code='EQUIP',
            asset_type='PLANT_EQUIPMENT'
        )
        self.vehicle_category = Category.objects.create(
            user=self.user,
            name='Vehicle',
            code='VEH',
            asset_type='VEHICLE'
        )
        self.program = Program.objects.create(user=self.user, name='Test Program')
        self.office = Office.objects.create(user=self.user, name='Head Office', acronym='HQ')
        self.supplier = Supplier.objects.create(
            user=self.user,
            name='Test Supplier',
            phone='+1234567890'
        )
        self.unit = Unit.objects.create(user=self.user, name='Piece', abbreviation='pc')
        self.location = Location.objects.create(user=self.user, name='Warehouse')
        self.tender = Tender.objects.create(
            user=self.user,
            tender_number='TENDER-001',
            title='Test Tender',
            publication_date=timezone.now().date(),
            bid_opening_date=timezone.now().date(),
            bid_closing_date=timezone.now().date() + datetime.timedelta(days=30),
            tender_authority='Test Authority',
            contact_email='contact@example.com',
            contact_phone='+1234567890',
            status='OPEN'
        )
        self.item_data = {
            'name': 'Test Item',
            'quantity': 10,
            'reorder_level': 5,
            'cost_price': Decimal('1000.00'),
            'selling_price': Decimal('1200.00'),
            'user': self.user,
            'officer': self.user,
            'category': self.category,
            'program': self.program,
            'office': self.office,
            'supplier': self.supplier,
            'unit': self.unit,
            'location': self.location,
            'purchase_date': timezone.now().date(),
            'tender_eligibility': 'NOT_ELIGIBLE',
            'tender_status': 'NOT_ON_TENDER',
            'asset_status': 'ACTIVE',
            'useful_life_years': 5,
            'salvage_value': Decimal('100.00'),
            'depreciation_method': 'STRAIGHT_LINE',
            'inventory_valuation_method': 'FIFO'
        }

    def test_create_inventory_item(self):
        """Test creating an InventoryItem with valid data."""
        item = InventoryItem.objects.create(**self.item_data)
        self.assertEqual(item.name, 'Test Item')
        self.assertEqual(item.quantity, 10)
        self.assertEqual(item.cost_price, Decimal('1000.00'))
        self.assertEqual(item.user, self.user)
        self.assertEqual(item.officer, self.user)
        self.assertTrue(item.sku.startswith('EQUIP-HQ-'))
        self.assertEqual(item.barcode, item.sku)
        self.assertEqual(item.selling_price, Decimal('1000.00'))  # Matches cost_price initially

    def test_sku_generation(self):
        """Test automatic SKU generation."""
        item = InventoryItem(**self.item_data)
        item.save()
        year = timezone.now().date().year
        self.assertTrue(item.sku.startswith(f'EQUIP-HQ-{year}-'))
        self.assertEqual(len(item.sku.split('-')[-1]), 3)  # Auto-increment part is 3 digits

    def test_invalid_officer_id(self):
        """Test that an invalid officer_id raises a ValidationError."""
        self.item_data['officer_id'] = 9999  # Non-existent user ID
        item = InventoryItem(**self.item_data)
        with self.assertRaises(ValidationError):
            item.clean()

    def test_vehicle_field_validation(self):
        """Test validation for vehicle-related fields."""
        self.item_data['category'] = self.vehicle_category
        self.item_data['vehicle_registration'] = 'ABC123'
        self.item_data['registration_expiry_date'] = timezone.now().date()
        item = InventoryItem(**self.item_data)
        item.clean()  # Should pass with valid vehicle fields

        # Missing vehicle registration
        self.item_data['vehicle_registration'] = ''
        item = InventoryItem(**self.item_data)
        with self.assertRaises(ValidationError) as cm:
            item.clean()
        self.assertIn('vehicle_registration', cm.exception.message_dict)

        # Non-vehicle category with vehicle fields
        self.item_data['category'] = self.category
        self.item_data['vehicle_registration'] = 'ABC123'
        item = InventoryItem(**self.item_data)
        with self.assertRaises(ValidationError) as cm:
            item.clean()
        self.assertIn('vehicle_registration', cm.exception.message_dict)

    def test_clean_tender_fields(self):
        """Test that tender fields are reset when not eligible."""
        item = InventoryItem.objects.create(
            **self.item_data,
            tender_status='ON_TENDER',
            tender_reserve_price=Decimal('1000.00'),
            tender=self.tender
        )
        item.tender_eligibility = 'NOT_ELIGIBLE'
        item.clean_tender_fields()
        item.save()
        self.assertEqual(item.tender_status, 'NOT_ON_TENDER')
        self.assertIsNone(item.tender)
        self.assertIsNone(item.tender_reserve_price)
        self.assertIsNone(item.tender_proposal_date)

    def test_calculate_cost_price_fifo(self):
        """Test cost price calculation with FIFO valuation."""
        item = InventoryItem.objects.create(**self.item_data)
        InventoryTransaction.objects.create(
            item=item,
            transaction_type='PURCHASE',
            quantity=5,
            unit_cost=Decimal('800.00'),
            user=self.user
        )
        InventoryTransaction.objects.create(
            item=item,
            transaction_type='PURCHASE',
            quantity=5,
            unit_cost=Decimal('1200.00'),
            user=self.user
        )
        cost_price = item.calculate_cost_price()
        self.assertEqual(cost_price, Decimal('1000.00'))  # (5*800 + 5*1200)/10

    def test_calculate_depreciated_value_straight_line(self):
        """Test straight-line depreciation calculation."""
        item = InventoryItem.objects.create(**self.item_data)
        dep_info = item.calculate_depreciated_value(
            as_of_date=timezone.now().date() + datetime.timedelta(days=365.25)
        )
        expected_annual_dep = (Decimal('1000.00') - Decimal('100.00')) / 5
        expected_dep_value = Decimal('1000.00') - expected_annual_dep
        self.assertAlmostEqual(dep_info['depreciated_value'], expected_dep_value, places=2)
        self.assertAlmostEqual(dep_info['accumulated_depreciation'], expected_annual_dep, places=2)
        self.assertFalse(dep_info['is_fully_depreciated'])

    def test_calculate_depreciated_value_declining_balance(self):
        """Test declining balance depreciation calculation."""
        self.item_data['depreciation_method'] = 'DECLINING_BALANCE'
        self.item_data['depreciation_rate'] = Decimal('20.00')
        item = InventoryItem.objects.create(**self.item_data)
        dep_info = item.calculate_depreciated_value(
            as_of_date=timezone.now().date() + datetime.timedelta(days=365.25)
        )
        expected_value = Decimal('1000.00') * (Decimal('1') - Decimal('0.20')) ** 1
        self.assertAlmostEqual(dep_info['depreciated_value'], max(expected_value, Decimal('100.00')), places=2)
        self.assertAlmostEqual(dep_info['accumulated_depreciation'], Decimal('1000.00') - max(expected_value, Decimal('100.00')), places=2)

    def test_depreciation_fully_depreciated(self):
        """Test depreciation when asset is fully depreciated."""
        self.item_data['purchase_date'] = timezone.now().date() - datetime.timedelta(days=365.25 * 6)
        item = InventoryItem.objects.create(**self.item_data)
        dep_info = item.calculate_depreciated_value()
        self.assertEqual(dep_info['depreciated_value'], Decimal('100.00'))
        self.assertEqual(dep_info['accumulated_depreciation'], Decimal('900.00'))
        self.assertTrue(dep_info['is_fully_depreciated'])

    def test_calculate_annual_depreciation(self):
        """Test annual depreciation calculation."""
        item = InventoryItem.objects.create(**self.item_data)
        annual_dep = item.calculate_annual_depreciation(year=timezone.now().date().year)
        expected_annual_dep = (Decimal('1000.00') - Decimal('100.00')) / 5
        self.assertEqual(annual_dep['annual_depreciation'], expected_annual_dep)
        self.assertEqual(annual_dep['year'], timezone.now().date().year)
        self.assertIsNone(annual_dep['error'])

    @patch('inventory.models.qrcode')
    def test_generate_qr_code(self, mock_qrcode):
        """Test QR code generation."""
        item = InventoryItem.objects.create(**self.item_data)
        mock_qr = mock_qrcode.QRCode.return_value
        mock_qr.make_image.return_value.save.return_value = None
        item.generate_qr_code()
        self.assertTrue(mock_qrcode.QRCode.called)
        expected_url = f"{settings.BASE_URL.rstrip('/')}{reverse('inventory:item_detail', kwargs={'sku': item.sku})}"
        mock_qrcode.QRCode.assert_called_with(
            version=1,
            error_correction=mock_qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4
        )
        mock_qr.add_data.assert_called_with(expected_url)
        self.assertIsNotNone(item.qr_code)

    @patch('inventory.models.Code128')
    def test_generate_barcode(self, mock_barcode):
        """Test barcode generation."""
        item = InventoryItem.objects.create(**self.item_data)
        mock_barcode.return_value.write.return_value = None
        item.generate_barcode()
        self.assertTrue(mock_barcode.called)
        mock_barcode.assert_called_with(str(item.sku), writer=mock_barcode.writer.ImageWriter())
        self.assertIsNotNone(item.barcode_image)

    def test_propose_for_tender(self):
        """Test proposing an item for tender."""
        item = InventoryItem.objects.create(**self.item_data)
        item.propose_for_tender(reserve_price=Decimal('1100.00'), conditions="Must be sold as-is", notes="Test tender")
        self.assertEqual(item.tender_status, 'TENDER_PROPOSED')
        self.assertEqual(item.tender_eligibility, 'ELIGIBLE')
        self.assertEqual(item.tender_reserve_price, Decimal('1100.00'))
        self.assertEqual(item.tender_conditions, "Must be sold as-is")
        self.assertEqual(item.tender_notes, "Test tender")
        self.assertEqual(item.asset_status, 'TENDERED')

    def test_put_on_tender(self):
        """Test putting an item on tender."""
        item = InventoryItem.objects.create(**self.item_data)
        item.put_on_tender(
            tender=self.tender,
            reserve_price=Decimal('1100.00'),
            conditions="Must be sold as-is",
            notes="Test tender"
        )
        self.assertEqual(item.tender_status, 'ON_TENDER')
        self.assertEqual(item.tender, self.tender)
        self.assertEqual(item.pre_tender_quantity, 10)
        self.assertEqual(item.pre_tender_location, self.location)
        self.assertEqual(item.quantity, 0)
        self.assertEqual(item.asset_status, 'TENDERED')

    def test_award_tender(self):
        """Test awarding a tender."""
        item = InventoryItem.objects.create(**self.item_data)
        item.put_on_tender(tender=self.tender)
        with patch('django.core.mail.send_mail') as mock_send_mail:
            item.award_tender(
                sale_price=Decimal('1500.00'),
                buyer_info='Test Buyer',
                notes="Tender awarded"
            )
        self.assertEqual(item.tender_status, 'TENDER_SOLD')
        self.assertEqual(item.tender_sale_price, Decimal('1500.00'))
        self.assertEqual(item.tender_buyer, 'Test Buyer')
        self.assertEqual(item.quantity, 0)
        self.assertEqual(item.asset_status, 'DISPOSED')
        self.assertEqual(InventoryHistory.objects.filter(action='TENDER_SOLD').count(), 1)
        self.assertEqual(InventoryTransaction.objects.filter(transaction_type='TENDER_SALE').count(), 1)
        self.assertEqual(Notification.objects.filter(notification_type='TENDER_SOLD').count(), 1)
        self.assertTrue(mock_send_mail.called)

    def test_cancel_tender(self):
        """Test cancelling a tender."""
        item = InventoryItem.objects.create(**self.item_data)
        item.put_on_tender(tender=self.tender)
        item.cancel_tender(notes="Tender cancelled due to low bids")
        self.assertEqual(item.tender_status, 'TENDER_RETURNED')
        self.assertEqual(item.quantity, 10)
        self.assertEqual(item.location, self.location)
        self.assertIsNone(item.tender)
        self.assertEqual(item.asset_status, 'ACTIVE')

    def test_return_from_tender(self):
        """Test returning an item from tender."""
        item = InventoryItem.objects.create(**self.item_data)
        item.put_on_tender(tender=self.tender)
        item.return_from_tender(notes="Returned due to no bids")
        self.assertEqual(item.tender_status, 'TENDER_RETURNED')
        self.assertEqual(item.quantity, 10)
        self.assertEqual(item.location, self.location)
        self.assertIsNone(item.tender)
        self.assertEqual(item.asset_status, 'ACTIVE')

    @patch('django.core.mail.send_mail')
    def test_mark_for_disposal(self, mock_send_mail):
        """Test marking an item for disposal."""
        item = InventoryItem.objects.create(**self.item_data)
        item.mark_for_disposal(reason='OBSOLETE', notes="No longer needed", user=self.user)
        self.assertEqual(item.asset_status, 'MARKED_FOR_DISPOSAL')
        self.assertEqual(item.disposal_reason, 'OBSOLETE')
        self.assertEqual(item.disposal_notes, "No longer needed")
        self.assertEqual(InventoryHistory.objects.filter(action='MARKED_FOR_DISPOSAL').count(), 1)
        self.assertEqual(Notification.objects.filter(notification_type='ASSET_MARKED_FOR_DISPOSAL').count(), 1)
        self.assertTrue(mock_send_mail.called)

    @patch('django.core.mail.send_mail')
    def test_dispose_asset(self, mock_send_mail):
        """Test disposing an asset."""
        item = InventoryItem.objects.create(**self.item_data)
        item.mark_for_disposal(reason='OBSOLETE', user=self.user)
        item.dispose_asset(notes="Asset disposed", user=self.user)
        self.assertEqual(item.asset_status, 'DISPOSED')
        self.assertEqual(item.quantity, 0)
        self.assertIsNone(item.officer)
        self.assertEqual(InventoryHistory.objects.filter(action='DISPOSAL').count(), 1)
        self.assertEqual(InventoryTransaction.objects.filter(transaction_type='DISPOSAL').count(), 1)
        self.assertEqual(Notification.objects.filter(notification_type='ASSET_DISPOSED').count(), 1)
        self.assertTrue(mock_send_mail.called)

    def test_dispose_asset_invalid_status(self):
        """Test disposing an asset without marking it for disposal raises an error."""
        item = InventoryItem.objects.create(**self.item_data)
        with self.assertRaises(ValueError):
            item.dispose_asset(notes="Direct disposal", user=self.user)

    def test_schedule_maintenance(self):
        """Test scheduling maintenance for a vehicle."""
        self.item_data['category'] = self.vehicle_category
        self.item_data['vehicle_registration'] = 'ABC123'
        self.item_data['registration_expiry_date'] = timezone.now().date()
        item = InventoryItem.objects.create(**self.item_data)
        maintenance = item.schedule_maintenance(
            maintenance_type='OIL_CHANGE',
            cadence='monthly',
            service_provider='Test Garage',
            description='Oil change service',
            cost=Decimal('200.00')
        )
        self.assertEqual(maintenance.maintenance_type, 'OIL_CHANGE')
        self.assertEqual(maintenance.cadence, 'monthly')
        self.assertEqual(maintenance.service_provider, 'Test Garage')
        self.assertEqual(maintenance.cost, Decimal('200.00'))
        self.assertTrue(maintenance.is_scheduled)
        self.assertEqual(InventoryHistory.objects.filter(action='MAINTENANCE').count(), 1)

    def test_schedule_maintenance_non_vehicle(self):
        """Test scheduling maintenance for a non-vehicle raises an error."""
        item = InventoryItem.objects.create(**self.item_data)
        with self.assertRaises(ValueError):
            item.schedule_maintenance(maintenance_type='OIL_CHANGE', cadence='monthly')

    def test_get_upcoming_maintenance(self):
        """Test retrieving upcoming maintenance records."""
        self.item_data['category'] = self.vehicle_category
        item = InventoryItem.objects.create(**self.item_data)
        VehicleMaintenance.objects.create(
            item=item,
            maintenance_type='OIL_CHANGE',
            service_date=timezone.now().date(),
            is_scheduled=True,
            cadence='monthly',
            next_service_date=timezone.now().date() + datetime.timedelta(days=30),
            user=self.user
        )
        upcoming = item.get_upcoming_maintenance()
        self.assertEqual(upcoming.count(), 1)
        self.assertEqual(upcoming[0].maintenance_type, 'OIL_CHANGE')

    def test_generate_depreciation_report(self):
        """Test generating a depreciation report."""
        item = InventoryItem.objects.create(**self.item_data)
        report = InventoryItem.generate_depreciation_report(self.user)
        self.assertEqual(len(report['report']), 1)
        self.assertEqual(report['report'][0]['sku'], item.sku)
        self.assertEqual(report['total_cost_price'], Decimal('1000.00'))
        self.assertEqual(report['total_depreciated_value'], Decimal('1000.00'))
        self.assertEqual(report['total_accumulated_depreciation'], Decimal('0.00'))

    def test_generate_inventory_summary_report(self):
        """Test generating an inventory summary report."""
        item = InventoryItem.objects.create(**self.item_data)
        report = InventoryItem.generate_inventory_summary_report(self.user)
        self.assertEqual(report['total_items'], 1)
        self.assertEqual(report['total_quantity'], 10)
        self.assertEqual(report['total_cost_value'], Decimal('1000.00'))
        self.assertEqual(report['by_category'][0]['item_count'], 1)

    def test_generate_low_stock_report(self):
        """Test generating a low stock report."""
        self.item_data['quantity'] = 3
        item = InventoryItem.objects.create(**self.item_data)
        report = InventoryItem.generate_low_stock_report(self.user)
        self.assertEqual(len(report), 1)
        self.assertEqual(report[0]['sku'], item.sku)
        self.assertEqual(report[0]['quantity'], 3)
        self.assertEqual(report[0]['reorder_level'], 5)

    def test_generate_tender_status_report(self):
        """Test generating a tender status report."""
        self.item_data['tender_status'] = 'ON_TENDER'
        self.item_data['tender'] = self.tender
        item = InventoryItem.objects.create(**self.item_data)
        report = InventoryItem.generate_tender_status_report(self.user)
        self.assertEqual(len(report), 1)
        self.assertEqual(report[0]['sku'], item.sku)
        self.assertEqual(report[0]['tender_number'], 'TENDER-001')

    def test_generate_valuation_report(self):
        """Test generating a valuation report."""
        item = InventoryItem.objects.create(**self.item_data)
        report = InventoryItem.generate_valuation_report(self.user)
        self.assertEqual(len(report['by_valuation_method']), 1)
        self.assertEqual(report['by_valuation_method'][0]['inventory_valuation_method'], 'FIFO')
        self.assertEqual(report['by_valuation_method'][0]['item_count'], 1)

    def test_generate_maintenance_report(self):
        """Test generating a maintenance report."""
        self.item_data['category'] = self.vehicle_category
        self.item_data['vehicle_registration'] = 'ABC123'
        item = InventoryItem.objects.create(**self.item_data)
        VehicleMaintenance.objects.create(
            item=item,
            maintenance_type='OIL_CHANGE',
            service_date=timezone.now().date(),
            user=self.user
        )
        report = InventoryItem.generate_maintenance_report(self.user)
        self.assertEqual(len(report), 1)
        self.assertEqual(report[0]['sku'], item.sku)
        self.assertEqual(len(report[0]['maintenance_history']), 1)

    def test_generate_officer_asset_checklist(self):
        """Test generating an officer asset checklist."""
        item = InventoryItem.objects.create(**self.item_data)
        report = InventoryItem.generate_officer_asset_checklist(self.user)
        self.assertEqual(len(report), 1)
        self.assertEqual(report[0]['sku'], item.sku)
        self.assertEqual(report[0]['asset_status'], 'Active')

    def test_needs_reorder(self):
        """Test the needs_reorder property."""
        self.item_data['quantity'] = 3
        item = InventoryItem.objects.create(**self.item_data)
        self.assertTrue(item.needs_reorder)
        item.quantity = 10
        item.save()
        self.assertFalse(item.needs_reorder)

    def test_needs_maintenance(self):
        """Test the needs_maintenance property."""
        self.item_data['category'] = self.vehicle_category
        item = InventoryItem.objects.create(**self.item_data)
        VehicleMaintenance.objects.create(
            item=item,
            maintenance_type='OIL_CHANGE',
            service_date=timezone.now().date(),
            is_scheduled=True,
            cadence='monthly',
            next_service_date=timezone.now().date() - datetime.timedelta(days=1),
            user=self.user
        )
        self.assertTrue(item.needs_maintenance)
        item.maintenance_records.all().delete()
        self.assertFalse(item.needs_maintenance)

    def test_registration_due_soon(self):
        """Test the registration_due_soon property."""
        self.item_data['category'] = self.vehicle_category
        self.item_data['vehicle_registration'] = 'ABC123'
        self.item_data['registration_expiry_date'] = timezone.now().date() + datetime.timedelta(days=15)
        item = InventoryItem.objects.create(**self.item_data)
        self.assertTrue(item.registration_due_soon)
        item.registration_expiry_date = timezone.now().date() + datetime.timedelta(days=60)
        item.save()
        self.assertFalse(item.registration_due_soon)

    def test_tender_profit_loss(self):
        """Test the tender_profit_loss property."""
        self.item_data['tender_status'] = 'TENDER_SOLD'
        self.item_data['tender_sale_price'] = Decimal('1500.00')
        item = InventoryItem.objects.create(**self.item_data)
        self.assertEqual(item.tender_profit_loss, Decimal('500.00'))  # 1500 - 1000
        self.assertEqual(item.tender_profit_loss_percentage, Decimal('50.00'))  # (500/1000)*100