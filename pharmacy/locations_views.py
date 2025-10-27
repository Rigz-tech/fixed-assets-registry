import logging

from django.contrib.auth.mixins import LoginRequiredMixin
)
from django.core.exceptions import PermissionDenied
from django.db.models import Avg, Count, F, Prefetch, Q, Sum, query
from django.http import HttpResponseForbidden
from django.shortcuts import render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.html import strip_tags
from django.utils.translation import gettext_lazy as _
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    TemplateView,
    UpdateView,
    View,
)

from .forms import (
    DistrictForm,
    LLGWardForm,
    ProvinceForm,
    VillageForm,
)
from .models import (
    District,
    LLGWard,
    Province,
    Village,
)

from django.http import JsonResponse

logger = logging.getLogger(__name__)


class LocationBaseView(LoginRequiredMixin):
    """Base view with common pharmacy app settings"""
    app_name = "Pharmacy"
    paginate_by = 20
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['app_name'] = self.app_name
        return context


class LocationListView(LocationBaseView, ListView):
    """Base list view for location models with filtering"""
    filter_field = None  # To be overridden by subclasses
    related_fields = []
    ordering = ['name']  # Default ordering
    
    def get_queryset(self):
        queryset = super().get_queryset()
        
        # Apply filter if specified
        filter_value = self.request.GET.get(self.filter_field)
        if filter_value and self.filter_field:
            queryset = queryset.filter(**{f"{self.filter_field}__id": filter_value})
            
        # Apply search if query exists
        search_query = self.request.GET.get('q')
        if search_query:
            queryset = queryset.filter(
                Q(name__icontains=search_query) | 
                Q(code__icontains=search_query))
                
        return queryset.select_related(*self.related_fields)
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '')
        if self.filter_field:
            context[f'selected_{self.filter_field}'] = self.request.GET.get(self.filter_field, '')
        return context


class LocationCreateUpdateMixin:
    """Mixin for common create/update functionality"""
    def form_valid(self, form):
        if not form.instance.pk:  # Create operation
            form.instance.created_by = self.request.user.pharmacy_staff_profile
        else:  # Update operation
            form.instance.updated_by = self.request.user.pharmacy_staff_profile
        return super().form_valid(form)


# Province Views
class ProvinceListView(LocationListView):
    model = Province
    template_name = 'pharmacy/province/province_list.html'
    context_object_name = 'provinces'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['model_name'] = 'Provinces'
        return context


class ProvinceCreateView(LocationCreateUpdateMixin, LocationBaseView, CreateView):
    model = Province
    form_class = ProvinceForm
    template_name = 'pharmacy/province/province_form.html'
    success_url = reverse_lazy('pharmacy:province_list')


class ProvinceUpdateView(LocationCreateUpdateMixin, LocationBaseView, UpdateView):
    model = Province
    form_class = ProvinceForm
    template_name = 'pharmacy/province/province_form.html'
    success_url = reverse_lazy('pharmacy:province_list')


class ProvinceDeleteView(LocationBaseView, DeleteView):
    model = Province
    template_name = 'pharmacy/province/province_confirm_delete.html'
    success_url = reverse_lazy('pharmacy:province_list')


# District Views
class DistrictListView(LocationListView):
    model = District
    template_name = 'pharmacy/district/district_list.html'
    context_object_name = 'districts'
    filter_field = 'province'
    related_fields = ['province']
    ordering = ['province__name', 'name']  # Order by province name then district name
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['model_name'] = 'Districts'
        context['provinces'] = Province.objects.all().order_by('name')
        return context


class DistrictCreateView(LocationCreateUpdateMixin, LocationBaseView, CreateView):
    model = District
    form_class = DistrictForm
    template_name = 'pharmacy/district/district_form.html'
    success_url = reverse_lazy('pharmacy:district_list')


class DistrictUpdateView(LocationCreateUpdateMixin, LocationBaseView, UpdateView):
    model = District
    form_class = DistrictForm
    template_name = 'pharmacy/district/district_form.html'
    success_url = reverse_lazy('pharmacy:district_list')


class DistrictDeleteView(LocationBaseView, DeleteView):
    model = District
    template_name = 'pharmacy/district/district_confirm_delete.html'
    success_url = reverse_lazy('pharmacy:district_list')


