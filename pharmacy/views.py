import logging
from datetime import datetime, timedelta
from ipaddress import ip_address

try:
    from typing import override
except ImportError:
    from typing_extensions import override

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import (
    LoginRequiredMixin,
    PermissionRequiredMixin,
    UserPassesTestMixin,
)
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Avg, Count, Exists, F, OuterRef, Prefetch, Q, Sum, query
from django.http import HttpResponseForbidden, HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.html import strip_tags
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    TemplateView,
    UpdateView,
    View,
)
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from pharmacy.models import Dispensation, DrugBatch, PrescriptionItem
from pharmacy.permissions import IsPharmacist, IsPharmacistOrDoctor
from pharmacy.serializers import PrescriptionItemSerializer

from .forms import (
    AppointmentForm,
    AppointmentStatusForm,
    DiagnosisForm,
    DispensationForm,
    DrugBatchForm,
    DrugForm,
    MedicalConsumptionForm,
    # InventoryReportForm,
    PatientProfileForm,
    PrescriptionForm,
    PrescriptionItemForm,
    # PrescriptionReportForm,
    SpecializationForm,
    StaffProfileForm,
    StaffUpdateForm,
    SupplierForm,
)
from .models import (
    Appointment,
    AuditTrail,
    CustomUser,
    Diagnosis,
    Dispensation,
    # DispensationReport,
    Drug,
    DrugBatch,
    MedicalConsumption,
    # InventoryReport,
    PatientProfile,
    Prescription,
    PrescriptionItem,
    # PrescriptionReport,
    Specialization,
    StaffProfile,
    StockAlert,
    Supplier,
    Village,
    log_audit_action,
)
from .permissions import IsPharmacist, IsPharmacistOrDoctor
from .serializers import PrescriptionItemSerializer

logger = logging.getLogger(__name__)

class PharmacyBaseView(LoginRequiredMixin):
    """Base view with common pharmacy app settings"""
    app_name = "Pharmacy"
    paginate_by = 20
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context

class Index(PharmacyBaseView, TemplateView):
    template_name = 'pharmacy/index.html'


# Drug Views
class DrugListView(LoginRequiredMixin, ListView):
    model = Drug
    template_name = 'pharmacy/drug/drug_list.html'
    context_object_name = 'drugs'
    paginate_by = 12
    app_name = "Pharmacy"
    
    def get_queryset(self):
        queryset = super().get_queryset().select_related('created_by', 'updated_by')
        
        # Get all filter parameters with proper defaults
        params = {
            'search_query': self.request.GET.get('q', '').strip(),
            'atc_code': self.request.GET.get('atc_code', '').strip(),
            'form': self.request.GET.get('form', '').strip(),
            'stock_status': self.request.GET.get('stock_status', '').strip(),
            'expiry_status': self.request.GET.get('expiry_status', '').strip(),
            'expiry_date_from': self.request.GET.get('expiry_date_from', '').strip(),
            'expiry_date_to': self.request.GET.get('expiry_date_to', '').strip(),
        }
        
        # Apply filters
        if params['search_query']:
            queryset = queryset.filter(
                Q(name__icontains=params['search_query']) |
                Q(brand_name__icontains=params['search_query']) |
                Q(manufacturer__icontains=params['search_query']) |
                Q(description__icontains=params['search_query'])
            )
        
        if params['atc_code']:
            queryset = queryset.filter(atc_code__iexact=params['atc_code'])
            
        if params['form'] and params['form'] != 'all':
            queryset = queryset.filter(form=params['form'])
            
        # Stock status filter
        if params['stock_status'] == 'low':
            queryset = queryset.filter(stock__lte=F('low_stock_threshold'))
        elif params['stock_status'] == 'out':
            queryset = queryset.filter(stock=0)
            
        # Expiry status filter
        today = timezone.now().date()
        if params['expiry_status'] == 'expired':
            queryset = queryset.filter(expiry_date__lt=today)
        elif params['expiry_status'] == 'soon':
            soon_date = today + timedelta(days=30)
            queryset = queryset.filter(expiry_date__range=[today, soon_date])
        elif params['expiry_status'] == 'valid':
            queryset = queryset.filter(expiry_date__gte=today)
            
        # Expiry date range
        if params['expiry_date_from']:
            try:
                date_from = datetime.strptime(params['expiry_date_from'], '%Y-%m-%d').date()
                queryset = queryset.filter(expiry_date__gte=date_from)
            except ValueError:
                pass
                
        if params['expiry_date_to']:
            try:
                date_to = datetime.strptime(params['expiry_date_to'], '%Y-%m-%d').date()
                queryset = queryset.filter(expiry_date__lte=date_to)
            except ValueError:
                pass
            
        return queryset.order_by('name')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        context.update({
            'app_name': self.app_name,
            'model_name': 'Drugs',
            'search_query': self.request.GET.get('q', ''),
            'atc_code': self.request.GET.get('atc_code', ''),
            'selected_form': self.request.GET.get('form', ''),
            'selected_stock_status': self.request.GET.get('stock_status', ''),
            'selected_expiry_status': self.request.GET.get('expiry_status', ''),
            'expiry_date_from': self.request.GET.get('expiry_date_from', ''),
            'expiry_date_to': self.request.GET.get('expiry_date_to', ''),
            'drug_forms': Drug.DRUG_FORM_CHOICES,
        })
        
        return context
    
    def render_to_response(self, context, **response_kwargs):
        if self.request.headers.get('HX-Request'):
            self.template_name = 'pharmacy/drug/partials/drug_list_rows.html'
        return super().render_to_response(context, **response_kwargs)


class DrugCreateView(LoginRequiredMixin, CreateView):
    model = Drug
    form_class = DrugForm
    template_name = 'pharmacy/drug/drug_form.html'
    success_url = reverse_lazy('pharmacy:drug_list')
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        context['model_name'] = 'Drug'
        return context

    def form_valid(self, form):
        return super().form_valid(form)


class DrugDetailView(LoginRequiredMixin, DetailView):
    model = Drug
    template_name = 'pharmacy/drug/drug_detail.html'
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        context['batches'] = self.object.batches.filter(is_expired=False)
        return context


class DrugUpdateView(LoginRequiredMixin, UpdateView):
    model = Drug
    form_class = DrugForm
    template_name = 'pharmacy/drug/drug_form.html'
    success_url = reverse_lazy('pharmacy:drug_list')
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context


class DrugDeleteView(LoginRequiredMixin, DeleteView):
    model = Drug
    template_name = 'pharmacy/drug/drug_confirm_delete.html'
    success_url = reverse_lazy('pharmacy:drug_list')
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context


# DrugBatch Views
class DrugBatchListView(LoginRequiredMixin, ListView):
    model = DrugBatch
    template_name = 'pharmacy/drugbatch/drugbatch_list.html'
    context_object_name = 'batches'
    paginate_by = 12
    app_name = "Pharmacy"
    
    def get_queryset(self):
        queryset = super().get_queryset().select_related(
            'drug', 
            'supplier'
        )
        
        # Get all filter parameters
        params = {
            'search_query': self.request.GET.get('q', '').strip(),
            'batch_number': self.request.GET.get('batch_number', '').strip(),
            'drug': self.request.GET.get('drug', '').strip(),
            'supplier': self.request.GET.get('supplier', '').strip(),
            'expiry_status': self.request.GET.get('expiry_status', '').strip(),
            'manufacturing_date_from': self.request.GET.get('manufacturing_date_from', '').strip(),
            'manufacturing_date_to': self.request.GET.get('manufacturing_date_to', '').strip(),
            'expiry_date_from': self.request.GET.get('expiry_date_from', '').strip(),
            'expiry_date_to': self.request.GET.get('expiry_date_to', '').strip(),
            'stock_status': self.request.GET.get('stock_status', '').strip(),
        }
        
        # Apply filters
        if params['search_query']:
            queryset = queryset.filter(
                Q(batch_number__icontains=params['search_query']) |
                Q(batch_name__icontains=params['search_query']) |
                Q(drug__name__icontains=params['search_query']) |
                Q(drug__brand_name__icontains=params['search_query']) |
                Q(supplier__name__icontains=params['search_query'])
            )
        
        if params['batch_number']:
            queryset = queryset.filter(batch_number__icontains=params['batch_number'])
            
        if params['drug'] and params['drug'] != 'all':
            queryset = queryset.filter(drug_id=params['drug'])
            
        if params['supplier'] and params['supplier'] != 'all':
            queryset = queryset.filter(supplier_id=params['supplier'])
            
        # Date range filters
        if params['manufacturing_date_from']:
            try:
                date_from = datetime.strptime(params['manufacturing_date_from'], '%Y-%m-%d').date()
                queryset = queryset.filter(manufacturing_date__gte=date_from)
            except ValueError:
                pass
                
        if params['manufacturing_date_to']:
            try:
                date_to = datetime.strptime(params['manufacturing_date_to'], '%Y-%m-%d').date()
                queryset = queryset.filter(manufacturing_date__lte=date_to)
            except ValueError:
                pass
                
        if params['expiry_date_from']:
            try:
                date_from = datetime.strptime(params['expiry_date_from'], '%Y-%m-%d').date()
                queryset = queryset.filter(expiration_date__gte=date_from)
            except ValueError:
                pass
                
        if params['expiry_date_to']:
            try:
                date_to = datetime.strptime(params['expiry_date_to'], '%Y-%m-%d').date()
                queryset = queryset.filter(expiration_date__lte=date_to)
            except ValueError:
                pass
                
        # Status filters
        today = timezone.now().date()
        if params['expiry_status'] == 'expired':
            queryset = queryset.filter(expiration_date__lt=today)
        elif params['expiry_status'] == 'soon':
            soon_date = today + timedelta(days=30)
            queryset = queryset.filter(expiration_date__range=[today, soon_date])
        elif params['expiry_status'] == 'valid':
            queryset = queryset.filter(expiration_date__gte=today)
            
        if params['stock_status'] == 'low':
            queryset = queryset.filter(remaining_quantity__lte=F('initial_quantity') * 0.2)
        elif params['stock_status'] == 'out':
            queryset = queryset.filter(remaining_quantity=0)
            
        return queryset.order_by('-expiration_date')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        context.update({
            'app_name': self.app_name,
            'model_name': 'Drug Batches',
            'search_query': self.request.GET.get('q', ''),
            'batch_number': self.request.GET.get('batch_number', ''),
            'selected_drug': self.request.GET.get('drug', ''),
            'selected_supplier': self.request.GET.get('supplier', ''),
            'selected_expiry_status': self.request.GET.get('expiry_status', ''),
            'selected_stock_status': self.request.GET.get('stock_status', ''),
            'manufacturing_date_from': self.request.GET.get('manufacturing_date_from', ''),
            'manufacturing_date_to': self.request.GET.get('manufacturing_date_to', ''),
            'expiry_date_from': self.request.GET.get('expiry_date_from', ''),
            'expiry_date_to': self.request.GET.get('expiry_date_to', ''),
            'drugs': Drug.objects.all().order_by('name'),
            'suppliers': Supplier.objects.all().order_by('name'),
        })
        
        return context
    
    def render_to_response(self, context, **response_kwargs):
        if self.request.headers.get('HX-Request'):
            self.template_name = 'pharmacy/drugbatch/partials/drugbatch_list_rows.html'
        return super().render_to_response(context, **response_kwargs)


