from accounts.models import CustomUser
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from pharmacy.models import (
    Drug,
    DrugBatch,
    PatientProfile,
    Prescription,
    PrescriptionItem,
    StaffProfile,
)


class PrescriptionItemAPITests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        # Create test users
        cls.doctor_user = CustomUser.objects.create_user(
            username='doctor',
            password='testpass',
            first_name='John',
            last_name='Doe'
        )
        cls.patient_user = CustomUser.objects.create_user(
            username='patient',
            password='testpass',
            first_name='Jane',
            last_name='Smith'
        )
        cls.pharmacist_user = CustomUser.objects.create_user(
            username='pharmacist',
            password='testpass',
            first_name='Mike',
            last_name='Johnson'
        )
        
        # Create profiles
        cls.doctor = StaffProfile.objects.create(
            user=cls.doctor_user,
            staff_type='DOCTOR',
            license_number='DOC123',
            hire_date='2020-01-01'
        )
        cls.patient = PatientProfile.objects.create(
            user=cls.patient_user,
            medical_record_number='MRN123',
            registration_number='REG123'
        )
        cls.pharmacist = StaffProfile.objects.create(
            user=cls.pharmacist_user,
            staff_type='PHARMACIST',
            license_number='PHARM123',
            hire_date='2020-01-01'
        )
        
        # Create test drug
        cls.drug = Drug.objects.create(
            name='Test Drug',
            brand_name='Test Brand',
            form='TAB',
            description='Test description',
            price=10.99,
            expiry_date='2025-12-31',
            manufacturer='Test Manufacturer',
            stock=100
        )
        
        # Create prescription
        cls.prescription = Prescription.objects.create(
            patient=cls.patient,
            prescriber=cls.doctor,
            diagnosis='Test diagnosis'
        )

    def setUp(self):
        self.client.force_authenticate(user=self.doctor_user)

    def test_create_prescription_item(self):
        url = reverse('prescriptionitem-list')
        data = {
            'prescription': self.prescription.id,
            'drug': self.drug.id,
            'dosage': '500mg',
            'frequency': 'bd',
            'duration_days': 7,
            'instructions': 'Take with food'
        }
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(PrescriptionItem.objects.count(), 1)
        
        item = PrescriptionItem.objects.first()
        self.assertEqual(item.dosage, '500mg')
        self.assertEqual(item.frequency, 'bd')
        self.assertFalse(item.is_dispensed)

    def test_dispense_prescription_item(self):
        # Create a prescription item first
        item = PrescriptionItem.objects.create(
            prescription=self.prescription,
            drug=self.drug,
            dosage='500mg',
            frequency='bd',
            duration_days=7
        )
        
        # Create a drug batch
        batch = DrugBatch.objects.create(
            drug=self.drug,
            batch_number='BATCH123',
            supplier=None,
            manufacturing_date='2023-01-01',
            expiration_date='2025-12-31',
            unit_price=5.99,
            initial_quantity=100,
            remaining_quantity=100
        )
        
        # Authenticate as pharmacist
        self.client.force_authenticate(user=self.pharmacist_user)
        
        url = reverse('prescriptionitem-dispense', kwargs={'pk': item.id})
        data = {
            'batch_id': batch.id,
            'quantity': 30,
            'notes': 'Dispensed to patient'
        }
        response = self.client.post(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        item.refresh_from_db()
        self.assertTrue(item.is_dispensed)
        self.assertEqual(item.dispensations.count(), 1)
        
        batch.refresh_from_db()
        self.assertEqual(batch.remaining_quantity, 70)

    def test_pending_items_endpoint(self):
        # Create some prescription items
        PrescriptionItem.objects.create(
            prescription=self.prescription,
            drug=self.drug,
            dosage='500mg',
            frequency='bd',
            duration_days=7,
            is_dispensed=False
        )
        PrescriptionItem.objects.create(
            prescription=self.prescription,
            drug=self.drug,
            dosage='250mg',
            frequency='tds',
            duration_days=14,
            is_dispensed=True
        )
        
        url = reverse('prescriptionitem-pending')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)  # Only one pending item
        self.assertEqual(response.data[0]['dosage'], '500mg')