# LLGWard Views
class LLGWardListView(LocationListView):
    model = LLGWard
    template_name = 'pharmacy/llgward/llgward_list.html'
    context_object_name = 'llgwards'
    filter_field = 'district'
    related_fields = ['district', 'district__province']
    ordering = ['district__name', 'name']
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['model_name'] = 'LLG Wards'
        context['districts'] = District.objects.all().order_by('name')
        
        # Add provinces for hierarchical filtering
        if 'district' in self.request.GET:
            context['selected_province'] = District.objects.filter(
                id=self.request.GET.get('district')
            ).values_list('province_id', flat=True).first()
        context['provinces'] = Province.objects.all().order_by('name')
        return context


class LLGWardCreateView(LocationCreateUpdateMixin, LocationBaseView, CreateView):
    model = LLGWard
    form_class = LLGWardForm
    template_name = 'pharmacy/llgward/llgward_form.html'
    success_url = reverse_lazy('pharmacy:llgward_list')


class LLGWardUpdateView(LocationCreateUpdateMixin, LocationBaseView, UpdateView):
    model = LLGWard
    form_class = LLGWardForm
    template_name = 'pharmacy/llgward/llgward_form.html'
    success_url = reverse_lazy('pharmacy:llgward_list')


class LLGWardDeleteView(LocationBaseView, DeleteView):
    model = LLGWard
    template_name = 'pharmacy/llgward/llgward_confirm_delete.html'
    success_url = reverse_lazy('pharmacy:llgward_list')


# Village Views
class VillageListView(LocationListView):
    model = Village
    template_name = 'pharmacy/village/village_list.html'
    context_object_name = 'villages'
    filter_field = 'llg_ward'
    related_fields = ['llg_ward', 'llg_ward__district', 'llg_ward__district__province']
    ordering = ['llg_ward__name', 'name']
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['model_name'] = 'Villages'
        
        # Setup hierarchical filtering context
        context['llg_wards'] = LLGWard.objects.all().order_by('name')
        context['districts'] = District.objects.all().order_by('name')
        context['provinces'] = Province.objects.all().order_by('name')
        
        # Filter districts based on selected province
        if 'province' in self.request.GET:
            context['districts'] = District.objects.filter(
                province_id=self.request.GET.get('province')
            ).order_by('name')
            context['selected_province'] = self.request.GET.get('province')
        
        # Filter LLG Wards based on selected district
        if 'district' in self.request.GET:
            context['llg_wards'] = LLGWard.objects.filter(
                district_id=self.request.GET.get('district')
            ).order_by('name')
            context['selected_district'] = self.request.GET.get('district')
        
        return context


class VillageCreateView(LocationCreateUpdateMixin, LocationBaseView, CreateView):
    model = Village
    form_class = VillageForm
    template_name = 'pharmacy/village/village_form.html'
    success_url = reverse_lazy('pharmacy:village_list')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['provinces'] = Province.objects.all().order_by('name')
        return context


class VillageUpdateView(LocationCreateUpdateMixin, LocationBaseView, UpdateView):
    model = Village
    form_class = VillageForm
    template_name = 'pharmacy/village/village_form.html'
    success_url = reverse_lazy('pharmacy:village_list')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['provinces'] = Province.objects.all().order_by('name')
        context['districts'] = District.objects.filter(
            province=self.object.llg_ward.district.province
        ).order_by('name')
        context['llg_wards'] = LLGWard.objects.filter(
            district=self.object.llg_ward.district
        ).order_by('name')
        return context


class VillageDeleteView(LocationBaseView, DeleteView):
    model = Village
    template_name = 'pharmacy/village/village_confirm_delete.html'
    success_url = reverse_lazy('pharmacy:village_list')


class Index(LocationBaseView, TemplateView):
    template_name = 'pharmacy/index.html'


# Add these functions to your existing views.py
def load_districts(request):
    """AJAX view for loading districts based on selected province"""
    province_id = request.GET.get('province')
    districts = District.objects.filter(province_id=province_id).order_by('name')
    return JsonResponse(list(districts.values('id', 'name')), safe=False)

def load_llgwards(request):
    """AJAX view for loading LLGWards based on selected district"""
    district_id = request.GET.get('district')
    llgwards = LLGWard.objects.filter(district_id=district_id).order_by('name')
    return JsonResponse(list(llgwards.values('id', 'name')), safe=False)