# In your views.py
def drug_list_partial(request):
    context = {
        'app_name': 'pharmacy',  # Hardcoded or get from your app config
        'model_name': 'Drugs',
        'search_query': request.GET.get('q', ''),
        'atc_code': request.GET.get('atc_code', ''),
        'selected_form': request.GET.get('form', 'all'),
        'selected_stock_status': request.GET.get('stock_status', 'all'),
        'selected_expiry_status': request.GET.get('expiry_status', 'all'),
        'expiry_date_from': request.GET.get('expiry_date_from', ''),
        'expiry_date_to': request.GET.get('expiry_date_to', ''),
        'drug_forms': Drug.FORM_CHOICES,  # Assuming you have this in your model
        'drugs': Drug.objects.all().order_by('name'),
    }
    return render(request, 'pharmacy/drug/partials/drug_list_partial.html', context)


class DrugBatchCreateView(LoginRequiredMixin, CreateView):
    model = DrugBatch
    form_class = DrugBatchForm
    template_name = 'pharmacy/drugbatch/drugbatch_form.html'
    success_url = reverse_lazy('pharmacy:drugbatch_list')
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        # kwargs['user'] = self.request.user
        return kwargs


class DrugBatchDetailView(LoginRequiredMixin, DetailView):
    model = DrugBatch
    template_name = 'pharmacy/drugbatch/drugbatch_detail.html'
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context


class DrugBatchUpdateView(LoginRequiredMixin, UpdateView):
    model = DrugBatch
    form_class = DrugBatchForm
    template_name = 'pharmacy/drugbatch/drugbatch_form.html'
    success_url = reverse_lazy('pharmacy:drugbatch_list')
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context


class DrugBatchDeleteView(LoginRequiredMixin, DeleteView):
    model = DrugBatch
    template_name = 'pharmacy/drugbatch/drugbatch_confirm_delete.html'
    success_url = reverse_lazy('pharmacy:drugbatch_list')
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context


# Prescription Views
class PrescriptionListView(LoginRequiredMixin, ListView):
    model = Prescription
    template_name = 'pharmacy/prescription/prescription_list.html'
    context_object_name = 'prescriptions'
    paginate_by = 12
    app_name = "Pharmacy"
    
    def get_queryset(self):
        queryset = super().get_queryset().select_related(
            'patient__user',
            'prescriber__user',
            'appointment'
        ).prefetch_related('items')
        
        params = {
            'search_query': self.request.GET.get('q', '').strip(),
            'patient': self.request.GET.get('patient', '').strip(),
            'prescriber': self.request.GET.get('prescriber', '').strip(),
            'date_from': self.request.GET.get('date_from', '').strip(),
            'date_to': self.request.GET.get('date_to', '').strip(),
            'status': self.request.GET.get('status', '').strip(),
        }
        
        if params['search_query']:
            queryset = queryset.filter(
                Q(patient__user__first_name__icontains=params['search_query']) |
                Q(patient__user__last_name__icontains=params['search_query']) |
                Q(prescriber__user__first_name__icontains=params['search_query']) |
                Q(prescriber__user__last_name__icontains=params['search_query']) |
                Q(diagnosis__icontains=params['search_query']) |
                Q(notes__icontains=params['search_query'])
            )
            
        if params['patient'] and params['patient'] != 'all':
            queryset = queryset.filter(patient_id=params['patient'])
            
        if params['prescriber'] and params['prescriber'] != 'all':
            queryset = queryset.filter(prescriber_id=params['prescriber'])
            
        if params['date_from']:
            try:
                date_from = datetime.strptime(params['date_from'], '%Y-%m-%d').date()
                queryset = queryset.filter(date_prescribed__date__gte=date_from)
            except ValueError:
                pass
                
        if params['date_to']:
            try:
                date_to = datetime.strptime(params['date_to'], '%Y-%m-%d').date()
                queryset = queryset.filter(date_prescribed__date__lte=date_to)
            except ValueError:
                pass
                
        if params['status'] == 'dispensed':
            # Filter for prescriptions where all items are dispensed
            queryset = queryset.annotate(
                undispensed_count=Count('items', filter=Q(items__is_dispensed=False))
            ).filter(undispensed_count=0)
        elif params['status'] == 'pending':
            # Filter for prescriptions with at least one undispensed item
            queryset = queryset.annotate(
                undispensed_count=Count('items', filter=Q(items__is_dispensed=False))
            ).filter(undispensed_count__gt=0)
            
        return queryset.order_by('-date_prescribed')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            'app_name': self.app_name,
            'model_name': 'Prescriptions',
            'search_query': self.request.GET.get('q', ''),
            'selected_patient': self.request.GET.get('patient', ''),
            'selected_prescriber': self.request.GET.get('prescriber', ''),
            'selected_status': self.request.GET.get('status', ''),
            'date_from': self.request.GET.get('date_from', ''),
            'date_to': self.request.GET.get('date_to', ''),
            'patients': PatientProfile.objects.all().order_by('user__last_name'),
            'prescribers': StaffProfile.objects.filter(
                staff_type__in=['DOCTOR', 'PHARMACIST']
            ).order_by('user__last_name'),
        })
        return context
    
    def render_to_response(self, context, **response_kwargs):
        if self.request.headers.get('HX-Request'):
            self.template_name = 'pharmacy/prescription/partials/prescription_list_rows.html'
        return super().render_to_response(context, **response_kwargs)


class PrescriptionItemListView(LoginRequiredMixin, ListView):
    model = PrescriptionItem
    template_name = 'pharmacy/prescriptionitem/prescriptionitem_list.html'
    context_object_name = 'prescription_items'
    paginate_by = 12
    app_name = "Pharmacy"
    
    def get_queryset(self):
        queryset = super().get_queryset().select_related(
            'prescription__patient__user',
            'prescription__prescriber__user',
            'drug'
        )
        
        params = {
            'search_query': self.request.GET.get('q', '').strip(),
            'prescription': self.request.GET.get('prescription', '').strip(),
            'drug': self.request.GET.get('drug', '').strip(),
            'status': self.request.GET.get('status', '').strip(),
            'date_from': self.request.GET.get('date_from', '').strip(),
            'date_to': self.request.GET.get('date_to', '').strip(),
            'dosage': self.request.GET.get('dosage', '').strip(),
        }
        
        if params['search_query']:
            queryset = queryset.filter(
                Q(prescription__patient__user__first_name__icontains=params['search_query']) |
                Q(prescription__patient__user__last_name__icontains=params['search_query']) |
                Q(prescription__prescriber__user__first_name__icontains=params['search_query']) |
                Q(prescription__prescriber__user__last_name__icontains=params['search_query']) |
                Q(drug__name__icontains=params['search_query']) |
                Q(drug__brand_name__icontains=params['search_query']) |
                Q(instructions__icontains=params['search_query'])
            )
            
        if params['prescription'] and params['prescription'] != 'all':
            queryset = queryset.filter(prescription_id=params['prescription'])
            
        if params['drug'] and params['drug'] != 'all':
            queryset = queryset.filter(drug_id=params['drug'])
            
        if params['date_from']:
            try:
                date_from = datetime.strptime(params['date_from'], '%Y-%m-%d').date()
                queryset = queryset.filter(prescription__date_prescribed__date__gte=date_from)
            except ValueError:
                pass
                
        if params['date_to']:
            try:
                date_to = datetime.strptime(params['date_to'], '%Y-%m-%d').date()
                queryset = queryset.filter(prescription__date_prescribed__date__lte=date_to)
            except ValueError:
                pass
                
        if params['status'] == 'dispensed':
            queryset = queryset.filter(is_dispensed=True)
        elif params['status'] == 'pending':
            queryset = queryset.filter(is_dispensed=False)
            
        if params['dosage'] and params['dosage'] != 'all':
            queryset = queryset.filter(dosage=params['dosage'])
            
        return queryset.order_by('-prescription__date_prescribed')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            'app_name': self.app_name,
            'model_name': 'Prescription Items',
            'search_query': self.request.GET.get('q', ''),
            'selected_prescription': self.request.GET.get('prescription', ''),
            'selected_drug': self.request.GET.get('drug', ''),
            'selected_status': self.request.GET.get('status', ''),
            'selected_dosage': self.request.GET.get('dosage', ''),
            'date_from': self.request.GET.get('date_from', ''),
            'date_to': self.request.GET.get('date_to', ''),
            'prescriptions': Prescription.objects.all().order_by('-date_prescribed'),
            'drugs': Drug.objects.all().order_by('name'),
            'dosage_choices': PrescriptionItem.DOSAGE_CHOICES,
            'frequency_choices': PrescriptionItem.FREQUENCY_CHOICES,
        })
        return context
    
    def render_to_response(self, context, **response_kwargs):
        if self.request.headers.get('HX-Request'):
            self.template_name = 'pharmacy/prescriptionitem/partials/prescriptionitem_list_rows.html'
        return super().render_to_response(context, **response_kwargs)


