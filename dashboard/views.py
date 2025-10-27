import io
import logging
from datetime import timedelta

from asgiref.sync import async_to_sync
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.db import models
from django.db.models import (
    Case,
    Count,
    ExpressionWrapper,
    F,
    IntegerField,
    Q,
    Sum,
    Value,
    When,
)
from django.db.models.functions import (
    Concat,
    ExtractWeekDay,
    ExtractYear,
    TruncDate,
    TruncDay,
    TruncMonth,
    TruncWeek,
)
from django.http import HttpResponse
from django.shortcuts import render
from django.template.loader import render_to_string
from django.utils import timezone
from django.views import View
from xhtml2pdf import pisa

from contract.models import CustomUser
from locations.models import District, LLGWard, Province, Village
from pharmacy.models import (
    Appointment,
    Diagnosis,
    Dispensation,
    Drug,
    DrugBatch,
    MedicalConsumption,
    PatientProfile,
    Prescription,
    StaffProfile,
    StockAlert,
)

logger = logging.getLogger(__name__)

class PharmacyDashboardView(LoginRequiredMixin, PermissionRequiredMixin, View):
    """
    Comprehensive pharmacy dashboard with updated model relationships
    """
    permission_required = 'pharmacy.view_dashboard'
    template_name = 'dashboard/pharmacy_dashboard.html'
    
    def get(self, request, *args, **kwargs):
        context = self.get_dashboard_context()
        return render(request, self.template_name, context)
    
    def get_dashboard_context(self):
        today = timezone.now().date()
        thirty_days_ago = today - timedelta(days=30)
        
        # 1. Prescription Analytics
        prescriptions = self.get_prescription_analytics(today, thirty_days_ago)
        
        # 2. Inventory Analytics
        inventory = self.get_inventory_analytics()
        
        # 3. Patient Analytics
        patients = self.get_patient_analytics(today, thirty_days_ago)
        
        # 4. Financial Analytics
        financials = self.get_financial_analytics(today, thirty_days_ago)
        
        # 5. Staff Performance
        staff_performance = self.get_staff_performance(today, thirty_days_ago)
        
        # 6. Alerts
        expiry_alerts = self.get_expiry_alerts()
        stock_alerts = self.get_stock_alerts()
        
        # 7. User Analytics
        users = CustomUser.objects.all()
        total_users = users.count()
        staffs = StaffProfile.objects.all()
        total_staffs = staffs.count()
        
        # 8. Location Analytics
        locations = self.get_location_analytics()
        
        # 9. Diagnosis Analytics
        diagnosis_stats = self.get_diagnosis_analytics(today, thirty_days_ago)
        
        # 10. Medical Consumption Analytics
        consumption_stats = self.get_consumption_analytics(today, thirty_days_ago)
        
        context = {
            'today': today,
            'thirty_days_ago': thirty_days_ago,
            'current_date': timezone.now(),
            
            # Prescription data
            'prescription_labels': [p['day'].strftime("%b %d") for p in prescriptions['daily_prescriptions']],
            'prescription_data': [p['count'] for p in prescriptions['daily_prescriptions']],
            'total_prescriptions': prescriptions['total_prescriptions'],
            'monthly_prescriptions': prescriptions['monthly_prescriptions'],
            'dispensed_prescriptions': prescriptions['dispensed_prescriptions'],
            'pending_prescriptions': prescriptions['pending_prescriptions'],
            'top_drugs': prescriptions['top_drugs'],
            
            # Patient data
            'age_group_labels': [a['age_group'] for a in patients['age_groups']],
            'age_group_data': [a['count'] for a in patients['age_groups']],
            'total_patients': patients['total_patients'],
            'new_patients': patients['new_patients'],
            
            # Inventory data
            'inventory_status_labels': [i['status'] for i in inventory['inventory_status']],
            'inventory_status_data': [i['count'] for i in inventory['inventory_status']],
            'total_drugs': inventory['total_drugs'],
            'total_inventory_value': inventory['total_value'],
            
            # Financial data
            'revenue_labels': [r['day'].strftime("%b %d") for r in financials['daily_revenue']],
            'revenue_data': [float(r['total']) for r in financials['daily_revenue']],
            'total_revenue': float(financials['total_revenue']),
            'monthly_revenue': [float(r['total']) for r in financials['monthly_revenue']],
            
            # Staff data
            'top_staff': staff_performance['top_staff'],
            
            # Alerts
            'expiry_alerts': expiry_alerts,
            'stock_alerts': stock_alerts,
            
            # User data
            'users': users,
            'total_users': total_users,
            'staffs': staffs,
            'total_staffs': total_staffs,
            
            # Location data
            'provinces_labels': [p['name'] for p in locations['provinces']],
            'provinces_data': [p['district_count'] for p in locations['provinces']],
            'districts_labels': [d['name'] for d in locations['districts']],
            'districts_data': [d['llgward_count'] for d in locations['districts']],
            'llgwards_labels': [l['name'] for l in locations['llg_wards']],
            'llgwards_data': [l['village_count'] for l in locations['llg_wards']],
            'total_provinces': locations['total_provinces'],
            'total_districts': locations['total_districts'],
            'total_llgwards': locations['total_llgwards'],
            'total_villages': locations['total_villages'],
            
            # Diagnosis data (NEW)
            'diagnosis_labels': [d['code'] for d in diagnosis_stats['diagnosis_by_code']],
            'diagnosis_data': [d['count'] for d in diagnosis_stats['diagnosis_by_code']],
            'top_diagnoses': diagnosis_stats['top_diagnoses'],
            'total_diagnoses': diagnosis_stats['total_diagnoses'],
            
            # Consumption data (NEW)
            'consumption_labels': [c['day'].strftime("%b %d") for c in consumption_stats['daily_consumption']],
            'consumption_data': [c['count'] for c in consumption_stats['daily_consumption']],
            'consumption_by_type': consumption_stats['consumption_by_type'],
            'total_consumptions': consumption_stats['total_consumptions'],
        }
        return context
    
    # NEW: Diagnosis analytics method
    def get_diagnosis_analytics(self, today, thirty_days_ago):
        # Diagnosis by ICD code
        diagnosis_by_code = (
            Diagnosis.objects
            .values('code')
            .annotate(count=Count('id'))
            .order_by('-count')
        )
        
        # Top diagnoses
        top_diagnoses = (
            Diagnosis.objects
            .annotate(
                consumption_count=Count('consumptions'),
            )
            .order_by('-consumption_count')[:10]
        )
        
        return {
            'diagnosis_by_code': list(diagnosis_by_code),
            'top_diagnoses': top_diagnoses,
            'total_diagnoses': Diagnosis.objects.count(),
        }
    
    # NEW: Consumption analytics method
    def get_consumption_analytics(self, today, thirty_days_ago):
        # Daily consumption
        daily_consumption = (
            MedicalConsumption.objects
            .filter(consumption_date__range=(thirty_days_ago, today))
            .annotate(day=TruncDate('consumption_date'))
            .values('day')
            .annotate(count=Count('id'))
            .order_by('day')
        )
        
        # Consumption by type
        consumption_by_type = (
            MedicalConsumption.objects
            .values('prescriber_type')
            .annotate(count=Count('id'))
            .order_by('-count')
        )
        
        # Prepare labels and data for the chart
        consumption_labels = [item['prescriber_type'] for item in consumption_by_type]
        consumption_data = [item['count'] for item in consumption_by_type]
        
        return {
            'daily_consumption': list(daily_consumption),
            'consumption_by_type': list(consumption_by_type),
            'consumption_labels': consumption_labels,
            'consumption_data': consumption_data,
            'total_consumptions': MedicalConsumption.objects.count(),
        }
    
    def get_prescription_analytics(self, today, thirty_days_ago):
        # Daily prescriptions
        daily_prescriptions = (
            Prescription.objects
            .filter(date_prescribed__date__range=(thirty_days_ago, today))
            .annotate(day=TruncDay('date_prescribed'))
            .values('day')
            .annotate(count=Count('id'))
            .order_by('day')
        )
        
        # Top prescribed drugs
        top_drugs = (
            Drug.objects
            .annotate(
                prescription_count=Count('prescriptionitem'),
                dispensation_count=Count('prescriptionitem__dispensations')
            )
            .order_by('-prescription_count')[:10]
        )
        
        # Prescription status counts
        total_prescriptions = Prescription.objects.count()
        monthly_prescriptions = Prescription.objects.filter(
            date_prescribed__date__range=(thirty_days_ago, today)).count()
        
        dispensed_prescriptions = Prescription.objects.filter(
            items__dispensations__isnull=False
        ).distinct().count()
        
        pending_prescriptions = total_prescriptions - dispensed_prescriptions
        
        return {
            'daily_prescriptions': list(daily_prescriptions),
            'top_drugs': top_drugs,
            'total_prescriptions': total_prescriptions,
            'monthly_prescriptions': monthly_prescriptions,
            'dispensed_prescriptions': dispensed_prescriptions,
            'pending_prescriptions': pending_prescriptions,
        }
    
    def get_inventory_analytics(self):
        # Inventory status
        inventory_status = (
            Drug.objects
            .annotate(
                status=Case(
                    When(stock__lte=F('low_stock_threshold'), then=Value('low')),
                    When(stock=0, then=Value('out')),
                    default=Value('ok'),
                    output_field=models.CharField()
                )
            )
            .values('status')
            .annotate(count=Count('id'))
            .order_by('-count')
        )
        
        # Total inventory value
        total_value = (
            Drug.objects
            .aggregate(total_value=Sum(F('stock') * F('price')))['total_value'] or 0
        )
        
        return {
            'inventory_status': list(inventory_status),
            'total_value': total_value,
            'total_drugs': Drug.objects.count(),
        }
    
    def get_patient_analytics(self, today, thirty_days_ago):
        # New patients
        new_patients = (
            PatientProfile.objects
            .filter(created_at__date__gte=thirty_days_ago)
            .count()
        )
        
        # Age groups
        age_groups = (
            PatientProfile.objects
            .annotate(
                age=ExpressionWrapper(
                    today.year - ExtractYear(F('user__date_of_birth')),
                    output_field=IntegerField()
                ),
                age_group=Case(
                    When(age__lt=18, then=Value('Under 18')),
                    When(age__gte=18, age__lt=30, then=Value('18-29')),
                    When(age__gte=30, age__lt=45, then=Value('30-44')),
                    When(age__gte=45, age__lt=60, then=Value('45-59')),
                    When(age__gte=60, then=Value('60+')),
                    output_field=models.CharField()
                )
            )
            .values('age_group')
            .annotate(count=Count('id'))
            .order_by('age_group')
        )
        
        return {
            'total_patients': PatientProfile.objects.count(),
            'new_patients': new_patients,
            'age_groups': list(age_groups),
        }
    
    def get_financial_analytics(self, today, thirty_days_ago):
        # Daily revenue
        daily_revenue = (
            Dispensation.objects
            .filter(dispensation_date__date__range=(thirty_days_ago, today))
            .annotate(
                day=TruncDay('dispensation_date'),
                revenue=ExpressionWrapper(
                    F('quantity') * F('batch__drug__price'),
                    output_field=models.DecimalField()
                )
            )
            .values('day')
            .annotate(total=Sum('revenue'))
            .order_by('day')
        )
        
        # Monthly revenue
        monthly_revenue = (
            Dispensation.objects
            .filter(dispensation_date__date__range=(thirty_days_ago, today))
            .annotate(
                month=TruncMonth('dispensation_date'),
                revenue=ExpressionWrapper(
                    F('quantity') * F('batch__drug__price'),
                    output_field=models.DecimalField()
                )
            )
            .values('month')
            .annotate(total=Sum('revenue'))
            .order_by('month')
        )
        
        total_revenue = sum(item['total'] for item in daily_revenue)
        
        return {
            'daily_revenue': list(daily_revenue),
            'monthly_revenue': list(monthly_revenue),
            'total_revenue': total_revenue,
        }
    
    def get_staff_performance(self, today, thirty_days_ago):
        # Top performing staff
        top_staff = (
            StaffProfile.objects
            .annotate(
                prescription_count=Count('prescriptions'),
                last_activity=models.Max('prescriptions__date_prescribed')
            )
            .order_by('-prescription_count')[:5]
        )
        
        return {
            'top_staff': top_staff,
        }
    
    def get_expiry_alerts(self):
        return (
            DrugBatch.objects
            .filter(
                expiration_date__gte=timezone.now().date(),
                expiration_date__lte=timezone.now().date() + timedelta(days=60)
            )
            .annotate(days_until_expiry=F('expiration_date') - timezone.now().date())
            .select_related('drug')
            .order_by('expiration_date')[:10]
        )
    
    def get_stock_alerts(self):
        return (
            StockAlert.objects
            .filter(resolved=False)
            .select_related('drug')
            .order_by('-created_at')[:10]
        )
    
    def get_location_analytics(self):
        # Province vs District
        provinces = (
            Province.objects
            .annotate(district_count=Count('districts'))
            .values('name', 'district_count')
            .order_by('-district_count')
        )
    
        # District vs LLG Wards
        districts = (
            District.objects
            .annotate(llgward_count=Count('llg_wards'))
            .values('name', 'llgward_count', 'province__name')
            .order_by('-llgward_count')[:20]  # Top 20 districts
        )
    
        # LLG Wards vs Villages
        llg_wards = (
            LLGWard.objects
            .annotate(village_count=Count('villages'))
            .values('name', 'village_count', 'district__name')
            .order_by('-village_count')[:20]  # Top 20 LLG Wards
        )
    
        return {
            'provinces': list(provinces),
            'districts': list(districts),
            'llg_wards': list(llg_wards),
            'total_provinces': Province.objects.count(),
            'total_districts': District.objects.count(),
            'total_llgwards': LLGWard.objects.count(),
            'total_villages': Village.objects.count(),
        }
        
    def generate_summary_statistics(self):
        staff_count = StaffProfile.objects.count()
        active_patient_count = PatientProfile.objects.filter(is_active=True).count()
        upcoming_appointment_count = Appointment.objects.filter(status='SCHEDULED').count()
        drug_count = Drug.objects.count()
        
        return {
            'staff_count': staff_count,
            'active_patient_count': active_patient_count,
            'upcoming_appointment_count': upcoming_appointment_count,
            'drug_count': drug_count,
        }


def send_dashboard_update():
    """
    Send update notification through WebSocket for real-time dashboard updates
    """
    try:
        # WebSocket functionality temporarily disabled due to channels version compatibility
        logger.info("Dashboard update notification sent (WebSocket disabled)")
    except Exception as e:
        logger.error(f"Error sending dashboard update: {str(e)}")


def q3_progress_report(request):
    return render(request, 'reports/q3_progress_report.html')

def download_report_pdf(request):
    html_string = render_to_string('reports/q3_progress_report.html')
    
    # Create PDF
    result = io.BytesIO()
    pdf = pisa.pisaDocument(io.BytesIO(html_string.encode("UTF-8")), result)
    
    if not pdf.err:
        response = HttpResponse(result.getvalue(), content_type='application/pdf')
        response['Content-Disposition'] = 'attachment; filename="CIC_Fixed_Assets_Registry_Q3_Progress_Report.pdf"'
        return response
    
    return HttpResponse('Error generating PDF', status=400)

