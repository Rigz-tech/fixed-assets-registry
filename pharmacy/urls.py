from django.contrib.auth import views as auth_views
from django.urls import include, path

from . import views
from .views import (
    AppointmentCreateView,
    AppointmentDeleteView,
    AppointmentDetailView,
    AppointmentListView,
    AppointmentStatusUpdateView,
    AppointmentUpdateView,
    DiagnosisCreateView,
    DiagnosisDeleteView,
    DiagnosisDetailView,
    DiagnosisListView,
    DiagnosisUpdateView,
    Index,
    MedicalConsumptionCreateView,
    MedicalConsumptionDeleteView,
    MedicalConsumptionDetailView,
    MedicalConsumptionListView,
    MedicalConsumptionUpdateView,
    PrescriptionCreateView,
    PrescriptionDispenseView,
    drug_list_partial,
)

app_name = 'pharmacy'

urlpatterns = [
    # Dashboard and Authentication
    path('', Index.as_view(), name='home'),
    # path('dashboard/', views.PharmacyDashboard.as_view(), name='dashboard'),

    
    # Patient URLs
    path('patient/', views.PatientProfileListView.as_view(), name='patient_list'),
    path('patient/create/', views.PatientProfileCreateView.as_view(), name='patient_create'),
    path('patient/<int:pk>/', views.PatientProfileDetailView.as_view(), name='patient_detail'),
    path('patient/<int:pk>/update/', views.PatientProfileUpdateView.as_view(), name='patient_update'),
    path('patient/<int:pk>/delete/', views.PatientProfileDeleteView.as_view(), name='patient_delete'),
    
    # Staff URLs
    path('staff/create/', views.StaffCreateView.as_view(), name='staff_create'),
    path('staff/create/<str:staff_type>/', views.StaffCreateView.as_view(), name='staff_create_with_type'),
    path('staff/list/', views.StaffListView.as_view(), name='staff_list'),
    path('staff/<int:pk>/', views.StaffDetailView.as_view(), name='staff_detail'),
    path('staff/<int:pk>/update/', views.StaffUpdateView.as_view(), name='staff_update'),
    path('staff/<int:pk>/delete/', views.StaffDeleteView.as_view(), name='staff_delete'),
    
    # Filter staff by type
    path('filter-staff/', views.filter_staff_by_type.as_view(), name='filter_staff_by_type'),
    
    # Specialization URLs
    path('specialization/create/', views.SpecializationCreateView.as_view(), name='specialization_create'),
    path('specialization/list/', views.SpecializationListView.as_view(), name='specialization_list'),
    
    # InventoryReport URLs
    path('inventory_report/create/', views.InventoryReportCreateView.as_view(), name='inventory_report_create'),
    path('inventory_report/list/', views.InventoryReportListView.as_view(), name='inventory_report_list'),
    
    # PrescriptionReport URLs
    path('prescription_report/create/', views.PrescriptionReportCreateView.as_view(), name='prescription_report_create'),
    path('prescription_report/list/', views.PrescriptionReportListView.as_view(), name='prescription_report_list'),
    
    # DispensationReport URLs
    path('dispensation_report/create/', views.DispensationReportCreateView.as_view(), name='dispensation_report_create'),
    path('dispensation_report/list/', views.DispensationListView.as_view(), name='dispensation_report_list'),

    # Drug URLs
    path('drugs/list/', views.DrugListView.as_view(), name='drug_list'),
    path('drugs/partial/', drug_list_partial, name='drug_list_partial'),
    path('drugs/create/', views.DrugCreateView.as_view(), name='drug_create'),
    path('drugs/<int:pk>/', views.DrugDetailView.as_view(), name='drug_detail'),
    path('drugs/<int:pk>/update/', views.DrugUpdateView.as_view(), name='drug_update'),
    path('drugs/<int:pk>/delete/', views.DrugDeleteView.as_view(), name='drug_delete'),

    # DrugBatch URLs
    path('drugbatch/list/', views.DrugBatchListView.as_view(), name='drugbatch_list'),
    path('drugbatch/create/', views.DrugBatchCreateView.as_view(), name='drugbatch_create'),
    path('drugbatch/<int:pk>/', views.DrugBatchDetailView.as_view(), name='drugbatch_detail'),
    path('drugbatch/<int:pk>/update/', views.DrugBatchUpdateView.as_view(), name='drugbatch_update'),
    path('drugbatch/<int:pk>/delete/', views.DrugBatchDeleteView.as_view(), name='drugbatch_delete'),

    # Prescription URLs
    path('prescriptions/list/', views.PrescriptionListView.as_view(), name='prescription_list'),
    
    # Regular prescription creation
    path('prescriptions/create/', PrescriptionCreateView.as_view(), name='prescription_create'),
    
    # Prescription creation from appointment
    path('appointments/', AppointmentListView.as_view(), name='appointment_list'),
    path('appointments/create/', AppointmentCreateView.as_view(), name='appointment_create'),
    path('appointments/<int:pk>/', AppointmentDetailView.as_view(), name='appointment_detail'),
    path('appointments/<int:pk>/update/', AppointmentUpdateView.as_view(), name='appointment_update'),
    path('appointments/<int:pk>/update-status/', AppointmentStatusUpdateView.as_view(), name='appointment_update_status'),
    path('appointments/<int:pk>/delete/', AppointmentDeleteView.as_view(), name='appointment_delete'),
    
    path('prescriptions/<int:pk>/', views.PrescriptionDetailView.as_view(), name='prescription_detail'),
    path('prescriptions/<int:pk>/update/', views.PrescriptionUpdateView.as_view(), name='prescription_update'),
    path('prescriptions/<int:pk>/delete/', views.PrescriptionDeleteView.as_view(), name='prescription_delete'),
    
    path('prescriptions/create/<int:appointment_pk>/', views.PrescriptionCreateView.as_view(), name='prescription_create_for_appointment'),

    # Dispensation URLs
    path('dispensations/list/', views.DispensationListView.as_view(), name='dispensation_list'),
    path('dispensations/create/', views.DispensationCreateView.as_view(), name='dispensation_create'),
    path('dispensations/<int:pk>/', views.DispensationDetailView.as_view(), name='dispensation_detail'),
    path('dispensations/<int:pk>/update/', views.DispensationUpdateView.as_view(), name='dispensation_update'),
    path('dispensations/<int:pk>/delete/', views.DispensationDeleteView.as_view(), name='dispensation_delete'),
    
    path('prescriptions/<int:pk>/dispense/', PrescriptionDispenseView.as_view(), name='prescription_dispense'),
    
    path('prescriptions/<int:pk>/dispense/', views.prescription_dispense, name='prescription_dispense'),

    # StockAlert URLs
    path('alerts/list/', views.StockAlertListView.as_view(), name='stockalert_list'),

    # Report URLs
    path('reports/inventory/', views.InventoryReportView.as_view(), name='inventory_report'),
    path('reports/prescriptions/', views.PrescriptionReportView.as_view(), name='prescription_report'),
    path('reports/dispensations/', views.DispensationReportView.as_view(), name='dispensation_report'),
    
    # Supplier URLs
    path('supplier/list/', views.SupplierListView.as_view(), name='supplier_list'),
    path('supplier/create/', views.SupplierCreateView.as_view(), name='supplier_create'),
    path('supplier/<int:pk>/', views.SupplierDetailView.as_view(), name='supplier_detail'),
    path('supplier/<int:pk>/update/', views.SupplierUpdateView.as_view(), name='supplier_update'),
    path('supplier/<int:pk>/delete/', views.SupplierDeleteView.as_view(), name='supplier_delete'),

    # Special Views
    path('expired-drugs/', views.ExpiredDrugsView.as_view(), name='expired_drugs'),
    path('low-stock/', views.LowStockView.as_view(), name='low_stock'),
    
    # Diagnosis URLs
    path('diagnoses/', DiagnosisListView.as_view(), name='diagnosis_list'),
    path('diagnoses/add/', DiagnosisCreateView.as_view(), name='diagnosis_create'),
    path('diagnoses/<int:pk>/', DiagnosisDetailView.as_view(), name='diagnosis_detail'),
    path('diagnoses/<int:pk>/edit/', DiagnosisUpdateView.as_view(), name='diagnosis_update'),
    path('diagnoses/<int:pk>/delete/', DiagnosisDeleteView.as_view(), name='diagnosis_delete'),
    
    # Medical Consumption URLs
    path('medical-consumptions/', MedicalConsumptionListView.as_view(), name='medical_consumption_list'),
    path('medical-consumptions/add/', MedicalConsumptionCreateView.as_view(), name='medical_consumption_create'),
    path('medical-consumptions/<int:pk>/', MedicalConsumptionDetailView.as_view(), name='medical_consumption_detail'),
    path('medical-consumptions/<int:pk>/edit/', MedicalConsumptionUpdateView.as_view(), name='medical_consumption_update'),
    path('medical-consumptions/<int:pk>/delete/', MedicalConsumptionDeleteView.as_view(), name='medical_consumption_delete'),
    
]