class PrescriptionCreateView(LoginRequiredMixin, CreateView):
    model = Prescription
    form_class = PrescriptionForm
    template_name = 'pharmacy/prescription/prescription_form.html'
    success_url = reverse_lazy('pharmacy:prescription_list')
    app_name = "Pharmacy"
    
    def dispatch(self, request, *args, **kwargs):
        """Ensure we have a valid appointment if coming from appointment flow"""
        self.appointment = None
        appointment_id = self.kwargs.get('appointment_id') or request.GET.get('appointment_id')
        
        if appointment_id:
            try:
                self.appointment = Appointment.objects.select_related(
                    'patient', 'doctor'
                ).get(pk=appointment_id)
                
                # Verify appointment is with current doctor if user is doctor
                if (hasattr(request.user, 'pharmacy_staff_profile') and 
                    request.user.pharmacy_staff_profile.staff_type == 'DOCTOR' and 
                    self.appointment.doctor != request.user.pharmacy_staff_profile):
                    messages.error(request, "You can only create prescriptions for your own appointments")
                    return redirect('pharmacy:appointment_list')
                    
            except Appointment.DoesNotExist:
                messages.error(request, "Invalid appointment selected")
                return redirect('pharmacy:appointment_list')
        
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        
        if self.appointment:
            context['appointment'] = self.appointment
            context['patient'] = self.appointment.patient
            
            # Pre-fetch common diagnoses for this patient
            context['common_diagnoses'] = Diagnosis.objects.filter(
                consumptions__patient=self.appointment.patient
            ).distinct().order_by('name')[:10]
            
        return context

    def get_initial(self):
        initial = super().get_initial()
        
        if self.appointment:
            initial.update({
                'appointment': self.appointment,
                'patient': self.appointment.patient,
                'prescriber': self.appointment.doctor,
            })
            
        return initial

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        
        if self.appointment:
            kwargs.update({
                'appointment': self.appointment,
                'prescriber': self.appointment.doctor,
            })
            
        return kwargs

    def form_valid(self, form):
        if not hasattr(self.request.user, 'pharmacy_staff_profile'):
            form.add_error(None, "Only authorized staff can create prescriptions")
            return self.form_invalid(form)
            
        staff_profile = self.request.user.pharmacy_staff_profile
        
        # Verify prescriber is a doctor
        if staff_profile.staff_type != 'DOCTOR':
            form.add_error(None, "Only doctors can create prescriptions")
            return self.form_invalid(form)
        
        # Set the prescriber
        form.instance.prescriber = staff_profile
        
        # If coming from appointment flow, ensure consistency
        if self.appointment:
            form.instance.appointment = self.appointment
            form.instance.patient = self.appointment.patient
            
            # Verify the prescriber matches appointment doctor
            if form.instance.prescriber != self.appointment.doctor:
                form.add_error(None, "Prescriber must match appointment doctor")
                return self.form_invalid(form)
        
        try:
            with transaction.atomic():
                response = super().form_valid(form)
                
                # Log prescription creation
                log_audit_action(
                    'CREATE',
                    Prescription,
                    self.object,
                    ip_address=self.request.META.get('REMOTE_ADDR'),
                    user_agent=self.request.META.get('HTTP_USER_AGENT')
                )
                
                messages.success(self.request, "Prescription created successfully")
                return response
                
        except Exception as e:
            logger.error(f"Error creating prescription: {str(e)}")
            form.add_error(None, "An error occurred while saving the prescription")
            return self.form_invalid(form)


class PrescriptionDetailView(LoginRequiredMixin, DetailView):
    model = Prescription
    template_name = 'pharmacy/prescription/prescription_detail.html'
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        prescription = self.object
        
        context.update({
            'app_name': self.app_name,
            'items': prescription.items.select_related('drug', 'prescription__patient', 'prescription__prescriber'),
            'can_edit': self._can_edit_prescription(prescription),
            'dispense_url': reverse('pharmacy:prescription_dispense', kwargs={'pk': prescription.pk}),
            'prescription_list_url': reverse('pharmacy:prescription_list')
        })
        return context

    def _can_edit_prescription(self, prescription):
        """Check if current user can edit this prescription"""
        user = self.request.user
        return (
            user.is_superuser or
            user == prescription.prescriber.user or
            (hasattr(user, 'pharmacy_staff_profile') and 
            user.pharmacy_staff_profile.staff_type == 'PHARMACIST')
        )


class PrescriptionDispenseView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        prescription = get_object_or_404(Prescription, pk=kwargs['pk'])
        if not request.user.pharmacy_staff_profile.staff_type == 'PHARMACIST':
            messages.error(request, "Only pharmacists can dispense prescriptions")
        else:
            prescription.items.update(is_dispensed=True)
            messages.success(request, "Prescription dispensed successfully")
        return redirect('pharmacy:prescription_detail', pk=prescription.pk)


@login_required
def prescription_dispense(request, pk):
    prescription = get_object_or_404(Prescription, pk=pk)
    
    # CORRECTED: Using proper Python condition
    if not (hasattr(request.user, 'pharmacy_staff_profile') and 
            request.user.pharmacy_staff_profile.staff_type == 'PHARMACIST'):
        messages.error(request, "Only pharmacists can dispense prescriptions")
        return redirect('pharmacy:prescription_detail', pk=pk)
    
    try:
        with transaction.atomic():
            prescription.items.update(is_dispensed=True)
            messages.success(request, "All items dispensed successfully")
    except Exception as e:
        messages.error(request, f"Dispensing failed: {str(e)}")
    
    return redirect('pharmacy:prescription_detail', pk=pk)


class PrescriptionUpdateView(LoginRequiredMixin, UpdateView):
    model = Prescription
    form_class = PrescriptionForm
    template_name = 'pharmacy/prescription/prescription_form.html'
    success_url = reverse_lazy('pharmacy:prescription_list')
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context


class PrescriptionDeleteView(LoginRequiredMixin, DeleteView):
    model = Prescription
    template_name = 'pharmacy/prescription/prescription_confirm_delete.html'
    success_url = reverse_lazy('pharmacy:prescription_list')
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context


