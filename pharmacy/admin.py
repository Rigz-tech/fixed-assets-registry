from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html

from .models import (
    Appointment,
    AuditTrail,
    Dispensation,
    Drug,
    DrugBatch,
    PatientProfile,
    Prescription,
    PrescriptionItem,
    Specialization,
    StaffProfile,
    StockAlert,
    Supplier,
)


@admin.register(Drug)
class DrugAdmin(admin.ModelAdmin):
    list_display = ('name', 'brand_name', 'form', 'stock', 'price')
    list_filter = ('form',)
    search_fields = ('name', 'brand_name', 'atc_code')

@admin.register(DrugBatch)
class DrugBatchAdmin(admin.ModelAdmin):
    list_display = ('drug', 'batch_number', 'expiration_date', 'remaining_quantity', 'is_expired')
    list_filter = ('is_expired', 'drug')
    readonly_fields = ('is_expired',)
    raw_id_fields = ('drug', 'supplier')

@admin.register(Prescription)
class PrescriptionAdmin(admin.ModelAdmin):
    list_display = ('id', 'patient', 'prescriber', 'date_prescribed', 'is_fully_dispensed')
    list_filter = ('date_prescribed', 'prescriber')
    raw_id_fields = ('patient', 'prescriber', 'appointment')
    search_fields = ('patient__user__first_name', 'patient__user__last_name', 'diagnosis')

@admin.register(Dispensation)
class DispensationAdmin(admin.ModelAdmin):
    list_display = ('id', 'prescription_item', 'batch', 'quantity', 'dispensed_by', 'dispensation_date')
    raw_id_fields = ('prescription_item', 'batch', 'dispensed_by')
    readonly_fields = ('dispensation_date',)

@admin.register(StaffProfile)
class StaffProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'staff_type', 'department', 'license_number', 'is_active')
    list_filter = ('staff_type', 'department', 'is_active')
    search_fields = ('user__first_name', 'user__last_name', 'license_number')

@admin.register(PatientProfile)
class PatientProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'medical_record_number', 'registration_number', 'blood_type')
    search_fields = ('user__first_name', 'user__last_name', 'medical_record_number')

@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ('name', 'contact')
    search_fields = ('name',)

@admin.register(Specialization)
class SpecializationAdmin(admin.ModelAdmin):
    list_display = ('name', 'code')
    search_fields = ('name', 'code')

@admin.register(StockAlert)
class StockAlertAdmin(admin.ModelAdmin):
    list_display = ('drug', 'threshold', 'resolved', 'created_at')
    list_filter = ('resolved',)
    raw_id_fields = ('drug',)

@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ('patient', 'doctor', 'appointment_date', 'status')
    list_filter = ('status', 'appointment_date')
    raw_id_fields = ('patient', 'doctor')

@admin.register(AuditTrail)
class AuditTrailAdmin(admin.ModelAdmin):
    list_display = ('model_name', 'record_id', 'action', 'user', 'timestamp')
    list_filter = ('action', 'model_name')
    search_fields = ('record_id', 'user__username')
    readonly_fields = ('details',)

@admin.register(PrescriptionItem)
class PrescriptionItemAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'prescription_link',
        'patient_info',
        'drug_info',
        'dosage_display',
        'frequency',
        'duration_days',
        'dispensed_status'
    )
    list_filter = (
        'is_dispensed', 
        'drug',
        'frequency',
        ('prescription__prescriber', admin.RelatedOnlyFieldListFilter),
    )
    search_fields = (
        'prescription__patient__user__first_name',
        'prescription__patient__user__last_name',
        'drug__name',
        'drug__brand_name',
        'instructions'
    )
    raw_id_fields = ('prescription', 'drug')
    list_per_page = 20
    list_select_related = (
        'prescription', 'prescription__patient__user',
        'prescription__prescriber__user', 'drug'
    )
    fieldsets = (
        (None, {
            'fields': ('prescription', 'drug')
        }),
        ('Dosage Information', {
            'fields': ('dosage', 'custom_dosage', 'frequency', 'duration_days', 'instructions')
        }),
        ('Status', {
            'fields': ('is_dispensed',)
        }),
    )

    def prescription_link(self, obj):
        url = reverse('admin:pharmacy_prescription_change', args=[obj.prescription.id])
        return format_html('<a href="{}">#{}</a>', url, obj.prescription.id)
    prescription_link.short_description = 'Prescription'
    prescription_link.admin_order_field = 'prescription__id'

    def patient_info(self, obj):
        return obj.prescription.patient.user.get_full_name()
    patient_info.short_description = 'Patient'
    patient_info.admin_order_field = 'prescription__patient__user__last_name'

    def drug_info(self, obj):
        return format_html(
            '<a href="{}">{}</a> (<small>{}</small>)',
            reverse('admin:pharmacy_drug_change', args=[obj.drug.id]),
            obj.drug.name,
            obj.drug.form
        )
    drug_info.short_description = 'Drug'
    drug_info.admin_order_field = 'drug__name'

    def dosage_display(self, obj):
        return obj.custom_dosage if obj.dosage == 'custom' else obj.get_dosage_display()
    dosage_display.short_description = 'Dosage'

    def dispensed_status(self, obj):
        if obj.is_dispensed:
            return format_html(
                '<span style="color: #28a745; font-weight: bold;">✓ Dispensed</span>'
            )
        return format_html(
            '<span style="color: #dc3545;">Pending</span>'
        )
    dispensed_status.short_description = 'Status'

    def get_readonly_fields(self, request, obj=None):
        if obj and obj.is_dispensed:
            return [f.name for f in self.model._meta.fields]  # Make all fields read-only if dispensed
        return super().get_readonly_fields(request, obj)

    def has_delete_permission(self, request, obj=None):
        if obj and obj.is_dispensed:
            return False
        return super().has_delete_permission(request, obj)