class PrescriptionItemViewSet(viewsets.ModelViewSet):
    """
    API endpoint for managing prescription items.
    Note: PrescriptionItems should primarily be managed through their parent Prescription.
    """
    queryset = PrescriptionItem.objects.select_related(
        'drug', 
        'prescription', 
        'prescription__patient__user', 
        'prescription__prescriber__user'
    ).prefetch_related('dispensations')
    
    serializer_class = PrescriptionItemSerializer
    permission_classes = [IsAuthenticated, IsPharmacistOrDoctor]
    filterset_fields = {
        'prescription': ['exact'],
        'drug': ['exact'],
        'is_dispensed': ['exact'],
        'prescription__patient': ['exact'],
        'prescription__prescriber': ['exact'],
        'dosage': ['exact'],
    }
    search_fields = [
        'drug__name',
        'drug__brand_name',
        'prescription__patient__user__first_name',
        'prescription__patient__user__last_name',
        'prescription__prescriber__user__first_name',
        'prescription__prescriber__user__last_name',
    ]

    def get_queryset(self):
        queryset = super().get_queryset()
        
        # Filter by patient if provided
        patient_id = self.request.query_params.get('patient_id')
        if patient_id:
            queryset = queryset.filter(prescription__patient_id=patient_id)
            
        # Filter by prescriber if provided
        prescriber_id = self.request.query_params.get('prescriber_id')
        if prescriber_id:
            queryset = queryset.filter(prescription__prescriber_id=prescriber_id)
            
        # Filter by drug batch if provided
        batch_id = self.request.query_params.get('batch_id')
        if batch_id:
            queryset = queryset.filter(dispensations__batch_id=batch_id)
            
        return queryset.distinct()

    def get_permissions(self):
        if self.action in ['dispense', 'partial_dispense']:
            return [IsAuthenticated(), IsPharmacist()]
        return super().get_permissions()

    @action(detail=True, methods=['post'])
    def dispense(self, request, pk=None):
        """
        Fully dispense a prescription item by marking it as dispensed and creating dispensation records.
        """
        prescription_item = self.get_object()
        
        if prescription_item.is_dispensed:
            return Response(
                {'detail': 'This item has already been fully dispensed.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        required_fields = ['batch_id', 'quantity']
        if not all(field in request.data for field in required_fields):
            return Response(
                {'detail': f'Missing required fields: {", ".join(required_fields)}'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        batch_id = request.data['batch_id']
        quantity = request.data['quantity']
        notes = request.data.get('notes', '')

        try:
            quantity = int(quantity)
            if quantity <= 0:
                raise ValueError("Quantity must be positive")
        except (TypeError, ValueError) as e:
            return Response(
                {'detail': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            with transaction.atomic():
                # Verify batch exists and has sufficient quantity
                batch = DrugBatch.objects.select_for_update().get(pk=batch_id)
                
                if batch.remaining_quantity < quantity:
                    return Response(
                        {
                            'detail': f'Insufficient stock. Available: {batch.remaining_quantity}',
                            'available_quantity': batch.remaining_quantity
                        },
                        status=status.HTTP_400_BAD_REQUEST
                    )
                
                # Create dispensation record
                dispensation = Dispensation.objects.create(
                    prescription_item=prescription_item,
                    batch=batch,
                    quantity=quantity,
                    dispensed_by=request.user.pharmacy_staff_profile,
                    notes=notes
                )
                
                # Update batch quantity
                batch.remaining_quantity -= quantity
                batch.save()
                
                # Mark as fully dispensed if remaining quantity is zero
                if prescription_item.remaining_quantity <= 0:
                    prescription_item.is_dispensed = True
                    prescription_item.save(update_fields=['is_dispensed'])
                
                return Response(
                    {
                        'status': 'success',
                        'dispensation_id': dispensation.id,
                        'remaining_quantity': prescription_item.remaining_quantity,
                        'is_fully_dispensed': prescription_item.is_dispensed
                    },
                    status=status.HTTP_200_OK
                )
                
        except DrugBatch.DoesNotExist:
            return Response(
                {'detail': 'Invalid drug batch specified'},
                status=status.HTTP_400_BAD_REQUEST
            )
        except ValidationError as e:
            return Response(
                {'detail': str(e)},
                status=status.HTTP_400_BAD_REQUEST
            )
        except Exception as e:
            return Response(
                {'detail': 'An unexpected error occurred'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    @action(detail=True, methods=['post'])
    def partial_dispense(self, request, pk=None):
        """
        Partially dispense a prescription item without marking it as fully dispensed.
        """
        # Similar to dispense action but never marks is_dispensed=True
        # Implementation omitted for brevity (follow same pattern as dispense)
        pass

    @action(detail=False, methods=['get'])
    def pending(self, request):
        """
        Get all prescription items that are not fully dispensed.
        """
        queryset = self.get_queryset().filter(is_dispensed=False)
        
        # Optional filtering by patient/prescriber
        patient_id = request.query_params.get('patient_id')
        if patient_id:
            queryset = queryset.filter(prescription__patient_id=patient_id)
            
        prescriber_id = request.query_params.get('prescriber_id')
        if prescriber_id:
            queryset = queryset.filter(prescription__prescriber_id=prescriber_id)
        
        # Pagination
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
            
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['get'])
    def recent(self, request):
        """
        Get recently modified prescription items.
        """
        queryset = self.get_queryset().order_by('-updated_at')[:50]
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

    def perform_create(self, serializer):
        """
        Ensure new items are properly validated.
        """
        prescription = serializer.validated_data['prescription']
        
        if prescription.is_fully_dispensed:
            raise ValidationError("Cannot add items to a fully dispensed prescription")
            
        serializer.save()

    def perform_update(self, serializer):
        """
        Prevent modification of dispensed items.
        """
        instance = serializer.instance
        if instance.is_dispensed:
            raise ValidationError("Cannot modify dispensed items")
            
        super().perform_update(serializer)


class DispensationListView(LoginRequiredMixin, ListView):
    model = Dispensation
    template_name = 'pharmacy/dispensation/dispensation_list.html'
    context_object_name = 'dispensations'
    paginate_by = 12
    app_name = "Pharmacy"
    
    def get_queryset(self):
        queryset = super().get_queryset().select_related(
            'prescription_item__prescription__patient__user',
            'prescription_item__drug',
            'batch__drug',
            'dispensed_by__user'
        ).prefetch_related(
            Prefetch('prescription_item__prescription__items', 
                queryset=PrescriptionItem.objects.select_related('drug'))
        )
        
        params = {
            'search_query': self.request.GET.get('q', '').strip(),
            'patient': self.request.GET.get('patient', '').strip(),
            'prescription': self.request.GET.get('prescription', '').strip(),
            'drug': self.request.GET.get('drug', '').strip(),
            'batch': self.request.GET.get('batch', '').strip(),
            'dispensed_by': self.request.GET.get('dispensed_by', '').strip(),
            'date_from': self.request.GET.get('date_from', '').strip(),
            'date_to': self.request.GET.get('date_to', '').strip(),
        }
        
        if params['search_query']:
            queryset = queryset.filter(
                Q(prescription_item__prescription__patient__user__first_name__icontains=params['search_query']) |
                Q(prescription_item__prescription__patient__user__last_name__icontains=params['search_query']) |
                Q(prescription_item__drug__name__icontains=params['search_query']) |
                Q(prescription_item__drug__brand_name__icontains=params['search_query']) |
                Q(batch__batch_number__icontains=params['search_query']) |
                Q(notes__icontains=params['search_query'])
            )
            
        if params['patient'] and params['patient'] != 'all':
            queryset = queryset.filter(
                prescription_item__prescription__patient_id=params['patient']
            )
            
        if params['prescription'] and params['prescription'] != 'all':
            queryset = queryset.filter(
                prescription_item__prescription_id=params['prescription']
            )
            
        if params['drug'] and params['drug'] != 'all':
            queryset = queryset.filter(
                Q(prescription_item__drug_id=params['drug']) |
                Q(batch__drug_id=params['drug'])
            )
            
        if params['batch'] and params['batch'] != 'all':
            queryset = queryset.filter(batch_id=params['batch'])
            
        if params['dispensed_by'] and params['dispensed_by'] != 'all':
            queryset = queryset.filter(dispensed_by_id=params['dispensed_by'])
            
        if params['date_from']:
            try:
                date_from = datetime.strptime(params['date_from'], '%Y-%m-%d').date()
                queryset = queryset.filter(dispensation_date__date__gte=date_from)
            except ValueError:
                pass
                
        if params['date_to']:
            try:
                date_to = datetime.strptime(params['date_to'], '%Y-%m-%d').date()
                queryset = queryset.filter(dispensation_date__date__lte=date_to)
            except ValueError:
                pass
                
        return queryset.order_by('-dispensation_date')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        today = timezone.now().date()
        thirty_days_ago = today - timedelta(days=30)
        
        # Get IDs of all items with dispensations
        dispensed_item_ids = PrescriptionItem.objects.filter(
            dispensations__isnull=False
        ).values_list('id', flat=True)
        
        dispensed_batch_ids = Dispensation.objects.values_list(
            'batch_id', flat=True
        ).distinct()
        
        dispensed_staff_ids = Dispensation.objects.values_list(
            'dispensed_by_id', flat=True
        ).distinct()
        
        context.update({
            'app_name': self.app_name,
            'model_name': 'Dispensations',
            'search_query': self.request.GET.get('q', ''),
            'selected_patient': self.request.GET.get('patient', ''),
            'selected_prescription': self.request.GET.get('prescription', ''),
            'selected_drug': self.request.GET.get('drug', ''),
            'selected_batch': self.request.GET.get('batch', ''),
            'selected_dispensed_by': self.request.GET.get('dispensed_by', ''),
            'date_from': self.request.GET.get('date_from', thirty_days_ago.isoformat()),
            'date_to': self.request.GET.get('date_to', today.isoformat()),
            'patients': PatientProfile.objects.filter(
                prescriptions__items__id__in=dispensed_item_ids
            ).distinct().order_by('user__last_name'),
            'prescriptions': Prescription.objects.filter(
                items__id__in=dispensed_item_ids
            ).distinct().order_by('-date_prescribed'),
            'drugs': Drug.objects.filter(
                Q(prescriptionitem__id__in=dispensed_item_ids) |
                Q(batches__id__in=dispensed_batch_ids)
            ).distinct().order_by('name'),
            'batches': DrugBatch.objects.filter(
                id__in=dispensed_batch_ids
            ).order_by('-expiration_date'),
            'staff': StaffProfile.objects.filter(
                id__in=dispensed_staff_ids
            ).order_by('user__last_name'),
        })
        return context
    
    def render_to_response(self, context, **response_kwargs):
        if self.request.headers.get('HX-Request'):
            self.template_name = 'pharmacy/dispensation/partials/dispensation_list_rows.html'
        return super().render_to_response(context, **response_kwargs)


class DispensationCreateView(LoginRequiredMixin, CreateView):
    model = Dispensation
    form_class = DispensationForm
    template_name = 'pharmacy/dispensation/dispensation_form.html'
    success_url = reverse_lazy('pharmacy:dispensation_list')
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context

    def form_valid(self, form):
        form.instance.dispensed_by = self.request.user.pharmacy_staff_profile
        return super().form_valid(form)


class DispensationDetailView(LoginRequiredMixin, DetailView):
    model = Dispensation
    template_name = 'pharmacy/dispensation/dispensation_detail.html'
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context


class DispensationUpdateView(LoginRequiredMixin, UpdateView):
    model = Dispensation
    form_class = DispensationForm
    template_name = 'pharmacy/dispensation/dispensation_form.html'
    success_url = reverse_lazy('pharmacy:dispensation_list')
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context


class DispensationDeleteView(LoginRequiredMixin, DeleteView):
    model = Dispensation
    template_name = 'pharmacy/dispensation/dispensation_confirm_delete.html'
    success_url = reverse_lazy('pharmacy:dispensation_list')
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context


# StockAlert Views
class StockAlertListView(LoginRequiredMixin, ListView):
    model = StockAlert
    template_name = 'pharmacy/stockalert/stockalert_list.html'
    context_object_name = 'alerts'
    paginate_by = 12
    app_name = "Pharmacy"
    
    def get_queryset(self):
        queryset = super().get_queryset().select_related('drug')
        
        params = {
            'search_query': self.request.GET.get('q', '').strip(),
            'resolved': self.request.GET.get('resolved', '').strip(),
            'drug': self.request.GET.get('drug', '').strip(),
            'date_from': self.request.GET.get('date_from', '').strip(),
            'date_to': self.request.GET.get('date_to', '').strip(),
        }
        
        if params['search_query']:
            queryset = queryset.filter(
                Q(drug__name__icontains=params['search_query']) |
                Q(drug__brand_name__icontains=params['search_query'])
            )
            
        if params['resolved'] in ['true', 'false']:
            queryset = queryset.filter(resolved=params['resolved'].lower() == 'true')
            
        if params['drug'] and params['drug'] != 'all':
            queryset = queryset.filter(drug_id=params['drug'])
            
        if params['date_from']:
            try:
                date_from = datetime.strptime(params['date_from'], '%Y-%m-%d').date()
                queryset = queryset.filter(created_at__date__gte=date_from)
            except ValueError:
                pass
                
        if params['date_to']:
            try:
                date_to = datetime.strptime(params['date_to'], '%Y-%m-%d').date()
                queryset = queryset.filter(created_at__date__lte=date_to)
            except ValueError:
                pass
                
        return queryset.order_by('-created_at')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            'app_name': self.app_name,
            'model_name': 'Stock Alerts',
            'search_query': self.request.GET.get('q', ''),
            'selected_resolved': self.request.GET.get('resolved', ''),
            'selected_drug': self.request.GET.get('drug', ''),
            'date_from': self.request.GET.get('date_from', ''),
            'date_to': self.request.GET.get('date_to', ''),
            'drugs': Drug.objects.all().order_by('name'),
        })
        return context
    
    def render_to_response(self, context, **response_kwargs):
        if self.request.headers.get('HX-Request'):
            self.template_name = 'pharmacy/stockalert/partials/stockalert_list_rows.html'
        return super().render_to_response(context, **response_kwargs)


class AuditTrailListView(LoginRequiredMixin, ListView):
    model = AuditTrail
    template_name = 'pharmacy/audittrail/audittrail_list.html'
    context_object_name = 'audits'
    paginate_by = 12
    app_name = "Pharmacy"
    
    def get_queryset(self):
        queryset = super().get_queryset().select_related('user')
        
        params = {
            'search_query': self.request.GET.get('q', '').strip(),
            'model_name': self.request.GET.get('model_name', '').strip(),
            'action': self.request.GET.get('action', '').strip(),
            'user': self.request.GET.get('user', '').strip(),
            'date_from': self.request.GET.get('date_from', '').strip(),
            'date_to': self.request.GET.get('date_to', '').strip(),
        }
        
        if params['search_query']:
            queryset = queryset.filter(
                Q(model_name__icontains=params['search_query']) |
                Q(record_id__icontains=params['search_query']) |
                Q(user__username__icontains=params['search_query']) |
                Q(details__icontains=params['search_query'])
            )
            
        if params['model_name'] and params['model_name'] != 'all':
            queryset = queryset.filter(model_name__iexact=params['model_name'])
            
        if params['action'] and params['action'] != 'all':
            queryset = queryset.filter(action=params['action'])
            
        if params['user'] and params['user'] != 'all':
            queryset = queryset.filter(user_id=params['user'])
            
        if params['date_from']:
            try:
                date_from = datetime.strptime(params['date_from'], '%Y-%m-%d').date()
                queryset = queryset.filter(timestamp__date__gte=date_from)
            except ValueError:
                pass
                
        if params['date_to']:
            try:
                date_to = datetime.strptime(params['date_to'], '%Y-%m-%d').date()
                queryset = queryset.filter(timestamp__date__lte=date_to)
            except ValueError:
                pass
                
        return queryset.order_by('-timestamp')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            'app_name': self.app_name,
            'model_name': 'Audit Trail',
            'search_query': self.request.GET.get('q', ''),
            'selected_model': self.request.GET.get('model_name', ''),
            'selected_action': self.request.GET.get('action', ''),
            'selected_user': self.request.GET.get('user', ''),
            'date_from': self.request.GET.get('date_from', ''),
            'date_to': self.request.GET.get('date_to', ''),
            'model_choices': sorted(set(AuditTrail.objects.values_list('model_name', flat=True))),
            'action_choices': AuditTrail.ACTION_CHOICES,
            'users': CustomUser.objects.filter(
                audittrail__isnull=False
            ).distinct().order_by('username'),
        })
        return context
    
    def render_to_response(self, context, **response_kwargs):
        if self.request.headers.get('HX-Request'):
            self.template_name = 'pharmacy/audittrail/partials/audittrail_list_rows.html'
        return super().render_to_response(context, **response_kwargs)


class PharmacyDashboard(LoginRequiredMixin, TemplateView):
    template_name = 'pharmacy/dashboard.html'
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        
        # Dashboard statistics
        context['total_drugs'] = Drug.objects.count()
        context['active_prescriptions'] = Prescription.objects.count()
        
        # Inventory alerts
        context['expired_drugs_count'] = DrugBatch.objects.filter(
            expiration_date__lt=timezone.now().date()
        ).count()
        
        context['low_stock_alerts'] = StockAlert.objects.filter(
            resolved=False
        ).select_related('drug')[:5]
        
        # Recent activity
        context['recent_prescriptions'] = Prescription.objects.select_related(
            'patient', 'prescriber'
        ).order_by('-date_prescribed')[:5]
        
        context['recent_dispensations'] = Dispensation.objects.select_related(
            'prescription_item', 'batch', 'dispensed_by'
        ).order_by('-dispensation_date')[:5]
        
        return context


class InventoryReportView(LoginRequiredMixin, ListView):
    template_name = 'pharmacy/reports/inventory_report.html'
    context_object_name = 'drugs'
    app_name = "Pharmacy"

    def get_queryset(self):
        return Drug.objects.annotate(
            total_stock=Sum('batches__remaining_quantity'),
            batch_count=Count('batches')
        ).order_by('name')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        context['report_title'] = "Inventory Report"
        context['total_value'] = DrugBatch.objects.filter(is_expired=False).aggregate(
            total_value=Sum(F('remaining_quantity') * F('unit_price'))
        )
        return context


class PrescriptionReportView(LoginRequiredMixin, ListView):
    template_name = 'pharmacy/reports/prescription_report.html'
    context_object_name = 'prescriptions'
    app_name = "Pharmacy"

    def get_queryset(self):
        return Prescription.objects.annotate(
            item_count=Count('items'),
            total_drugs=Sum('items__duration_days')
        ).select_related('patient', 'prescriber').order_by('-date_prescribed')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        context['report_title'] = "Prescription Report"
        
        # Add summary statistics
        context['total_prescriptions'] = self.get_queryset().count()
        context['prescribed_drugs'] = PrescriptionItem.objects.values(
            'drug__name'
        ).annotate(
            total=Count('id'),
            avg_duration=Avg('duration_days')
        ).order_by('-total')
        
        return context


class DispensationReportView(LoginRequiredMixin, ListView):
    template_name = 'pharmacy/reports/dispensation_report.html'
    context_object_name = 'dispensations'
    app_name = "Pharmacy"

    def get_queryset(self):
        return Dispensation.objects.select_related(
            'prescription_item', 
            'batch', 
            'dispensed_by',
            'prescription_item__drug'
        ).annotate(
            total_cost=F('quantity') * F('batch__unit_price')
        ).order_by('-dispensation_date')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        context['report_title'] = "Dispensation Report"
        
        # Summary statistics
        summary = Dispensation.objects.aggregate(
            total_items=Sum('quantity'),
            total_value=Sum(F('quantity') * F('batch__unit_price')))
        
        context.update(summary)
        return context


class ExpiredDrugsView(LoginRequiredMixin, ListView):
    template_name = 'pharmacy/special/expired_drugs.html'
    context_object_name = 'batches'
    app_name = "Pharmacy"

    def get_queryset(self):
        return DrugBatch.objects.filter(
            expiration_date__lt=timezone.now().date()
        ).select_related('drug').order_by('-expiration_date')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        context['total_value'] = self.get_queryset().aggregate(
            total=Sum(F('remaining_quantity') * F('unit_price')))
        return context


class LowStockView(LoginRequiredMixin, ListView):
    template_name = 'pharmacy/special/low_stock.html'
    context_object_name = 'drugs'
    app_name = "Pharmacy"

    def get_queryset(self):
        return Drug.objects.annotate(
            total_stock=Sum('batches__remaining_quantity')
        ).filter(
            total_stock__lt=F('low_stock_threshold')
        ).order_by('total_stock')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        
        # Add active alerts
        context['active_alerts'] = StockAlert.objects.filter(
            resolved=False
        ).select_related('drug')
        
        return context


class PatientProfileListView(LoginRequiredMixin, ListView):
    model = PatientProfile
    template_name = 'pharmacy/patient/patient_list.html'
    context_object_name = 'patients'
    paginate_by = 12
    app_name = "Pharmacy"
    
    def get_queryset(self):
        queryset = super().get_queryset().select_related(
            'user', 
            'village',
            'created_by'
        ).prefetch_related('user__groups')
        
        # Get all filter parameters with proper defaults
        params = {
            'search_query': self.request.GET.get('q', '').strip(),
            'village': self.request.GET.get('village', '').strip(),
            'blood_type': self.request.GET.get('blood_type', '').strip(),
            'registration_number': self.request.GET.get('registration_number', '').strip(),
            'medical_record_number': self.request.GET.get('medical_record_number', '').strip(),
            'is_active': self.request.GET.get('is_active', '').strip(),
            'created_date_from': self.request.GET.get('created_date_from', '').strip(),
            'created_date_to': self.request.GET.get('created_date_to', '').strip(),
        }
        
        # Apply filters
        if params['search_query']:
            queryset = queryset.filter(
                Q(user__first_name__icontains=params['search_query']) |
                Q(user__last_name__icontains=params['search_query']) |
                Q(medical_record_number__icontains=params['search_query']) |
                Q(registration_number__icontains=params['search_query']) |
                Q(user__phone_number__icontains=params['search_query']) |
                Q(insurance_number__icontains=params['search_query']) |
                Q(cached_full_address__icontains=params['search_query'])
            )
        
        if params['village'] and params['village'] != 'all':
            queryset = queryset.filter(village_id=params['village'])
            
        if params['blood_type'] and params['blood_type'] != 'all':
            queryset = queryset.filter(blood_type=params['blood_type'])
            
        if params['registration_number']:
            queryset = queryset.filter(registration_number__iexact=params['registration_number'])
            
        if params['medical_record_number']:
            queryset = queryset.filter(medical_record_number__iexact=params['medical_record_number'])
            
        # Date range filtering
        if params['created_date_from']:
            try:
                date_from = datetime.strptime(params['created_date_from'], '%Y-%m-%d').date()
                queryset = queryset.filter(created_at__date__gte=date_from)
            except ValueError:
                pass
                
        if params['created_date_to']:
            try:
                date_to = datetime.strptime(params['created_date_to'], '%Y-%m-%d').date()
                queryset = queryset.filter(created_at__date__lte=date_to)
            except ValueError:
                pass
            
        # Active status filter
        if params['is_active'].lower() in ['true', 'false']:
            queryset = queryset.filter(is_active=params['is_active'].lower() == 'true')
        elif not (self.request.user.is_superuser or self.request.user.has_perm('pharmacy.can_manage_patient')):
            queryset = queryset.filter(is_active=True)
            
        return queryset.order_by('-created_at')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # Add all filter parameters to context
        context.update({
            'app_name': self.app_name,
            'model_name': 'Patients',
            'can_manage_patient': self.request.user.has_perm('pharmacy.can_manage_patient'),
            'is_superuser': self.request.user.is_superuser,
            'search_query': self.request.GET.get('q', ''),
            'selected_village': self.request.GET.get('village', ''),
            'selected_blood_type': self.request.GET.get('blood_type', ''),
            'registration_number': self.request.GET.get('registration_number', ''),
            'medical_record_number': self.request.GET.get('medical_record_number', ''),
            'selected_active_status': self.request.GET.get('is_active', ''),
            'created_date_from': self.request.GET.get('created_date_from', ''),
            'created_date_to': self.request.GET.get('created_date_to', ''),
            'villages': Village.objects.all().order_by('name'),
            'blood_types': PatientProfile._meta.get_field('blood_type').choices,
        })
        
        # Prepare safe details for display
        for patient in context['patients']:
            patient.safe_details = strip_tags(patient.details)
            
        return context
    
    def render_to_response(self, context, **response_kwargs):
        if self.request.headers.get('HX-Request'):
            self.template_name = 'pharmacy/patient/partials/patient_list_rows.html'
        return super().render_to_response(context, **response_kwargs)


class PatientProfileCreateView(LoginRequiredMixin, CreateView):
    model = PatientProfile
    form_class = PatientProfileForm
    template_name = 'pharmacy/patient/patient_form.html'
    success_url = reverse_lazy('pharmacy:patient_list')
    app_name = "Pharmacy"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['request'] = self.request
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        context['model_name'] = 'Patient'
        return context

    def form_valid(self, form):
        try:
            # Set created_by to the current user
            form.instance.created_by = self.request.user
            
            # First save to create the instance
            response = super().form_valid(form)
            
            # Update user type if needed
            user = form.instance.user
            if user.user_type != CustomUser.UserType.PATIENT:
                user.user_type = CustomUser.UserType.PATIENT
                user.save()
            
            messages.success(
                self.request, 
                f"Patient {form.instance.user.get_full_name()} successfully registered"
            )
            return response
        
        except Exception as e:
            messages.error(
                self.request, 
                f"Error creating patient: {str(e)}"
            )
            logger.error(f"Patient creation error: {str(e)}", exc_info=True)
            return self.form_invalid(form)


class PatientProfileUpdateView(LoginRequiredMixin, UpdateView):
    model = PatientProfile
    form_class = PatientProfileForm
    template_name = 'pharmacy/patient/patient_form.html'
    success_url = reverse_lazy('pharmacy:patient_list')
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        context['model_name'] = 'Patient'
        context['is_update'] = True
        return context


class PatientProfileDetailView(LoginRequiredMixin, DetailView):
    model = PatientProfile
    template_name = 'pharmacy/patient/patient_detail.html'
    context_object_name = 'patient'
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        context['model_name'] = 'Patient'
        return context


class PatientProfileDeleteView(LoginRequiredMixin, DeleteView):
    model = PatientProfile
    template_name = 'pharmacy/patient/patient_confirm_delete.html'
    success_url = reverse_lazy('pharmacy:patient_list')
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        context['model_name'] = 'Patient'
        return context


class StaffCreateView(PermissionRequiredMixin, CreateView):
    permission_required = 'pharmacy.can_manage_staff'
    model = StaffProfile
    form_class = StaffProfileForm
    template_name = 'pharmacy/staff/staff_form.html'
    # fields = ['user', 'staff_type', 'license_number', 'hire_date', 'department', 'bio', 'is_active']
    permission_required = 'pharmacy.add_staffprofile'
    success_url = reverse_lazy('pharmacy:staff_list')
    app_name = "Pharmacy"
    
    def test_func(self):
        # Superusers can always access
        if self.request.user.is_superuser:
            return True
        
        # Check if user has the required permission
        if not self.request.user.has_perm(self.permission_required):
            return False
            
        # For non-superusers, check if they have an active pharmacy profile
        return hasattr(self.request.user, 'pharmacy_staff_profile') and self.request.user.pharmacy_staff_profile.is_active
    
    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['request'] = self.request
        return kwargs
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        context['action'] = _("Create")
        context['model_name'] = 'Staff'
        context['is_superuser'] = self.request.user.is_superuser
        return context
    
    def get_initial(self):
        initial = super().get_initial()
        staff_type = self.kwargs.get('staff_type', None)
        if staff_type:
            # Convert to uppercase to match type choices
            staff_type = staff_type.upper()
            # validate the staff type
            valid_types = [choice[0] for choice in StaffProfile.STAFF_TYPE_CHOICES]
            if staff_type in valid_types:
                initial['staff_type'] = staff_type
        return initial

    def form_valid(self, form):
        # Get user from URL parameter or session
        user_id = self.request.GET.get('user_id') or self.request.session.get('new_user_id')
        if user_id:
            form.instance.user = CustomUser.objects.get(pk=user_id)
        return super().form_valid(form)
        
        try:
            # Set created_by to the current user (not their profile)
            form.instance.created_by = self.request.user  # Direct user reference
            
            # First save to create the instance
            response = super().form_valid(form)
        
            # Update user type if needed (keep this crucial logic)
            user = form.instance.user
            staff_type = form.instance.staff_type
        
            if staff_type == 'PHARMACIST' and user.user_type != CustomUser.UserType.PHARMACIST:
                user.user_type = CustomUser.UserType.PHARMACIST
                user.save()
            elif staff_type in ['TECHNICIAN', 'CLERK'] and user.user_type != CustomUser.UserType.PHARMACY_CLERK:
                user.user_type = CustomUser.UserType.PHARMACY_CLERK
                user.save()
        
            messages.success(
                self.request, 
                f"{form.instance.user.get_full_name()} successfully added to Pharmacy Staff"
            )
            return response
        
        except Exception as e:
            messages.error(
                self.request, 
                f"Error creating staff: {str(e)}"
            )
            logger.error(f"Staff creation error: {str(e)}", exc_info=True)
        return self.form_invalid(form)


class StaffListView(LoginRequiredMixin, ListView):
    model = StaffProfile
    template_name = 'pharmacy/staff/staff_list.html'
    context_object_name = 'staffs'
    paginate_by = 12
    app_name = "Pharmacy"
    
    def get_queryset(self):
        queryset = super().get_queryset().select_related('user')
        search_query = self.request.GET.get('q', '').strip()
        staff_type = self.request.GET.get('staff_type', '').strip()
        department = self.request.GET.get('department', '').strip()
        active_status = self.request.GET.get('is_active', '').strip()
        license_number = self.request.GET.get('license_number', '').strip()
        hire_date_from = self.request.GET.get('hire_date_from', '').strip()
        hire_date_to = self.request.GET.get('hire_date_to', '').strip()
        
        # Search functionality
        if search_query:
            queryset = queryset.filter(
                Q(user__first_name__icontains=search_query) |
                Q(user__last_name__icontains=search_query) |
                Q(user__email__icontains=search_query) |
                Q(user__phone_number__icontains=search_query) |
                Q(license_number__icontains=search_query) |
                Q(department__icontains=search_query)
            )
        
        # Exact filters
        if staff_type and staff_type != 'all':
            queryset = queryset.filter(staff_type=staff_type)
        
        if department and department != 'all':
            queryset = queryset.filter(department=department)
            
        if license_number:
            queryset = queryset.filter(license_number__iexact=license_number)
            
        # Date range filter
        if hire_date_from:
            try:
                hire_date_from = datetime.strptime(hire_date_from, '%Y-%m-%d').date()
                queryset = queryset.filter(hire_date__gte=hire_date_from)
            except ValueError:
                pass
                
        if hire_date_to:
            try:
                hire_date_to = datetime.strptime(hire_date_to, '%Y-%m-%d').date()
                queryset = queryset.filter(hire_date__lte=hire_date_to)
            except ValueError:
                pass
        
        # Boolean filter
        if active_status.lower() in ['true', 'false']:
            queryset = queryset.filter(is_active=active_status.lower() == 'true')
        elif not self.request.user.is_superuser and not StaffProfile.can_user_manage_staff(self.request.user):
            queryset = queryset.filter(is_active=True)
        
        return queryset.order_by('-hire_date')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            'app_name': self.app_name,
            'model_name': 'Staff',
            'can_manage_staff': StaffProfile.can_user_manage_staff(self.request.user),
            'search_query': self.request.GET.get('q', ''),
            'selected_staff_type': self.request.GET.get('staff_type', ''),
            'selected_department': self.request.GET.get('department', ''),
            'selected_active_status': self.request.GET.get('is_active', ''),
            'license_number': self.request.GET.get('license_number', ''),
            'hire_date_from': self.request.GET.get('hire_date_from', ''),
            'hire_date_to': self.request.GET.get('hire_date_to', ''),
        })
        return context
    
    def render_to_response(self, context, **response_kwargs):
        if self.request.headers.get('HX-Request'):
            self.template_name = 'pharmacy/staff/partials/staff_list_rows.html'
        return super().render_to_response(context, **response_kwargs)


class StaffUpdateView(LoginRequiredMixin, UpdateView):
    model = StaffProfile
    form_class = StaffUpdateForm
    template_name = 'pharmacy/staff/staff_form.html'
    permission_required = 'pharmacy.change_staffprofile'
    context_object_name = 'staff_profile'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        # Remove 'user' if it exists to prevent the error
        if 'user' in kwargs:
            kwargs.pop('user')
        return kwargs

    def get_success_url(self):
        return reverse('pharmacy:staff_detail', kwargs={'pk': self.object.pk})

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            'app_name': "Pharmacy",
            'action': _("Update"),
            'model_name': 'Staff',
            'is_update': True
        })
        return context


class StaffDeleteView(LoginRequiredMixin, DeleteView):
    model = StaffProfile
    template_name = 'pharmacy/staff/staff_confirm_delete.html'
    permission_required = 'pharmacy.delete_staffprofile'
    success_url = reverse_lazy('pharmacy:staff_list')
    app_name = "Pharmacy"
    context_object_name = 'staff_profile'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        context['model_name'] = 'Staff'
        return context


class StaffDetailView(LoginRequiredMixin, DetailView):
    model = StaffProfile
    template_name = 'pharmacy/staff/staff_detail.html'
    context_object_name = 'staff_profile'
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        context['model_name'] = 'Staff'
        context['can_manage_staff'] = StaffProfile.can_user_manage_staff(self.request.user)
        return context


class AppointmentListView(LoginRequiredMixin, ListView):
    model = Appointment
    template_name = 'pharmacy/appointment/appointment_list.html'
    context_object_name = 'appointments'
    paginate_by = 20

    def get_queryset(self):
        queryset = super().get_queryset().select_related(
            'doctor__user', 'patient__user'
        )
        
        # Filter by date if provided
        date_param = self.request.GET.get('date')
        if date_param:
            try:
                date_obj = datetime.strptime(date_param, '%Y-%m-%d').date()
                queryset = queryset.filter(
                    appointment_date__date=date_obj
                )
            except ValueError:
                pass
        
        # Filter by status if provided
        status = self.request.GET.get('status')
        if status:
            queryset = queryset.filter(status=status)
            
        # Filter by doctor if user is a doctor
        if hasattr(self.request.user, 'pharmacy_staff_profile'):
            staff_profile = self.request.user.pharmacy_staff_profile
            if staff_profile.staff_type == 'DOCTOR':
                queryset = queryset.filter(doctor=staff_profile)
        
        return queryset.order_by('appointment_date')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        appointments = context['appointments']
        user = self.request.user
        
        # Batch permission checks
        for appointment in appointments:
            appointment.can_modify = appointment.can_be_modified_by(user)
        context['appointments'] = appointments
        
        # Add filter options to context
        context['status_choices'] = Appointment.STATUS_CHOICES
        context['selected_status'] = self.request.GET.get('status', '')
        context['selected_date'] = self.request.GET.get('date', '')
        
        return context


class AppointmentCreateView(LoginRequiredMixin, CreateView):
    model = Appointment
    form_class = AppointmentForm
    template_name = 'pharmacy/appointment/appointment_form.html'
    success_url = reverse_lazy('pharmacy:appointment_list')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        form.instance.updated_by = self.request.user  # Add this line
        
        try:
            with transaction.atomic():
                response = super().form_valid(form)
                
                # Log appointment creation
                log_audit_action(
                    'CREATE',
                    Appointment,
                    self.object,
                    ip_address=self.request.META.get('REMOTE_ADDR'),
                    user_agent=self.request.META.get('HTTP_USER_AGENT')
                )
                
                messages.success(self.request, "Appointment created successfully")
                return response
                
        except Exception as e:
            logger.error(f"Error creating appointment: {str(e)}")
            form.add_error(None, "An error occurred while saving the appointment")
            return self.form_invalid(form)


class AppointmentDetailView(LoginRequiredMixin, DetailView):
    model = Appointment
    template_name = 'pharmacy/appointment/appointment_detail.html'
    context_object_name = 'appointment'

    def get_queryset(self):
        return super().get_queryset().select_related(
            'doctor__user', 'patient__user', 'created_by', 'updated_by'
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # Add status form to context
        context['status_form'] = AppointmentStatusForm(instance=self.object)
        
        # Add prescription list to context
        context['prescriptions'] = self.object.prescriptions.select_related(
            'prescriber__user'
        ).order_by('-date_prescribed')
        
        # Check if user can modify appointment
        context['can_modify'] = self.object.can_be_modified_by(self.request.user)
        
        return context


class AppointmentUpdateView(LoginRequiredMixin, UpdateView):
    model = Appointment
    form_class = AppointmentForm
    template_name = 'pharmacy/appointment/appointment_form.html'

    def get_queryset(self):
        queryset = super().get_queryset().select_related(
            'doctor__user', 'patient__user', 'created_by', 'updated_by'
        )
        
        # Only allow updating if user has permission
        if hasattr(self.request.user, 'pharmacy_staff_profile'):
            staff_profile = self.request.user.pharmacy_staff_profile
            if staff_profile.staff_type == 'DOCTOR':
                queryset = queryset.filter(doctor=staff_profile)
        
        return queryset

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs  # Django already handles POST data automatically

    def form_valid(self, form):
        try:
            form.instance.updated_by = self.request.user
            response = super().form_valid(form)
            
            # Log appointment update
            log_audit_action(
                'UPDATE',
                Appointment,
                self.object,
                ip_address=self.request.META.get('REMOTE_ADDR'),
                user_agent=self.request.META.get('HTTP_USER_AGENT')
            )
            
            messages.success(self.request, "Appointment UPDATED! Successfully!")
            return response
    
        except Exception as e:
            logger.error(f"ERROR! Updating Appointment: {str(e)}", exc_info=True)
            messages.error(self.request, f"An ERROR! occured while updating the Appointment!: {str(e)}")
            return self.form_invalid(form)
    
    def form_invalid(self, form):
        # Log form errors for debuggng
        logger.error(f"Form errors: {form.errors}")
        return super().form_valid(form)

    def get_success_url(self):
        return reverse('pharmacy:appointment_detail', kwargs={'pk': self.object.pk})


class AppointmentDeleteView(LoginRequiredMixin, DeleteView):
    model = Appointment
    template_name = 'pharmacy/appointment/appointment_confirm_delete.html'
    success_url = reverse_lazy('pharmacy:appointment_list')

    def get_queryset(self):
        queryset = super().get_queryset()
        
        # Only allow deleting if user has permission
        if hasattr(self.request.user, 'pharmacy_staff_profile'):
            staff_profile = self.request.user.pharmacy_staff_profile
            if staff_profile.staff_type == 'DOCTOR':
                queryset = queryset.filter(doctor=staff_profile)
        
        return queryset

    def delete(self, request, *args, **kwargs):
        self.object = self.get_object()
        
        # Check if appointment can be canceled/deleted
        if not self.object.can_be_canceled():
            messages.error(request, "This appointment cannot be canceled as it's already in progress or completed")
            return redirect('pharmacy:appointment_detail', pk=self.object.pk)
            
        try:
            with transaction.atomic():
                # Log before deletion
                log_audit_action(
                    'DELETE',
                    Appointment,
                    self.object,
                    ip_address=self.request.META.get('REMOTE_ADDR'),
                    user_agent=self.request.META.get('HTTP_USER_AGENT')
                )
                
                # Change status to CANCELED instead of actual deletion
                self.object.status = 'CANCELED'
                self.object.updated_by = request.user
                self.object.save(update_fields=['status', 'updated_by'])
                
                messages.success(request, "Appointment canceled successfully")
                return HttpResponseRedirect(self.get_success_url())
                
        except Exception as e:
            logger.error(f"Error canceling appointment: {str(e)}")
            messages.error(request, "An error occurred while canceling the appointment")
            return redirect('pharmacy:appointment_detail', pk=self.object.pk)


class AppointmentStatusUpdateView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        appointment = get_object_or_404(Appointment, pk=kwargs['pk'])
        
        # Check permission
        if not appointment.can_be_modified_by(request.user):
            raise PermissionDenied("You don't have permission to update this appointment")
        
        form = AppointmentStatusForm(request.POST, instance=appointment)
        
        if form.is_valid():
            appointment = form.save(commit=False)
            appointment.updated_by = request.user
            
            try:
                with transaction.atomic():
                    appointment.save()
                    
                    # Log status change
                    log_audit_action(
                        'UPDATE',
                        Appointment,
                        appointment,
                        ip_address=request.META.get('REMOTE_ADDR'),
                        user_agent=request.META.get('HTTP_USER_AGENT')
                    )
                    
                    messages.success(request, "Appointment status updated successfully")
                    
            except Exception as e:
                logger.error(f"Error updating appointment status: {str(e)}")
                messages.error(request, "An error occurred while updating the appointment status")
        
        return redirect('pharmacy:appointment_detail', pk=appointment.pk)


class SpecializationCreateView(LoginRequiredMixin, CreateView):
    model = Specialization
    form_class = SpecializationForm
    template_name = 'pharmacy/specialization/specialization_form.html'
    success_url = reverse_lazy('pharmacy:specialization_list')
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context

    def form_valid(self, form):
        form.instance.created_by = self.request.user.pharmacy_staff_profile
        return super().form_valid(form)


class SpecializationListView(LoginRequiredMixin, ListView):
    model = Specialization
    template_name = 'pharmacy/specialization/specialization_list.html'
    context_object_name = 'specializations'
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        context['model_name'] = 'Specializations'
        return context


class InventoryReportCreateView(LoginRequiredMixin, CreateView):
    model = Drug
    form_class = DrugForm
    template_name = 'pharmacy/inventory_report/inventory_report_form.html'
    success_url = reverse_lazy('pharmacy:inventory_report_list')
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context

    def form_valid(self, form):
        form.instance.created_by = self.request.user.pharmacy_staff_profile
        return super().form_valid(form)


class InventoryReportListView(LoginRequiredMixin, ListView):
    model = Drug
    template_name = 'pharmacy/inventory_report/inventory_report_list.html'
    context_object_name = 'inventory_reports'
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        context['model_name'] = 'Inventory Reports'
        return context


class PrescriptionReportCreateView(LoginRequiredMixin, CreateView):
    model = Prescription
    form_class = PrescriptionForm
    template_name = 'pharmacy/prescription_report/prescription_report_form.html'
    success_url = reverse_lazy('pharmacy:prescription_report_list')
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context

    def form_valid(self, form):
        form.instance.created_by = self.request.user.pharmacy_staff_profile
        return super().form_valid(form)


class PrescriptionReportListView(LoginRequiredMixin, ListView):
    model = Prescription
    template_name = 'pharmacy/prescription_report/prescription_report_list.html'
    context_object_name = 'prescription_reports'
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        context['model_name'] = 'Prescription Reports'
        return context


class DispensationReportCreateView(LoginRequiredMixin, CreateView):
    model = Dispensation
    form_class = DispensationForm
    template_name = 'pharmacy/dispensation_report/dispensation_report_form.html'
    success_url = reverse_lazy('pharmacy:dispensation_report_list')
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context

    def form_valid(self, form):
        form.instance.created_by = self.request.user.pharmacy_staff_profile
        return super().form_valid(form)


class DispensationReportListView(LoginRequiredMixin, ListView):
    model = Dispensation
    template_name = 'pharmacy/dispensation_report/dispensation_report_list.html'
    context_object_name = 'dispensation_reports'
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        context['model_name'] = 'Dispensation Reports'
        return context


class SupplierListView(LoginRequiredMixin, ListView):
    model = Supplier
    template_name = 'pharmacy/supplier/supplier_list.html'
    context_object_name = 'suppliers'
    paginate_by = 12
    app_name = "Pharmacy"
    
    def get_queryset(self):
        queryset = super().get_queryset()
        
        # Search functionality
        search_term = self.request.GET.get('search', '').strip()
        
        if search_term:
            queryset = queryset.filter(
                Q(name__icontains=search_term) |
                Q(address__icontains=search_term) |
                Q(contact__icontains=search_term)
            )
        
        return queryset.order_by('name')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            'app_name': self.app_name,
            'model_name': 'Suppliers',
            'search_query': self.request.GET.get('q', ''),
        })
        return context
    
    def render_to_response(self, context, **response_kwargs):
        if self.request.headers.get('HX-Request'):
            self.template_name = 'pharmacy/supplier/partials/supplier_list_rows.html'
        return super().render_to_response(context, **response_kwargs)


class SupplierCreateView(LoginRequiredMixin, CreateView):
    model = Supplier
    form_class = SupplierForm
    template_name = 'pharmacy/supplier/supplier_form.html'
    success_url = reverse_lazy('pharmacy:supplier_list')
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        context['model_name'] = 'Supplier'
        return context

    def form_valid(self, form):
        form.instance.created_by = self.request.user.pharmacy_staff_profile
        return super().form_valid(form)


class SupplierDetailView(LoginRequiredMixin, DetailView):
    model = Supplier
    template_name = 'pharmacy/supplier/supplier_detail.html'
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        context['batches'] = self.object.drug_batches.all()
        return context


class SupplierUpdateView(LoginRequiredMixin, UpdateView):
    model = Supplier
    form_class = SupplierForm
    template_name = 'pharmacy/supplier/supplier_form.html'
    success_url = reverse_lazy('pharmacy:supplier_list')
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        context['model_name'] = 'Supplier'
        return context

    def form_valid(self, form):
        form.instance.created_by = self.request.user.pharmacy_staff_profile
        return super().form_valid(form)


class SupplierDeleteView(LoginRequiredMixin, DeleteView):
    model = Supplier
    template_name = 'pharmacy/supplier/supplier_confirm_delete.html'
    success_url = reverse_lazy('pharmacy:supplier_list')
    app_name = "Pharmacy"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        context['model_name'] = 'Supplier'
        return context


class DiagnosisListView(LoginRequiredMixin, PermissionRequiredMixin, ListView):
    model = Diagnosis
    template_name = 'pharmacy/diagnosis/diagnosis_list.html'
    context_object_name = 'diagnoses'
    permission_required = 'pharmacy.view_diagnosis'
    paginate_by = 20

    def get_queryset(self):
        queryset = super().get_queryset()
        search_term = self.request.GET.get('search', '').strip()
        
        if search_term:
            queryset = queryset.filter(
                Q(name__icontains=search_term) |
                Q(code__icontains=search_term) |
                Q(description__icontains=search_term)
            )
        
        return queryset.order_by('code', 'name')

    def handle_no_permission(self):
        messages.error(self.request, "You don't have permission to view diagnoses.")
        raise PermissionDenied


class DiagnosisCreateView(LoginRequiredMixin, PermissionRequiredMixin, CreateView):
    model = Diagnosis
    form_class = DiagnosisForm
    template_name = 'pharmacy/diagnosis/diagnosis_form.html'
    permission_required = 'pharmacy.add_diagnosis'
    success_url = reverse_lazy('pharmacy:diagnosis_list')

    def form_valid(self, form):
        messages.success(self.request, "Diagnosis created successfully.")
        return super().form_valid(form)

    def handle_no_permission(self):
        messages.error(self.request, "You don't have permission to add diagnoses.")
        raise PermissionDenied


class DiagnosisUpdateView(LoginRequiredMixin, PermissionRequiredMixin, UpdateView):
    model = Diagnosis
    form_class = DiagnosisForm
    template_name = 'pharmacy/diagnosis/diagnosis_form.html'
    permission_required = 'pharmacy.change_diagnosis'
    success_url = reverse_lazy('pharmacy:diagnosis_list')

    def form_valid(self, form):
        messages.success(self.request, "Diagnosis updated successfully.")
        return super().form_valid(form)

    def handle_no_permission(self):
        messages.error(self.request, "You don't have permission to change diagnoses.")
        raise PermissionDenied


class DiagnosisDeleteView(LoginRequiredMixin, PermissionRequiredMixin, DeleteView):
    model = Diagnosis
    template_name = 'pharmacy/diagnosis/diagnosis_confirm_delete.html'
    permission_required = 'pharmacy.delete_diagnosis'
    success_url = reverse_lazy('pharmacy:diagnosis_list')

    def delete(self, request, *args, **kwargs):
        messages.success(self.request, "Diagnosis deleted successfully.")
        return super().delete(request, *args, **kwargs)

    def handle_no_permission(self):
        messages.error(self.request, "You don't have permission to delete diagnoses.")
        raise PermissionDenied


class DiagnosisDetailView(LoginRequiredMixin, PermissionRequiredMixin, DetailView):
    model = Diagnosis
    template_name = 'pharmacy/diagnosis/diagnosis_detail.html'
    permission_required = 'pharmacy.view_diagnosis'

    def handle_no_permission(self):
        messages.error(self.request, "You don't have permission to view diagnosis details.")
        raise PermissionDenied


class MedicalConsumptionListView(LoginRequiredMixin, PermissionRequiredMixin, ListView):
    model = MedicalConsumption
    template_name = 'pharmacy/medical_consumption/medical_consumption_list.html'
    context_object_name = 'consumptions'
    permission_required = 'pharmacy.view_medicalconsumption'
    paginate_by = 20

    def get_queryset(self):
        queryset = super().get_queryset().select_related(
            'patient', 'patient__user', 'drug', 'prescriber', 'administered_by'
        )
        
        # Date range filtering
        start_date = self.request.GET.get('start_date')
        end_date = self.request.GET.get('end_date')
        
        if start_date:
            queryset = queryset.filter(consumption_date__gte=start_date)
        if end_date:
            queryset = queryset.filter(consumption_date__lte=end_date)
        
        # Patient filtering
        patient_id = self.request.GET.get('patient')
        if patient_id:
            queryset = queryset.filter(patient_id=patient_id)
        
        # Drug filtering
        drug_id = self.request.GET.get('drug')
        if drug_id:
            queryset = queryset.filter(drug_id=drug_id)
        
        # Prescriber filtering
        prescriber_id = self.request.GET.get('prescriber')
        if prescriber_id:
            queryset = queryset.filter(prescriber_id=prescriber_id)
        
        return queryset.order_by('-consumption_date', 'patient__user__last_name')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['total_consumptions'] = self.get_queryset().count()
        return context

    def handle_no_permission(self):
        messages.error(self.request, "You don't have permission to view medical consumption records.")
        raise PermissionDenied


class MedicalConsumptionCreateView(LoginRequiredMixin, PermissionRequiredMixin, CreateView):
    model = MedicalConsumption
    form_class = MedicalConsumptionForm
    template_name = 'pharmacy/medical_consumption/medical_consumption_form.html'
    permission_required = 'pharmacy.add_medicalconsumption'
    success_url = reverse_lazy('pharmacy:medical_consumption_list')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        messages.success(self.request, "Medical consumption record created successfully.")
        return super().form_valid(form)

    def handle_no_permission(self):
        messages.error(self.request, "You don't have permission to add medical consumption records.")
        raise PermissionDenied

    def get_initial(self):
        initial = super().get_initial()
        if hasattr(self.request.user, 'pharmacy_staff_profile'):
            staff_profile = self.request.user.pharmacy_staff_profile
            initial.update({
                'administered_by_type': self._map_staff_type_to_prescriber_type(staff_profile.staff_type),
                'administered_by': staff_profile,
                'health_facility': staff_profile.department or "Pharmacy"
            })
        return initial
    
    def _map_staff_type_to_prescriber_type(self, staff_type):
        """Map model staff_type to form prescriber_type"""
        type_mapping = {
            'DOCTOR': 'MO',
            'NURSE': 'NO',
            'PHARMACIST': 'HEO',
            'TECHNICIAN': 'CHW'
        }
        return type_mapping.get(staff_type, '')

class MedicalConsumptionUpdateView(LoginRequiredMixin, PermissionRequiredMixin, UpdateView):
    model = MedicalConsumption
    form_class = MedicalConsumptionForm
    template_name = 'pharmacy/medical_consumption/medical_consumption_form.html'
    permission_required = 'pharmacy.change_medicalconsumption'
    success_url = reverse_lazy('pharmacy:medical_consumption_list')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        messages.success(self.request, "Medical consumption record updated successfully.")
        return super().form_valid(form)

    def handle_no_permission(self):
        messages.error(self.request, "You don't have permission to change medical consumption records.")
        raise PermissionDenied


class MedicalConsumptionDeleteView(LoginRequiredMixin, PermissionRequiredMixin, DeleteView):
    model = MedicalConsumption
    template_name = 'pharmacy/medical_consumption/medical_consumption_confirm_delete.html'
    permission_required = 'pharmacy.delete_medicalconsumption'
    success_url = reverse_lazy('pharmacy:medical_consumption_list')

    def delete(self, request, *args, **kwargs):
        messages.success(self.request, "Medical consumption record deleted successfully.")
        return super().delete(request, *args, **kwargs)

    def handle_no_permission(self):
        messages.error(self.request, "You don't have permission to delete medical consumption records.")
        raise PermissionDenied


class MedicalConsumptionDetailView(LoginRequiredMixin, PermissionRequiredMixin, DetailView):
    model = MedicalConsumption
    template_name = 'pharmacy/medical_consumption/medical_consumption_detail.html'
    permission_required = 'pharmacy.view_medicalconsumption'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['patient'] = self.object.patient
        return context

    def handle_no_permission(self):
        messages.error(self.request, "You don't have permission to view medical consumption details.")
        raise PermissionDenied


class filter_staff_by_type(View):
    def get(self, request):
        staff_type = request.GET.get('staff_type')
        if not staff_type:
            return JsonResponse({'error': 'Staff type required'}, status=400)
        
        # Map form prescriber_type to model staff_type
        type_mapping = {
            'MO': 'DOCTOR',
            'NO': 'NURSE',
            'HEO': 'PHARMACIST',
            'CHW': 'TECHNICIAN'
        }
        
        model_staff_type = type_mapping.get(staff_type)
        if not model_staff_type:
            return JsonResponse({'error': 'Invalid staff type'}, status=400)
        
        staff = StaffProfile.objects.filter(
            staff_type=model_staff_type,
            is_active=True
        ).select_related('user')
        
        results = [{
            'id': s.pk,
            'text': str(s.user.get_full_name() or s.user.username)
        } for s in staff]
        
        return JsonResponse({'results': results})
