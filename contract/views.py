import logging
from datetime import datetime, timedelta

from allauth.account.views import LoginView, LogoutView
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.mixins import (
    LoginRequiredMixin,
    PermissionRequiredMixin,
    UserPassesTestMixin,
)
from django.contrib.messages.views import SuccessMessageMixin
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.mail import EmailMultiAlternatives, send_mail
from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, Max, Min, Q, Sum
from django.db.models.functions import TruncMonth
from django.db.utils import DatabaseError
from django.forms import Form
from django.http import HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import get_template, render_to_string
from django.urls import reverse, reverse_lazy
from django.utils.decorators import method_decorator
from django.views import View  # Test
from django.views.decorators.http import require_GET, require_http_methods, require_POST
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    RedirectView,
    TemplateView,
    UpdateView,
)
from django_filters.views import FilterView
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .filters import ContractFilter
from .forms import (
    FORM_CONFIG,
    CertificationForm,
    CoffeeExportForm,
    CoffeeVarietyForm,
    ContractForm,
    ContractIDForm,
    CountryForm,
    CustomLoginForm,
    CustomUserChangeForm,
    CustomUserCreationForm,
    CustomUserUpdateForm,
    ExporterForm,
    ProfileUpdateForm,
    QcVerifiedContractForm,
    QualityControlForm,
    ShipmentForm,
    WorldMajorRegionForm,
    WorldSubRegionForm,
    get_form_instance,
)
from .forms_utils import get_form_context, get_user_list_context, handle_form_submission
from .models import (
    CoffeeExport,
    CoffeeVariety,
    Contract,
    ContractID,
    Country,
    CustomUser,
    Exporter,
    QcVerifiedContract,
    QualityControl,
    Shipment,
    WorldMajorRegion,
    WorldSubRegion,
)
from .serializers import CoffeeExportSerializer, QcVerifiedCoffeeExportSerializer

logger = logging.getLogger(__name__)

CONTRACT_LIST_VIEW = 'contract/partials/contract_list.html'

def get_common_forms_context():
    return {
        'user_form': CustomUserCreationForm(),
        'users': CustomUser.objects.all(),
        'exporter_form': ExporterForm(),
        'exporters': Exporter.objects.all(),
        'major_region_form': WorldMajorRegionForm(),
        'major_regions': WorldMajorRegion.objects.all(),
        'sub_region_form': WorldSubRegionForm(),
        'sub_regions': WorldSubRegion.objects.all(),
        'country_form': CountryForm(),
        'countries': Country.objects.all(),
        'show_all_forms': True,
        'page_obj': None
    }

@login_required
def forms_tabs_view(request):
    """View that renders just the forms tabs content"""
    context = get_common_forms_context()
    return render(request, 'contract/landing/middlebar/ui_tabs.html', context)

# Update your landing_page view to include pagination
@login_required(login_url='account_login')
def landing_page(request):
    """Main landing page view"""
    if request.method == 'POST':
        response = handle_form_submission(request, FORM_CONFIG)
        if isinstance(response, dict):  # Regular form submission response
            return render(request, response['template'], response['context'])
        return response  # JSON response
    
    # Get the default form context
    context = get_form_context(request, FORM_CONFIG)
    # Add common forms
    context.update(get_common_forms_context())
    
    # Handle user list with search, filters and pagination
    if 'user_list' in request.GET:
        user_list_context = get_user_list_context(request)
        context.update(user_list_context)
    
    # Always use the full page template (no HTMX partials)
    template = 'contract/landing/landing_page.html'
    
    return render(request, template, context)

# Update get_user_list_context to handle pagination better
def get_user_list_context(request):
    """
    Handles user list filtering and pagination.
    Returns context dictionary with filtered users and pagination data.
    """
    # Get filter parameters from request
    search_query = request.GET.get('q', '').strip()
    filter_id = request.GET.get('id', '').strip()
    user_type = request.GET.get('user_type', '').strip()
    page_number = request.GET.get('page', 1)
    
    # Start with base queryset
    users = CustomUser.objects.all().order_by('username')
    
    # Apply filters
    if search_query:
        users = users.filter(
            Q(username__icontains=search_query) |
            Q(first_name__icontains=search_query) |
            Q(last_name__icontains=search_query) |
            Q(email__icontains=search_query) |
            Q(phone_number__icontains=search_query)
        )
    
    if filter_id:
        try:
            users = users.filter(id=int(filter_id))
        except ValueError:
            pass  # Ignore invalid ID inputs
    
    if user_type:
        users = users.filter(user_type=user_type)
    
    # Pagination
    paginator = Paginator(users, 12)  # Show 12 users per page
    
    try:
        page_obj = paginator.page(page_number)
    except PageNotAnInteger:
        page_obj = paginator.page(1)
    except EmptyPage:
        page_obj = paginator.page(paginator.num_pages)
    
    return {
        'users': page_obj,
        'page_obj': page_obj,
        'search_query': search_query,
        'filter_id': filter_id,
        'user_type': user_type,
    }

@login_required
def customuser_list_filter(request):
    """Filtered user list view"""
    context = get_user_list_context(request)
    
    if request.headers.get('HX-Request'):
        template = 'contract/landing/partials/user_list_content.html'
    else:
        template = 'contract/landing/landing_page.html'
    
    return render(request, template, context)

@login_required
@require_http_methods(["GET"])
def get_form(request):
    """Get specific form view"""
    form_type = request.GET.get('form_type')
    if not form_type:
        return JsonResponse({'error': 'form_type parameter required'}, status=400)

    config = FORM_CONFIG.get(form_type)
    if not config:
        return JsonResponse({'error': 'Invalid form type'}, status=400)

    try:
        form = get_form_instance(form_type, request=request)
        return render(request, config['template'], {
            'form': form,
            'form_title': config.get('title', 'Form'),
            'form_icon': config.get('icon', 'edit'),
            'form_type': form_type
        })
    except Exception as e:
        logger.error(f"Error loading {form_type} form: {str(e)}")
        return JsonResponse({'error': str(e)}, status=500)

def handle_landing_page_get(request):
    """
    Handles GET requests for the landing page, combining:
    - Form initialization
    - User list filtering/pagination
    - Template selection based on HTMX requests
    """
    # Initialize the default form (user form)
    form_type = request.GET.get('form_type', 'user')
    config = FORM_CONFIG.get(form_type)
    form = get_form_instance(form_type, request=request) if config else None
    
    # Get user list with filters
    user_list_context = get_user_list_context(request)
    
    # Combine contexts
    context = {
        'form': form,
        'form_title': config.get('title', 'Form') if config else '',
        'form_icon': config.get('icon', 'edit') if config else '',
        'form_type': form_type,
        **user_list_context  # Merge user list context
    }
    
    # Select template based on request type
    if request.headers.get('HX-Request'):
        if 'user_list' in request.GET:  # HTMX request specifically for user list
            template = 'contract/landing/partials/user_list_content.html'
        else:  # HTMX request for form
            template = config['template'] if config else 'contract/landing/partials/default_form.html'
    else:
        template = 'contract/landing/landing_page.html'
    
    return render(request, template, context)


class CustomUserListView(LoginRequiredMixin, ListView):
    model = CustomUser
    template_name = 'users/customuser_list.html'  # main template
    context_object_name = 'users'
    paginate_by = 12
    ordering = ['-date_joined']

    def get_queryset(self):
        queryset = super().get_queryset()
        search_query = self.request.GET.get('q', '')
        filter_id = self.request.GET.get('id', '')
        phone = self.request.GET.get('phone', '')
        sort_by = self.request.GET.get('sort_by', '')
        user_type = self.request.GET.get('user_type', '')
        is_active = self.request.GET.get('is_active', '')

        # Apply search filter
        if search_query:
            queryset = queryset.filter(
                Q(username__icontains=search_query) |
                Q(first_name__icontains=search_query) |
                Q(last_name__icontains=search_query) |
                Q(email__icontains=search_query) |
                Q(phone_number__icontains=search_query)
            )

        # Apply ID filter
        if filter_id:
            try:
                queryset = queryset.filter(id=int(filter_id))
            except ValueError:
                pass  # Ignore invalid ID inputs

        # Apply phone filter
        if phone:
            queryset = queryset.filter(phone_number__icontains=phone)

        # Apply user type filter
        if user_type:
            queryset = queryset.filter(user_type=user_type)

        # Apply active status filter
        if is_active == 'true':
            queryset = queryset.filter(is_active=True)
        elif is_active == 'false':
            queryset = queryset.filter(is_active=False)

        # Apply sorting
        if sort_by:
            sort_options = {
                'name_asc': 'first_name',
                'name_desc': '-first_name',
                'email_asc': 'email',
                'email_desc': '-email',
                'date_asc': 'date_joined',
                'date_desc': '-date_joined',
                'id_asc': 'id',
                'id_desc': '-id',
            }
            ordering = sort_options.get(sort_by, '-date_joined')
            queryset = queryset.order_by(ordering)

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            'search_query': self.request.GET.get('q', ''),
            'filter_id': self.request.GET.get('id', ''),
            'phone': self.request.GET.get('phone', ''),
            'sort_by': self.request.GET.get('sort_by', ''),
            'user_type': self.request.GET.get('user_type', ''),
            'is_active': self.request.GET.get('is_active', ''),
            'view_mode': self.request.GET.get('view', 'card'),  # Default to card view
            'query_string': self.request.GET.urlencode(),
        })

        return context

    def render_to_response(self, context, **response_kwargs):
        if self.request.headers.get('HX-Request'):
            self.template_name = 'users/partials/user_list_rows.html'  # HTMX partial
        return super().render_to_response(context, **response_kwargs)



class CustomUserDetailView(LoginRequiredMixin, DetailView):
    model = CustomUser
    template_name = 'users/customuser_detail.html'

class CustomUserCreateView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
    model = CustomUser
    form_class = CustomUserCreationForm
    template_name = 'users/customuser_form.html'
    success_url = reverse_lazy('customuser_list')

    def test_func(self):
        return self.request.user.is_superuser

class CustomUserUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    model = CustomUser
    form_class = CustomUserChangeForm
    template_name = 'users/customuser_form.html'
    success_url = reverse_lazy('customuser_list')

    def test_func(self):
        return self.request.user.is_superuser


class CustomUserDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = CustomUser
    template_name = 'users/customuser_confirm_delete.html'
    success_url = reverse_lazy('customuser_list')

    def test_func(self):
        return self.request.user.is_superuser

    def delete(self, request, *args, **kwargs):
        try:
            with transaction.atomic():
                # Get the user object first
                self.object = self.get_object()
                
                # Check if user has any protected relationships
                protected_relations = []
                if hasattr(self.object, 'pharmacy_staff_profile'):
                    protected_relations.append('Staff Profile')
                if hasattr(self.object, 'patient_profile'):
                    protected_relations.append('Patient Profile')
                if hasattr(self.object, 'created_staff_profiles'):
                    if self.object.created_staff_profiles.exists():
                        protected_relations.append('Created Staff Records')
                if hasattr(self.object, 'created_patient_profiles'):
                    if self.object.created_patient_profiles.exists():
                        protected_relations.append('Created Patient Records')
                
                if protected_relations:
                    messages.error(
                        request, 
                        f"Cannot delete user. Related records exist: {', '.join(protected_relations)}"
                    )
                    return redirect(self.object.get_absolute_url())
                
                # Store user info for success message
                username = self.object.username
                
                # Perform deletion
                response = super().delete(request, *args, **kwargs)
                
                messages.success(
                    request, 
                    f"User '{username}' and all related data deleted successfully."
                )
                return response
                
        except DatabaseError as e:
            # Handle transaction errors gracefully
            messages.error(
                request, 
                f"Database error while deleting user: {str(e)}. Please try again or contact support."
            )
            logger.error(f"User deletion failed: {str(e)}", exc_info=True)
            return redirect(self.object.get_absolute_url())
            
        except Exception as e:
            # Catch any other unexpected errors
            messages.error(
                request, 
                f"An unexpected error occurred while deleting the user: {str(e)}"
            )
            logger.error(f"Unexpected error in user deletion: {str(e)}", exc_info=True)
            return redirect(self.success_url)

    
# Exporter Views
class ExporterListView(LoginRequiredMixin, ListView):
    model = Exporter
    template_name = 'exporters/exporter_list.html'
    context_object_name = 'exporters'

class ExporterDetailView(LoginRequiredMixin, DetailView):
    model = Exporter
    template_name = 'exporters/exporter_detail.html'

class ExporterCreateView(LoginRequiredMixin, CreateView):
    model = Exporter
    form_class = ExporterForm
    template_name = 'exporters/exporter_form.html'
    success_url = reverse_lazy('exporter_list')

class ExporterUpdateView(LoginRequiredMixin, UpdateView):
    model = Exporter
    form_class = ExporterForm
    template_name = 'exporters/exporter_form.html'
    success_url = reverse_lazy('exporter_list')

class ExporterDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = Exporter
    template_name = 'exporters/exporter_confirm_delete.html'
    success_url = reverse_lazy('exporter_list')

    def test_func(self):
        return self.request.user.is_superuser or self.request.user.user_type == 'HOD'

# WorldMajorRegion Views
class WorldMajorRegionListView(ListView):
    model = WorldMajorRegion
    template_name = 'regions/worldmajorregion_list.html'
    context_object_name = 'major_regions'

class WorldMajorRegionDetailView(DetailView):
    model = WorldMajorRegion
    template_name = 'regions/worldmajorregion_detail.html'

class WorldMajorRegionCreateView(CreateView):
    model = WorldMajorRegion
    form_class = WorldMajorRegionForm
    template_name = 'regions/worldmajorregion_form.html'
    success_url = reverse_lazy('worldmajorregion_list')

class WorldMajorRegionUpdateView(UpdateView):
    model = WorldMajorRegion
    form_class = WorldMajorRegionForm
    template_name = 'regions/worldmajorregion_form.html'
    success_url = reverse_lazy('worldmajorregion_list')

class WorldMajorRegionDeleteView(DeleteView):
    model = WorldMajorRegion
    template_name = 'regions/worldmajorregion_confirm_delete.html'
    success_url = reverse_lazy('worldmajorregion_list')

# WorldSubRegion Views
class WorldSubRegionListView(ListView):
    model = WorldSubRegion
    template_name = 'regions/worldsubregion_list.html'
    context_object_name = 'sub_regions'

class WorldSubRegionDetailView(DetailView):
    model = WorldSubRegion


class WorldSubRegionCreateView(CreateView):
    model = WorldSubRegion
    form_class = WorldSubRegionForm
    template_name = 'regions/worldsubregion_form.html'
    success_url = reverse_lazy('worldsubregion_list')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # context['is_popup'] = self.request.GET.get('_popup', False)
        context['world_major_region_create_url'] = reverse_lazy('worldmajorregion_create')
        return context

class WorldSubRegionUpdateView(UpdateView):
    model = WorldSubRegion
    form_class = WorldSubRegionForm
    template_name = 'regions/worldsubregion_form.html'
    success_url = reverse_lazy('worldsubregion_list')

class WorldSubRegionDeleteView(DeleteView):
    model = WorldSubRegion
    template_name = 'regions/worldsubregion_confirm_delete.html'
    success_url = reverse_lazy('worldsubregion_list')

# Country Views
class CountryListView(ListView):
    model = Country
    template_name = 'countries/country_list.html'
    context_object_name = 'countries'

class CountryDetailView(DetailView):
    model = Country
    template_name = 'countries/country_detail.html'


class CountryCreateView(CreateView):
    model = Country
    form_class = CountryForm
    template_name = 'countries/country_form.html'
    success_url = reverse_lazy('country_list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['world_sub_region_create_url'] = reverse_lazy('worldsubregion_create')
        return context

class CountryUpdateView(UpdateView):
    model = Country
    form_class = CountryForm
    template_name = 'countries/country_form.html'
    success_url = reverse_lazy('country_list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['world_sub_region_create_url'] = reverse_lazy('worldsubregion_create')
        return context


class CountryDeleteView(DeleteView):
    model = Country
    template_name = 'countries/country_confirm_delete.html'
    success_url = reverse_lazy('country_list')

class ContractListViews(LoginRequiredMixin, ListView):
    model = Contract
    template_name = 'contracts/contract_list.html'
    context_object_name = 'contracts'
    paginate_by = 12

    def get_queryset(self):
        # Get the exporter profile associated with the logged-in user
        exporter = get_object_or_404(Exporter, user=self.request.user)
        # Filter contracts by this exporter
        return Contract.objects.filter(exporter=exporter)


class ContractDetailViews(LoginRequiredMixin, DetailView):
    model = Contract
    template_name = 'contracts/contract_detail.html'

class ContractCreateViews(LoginRequiredMixin, CreateView):
    model = Contract
    form_class = ContractForm
    template_name = 'contracts/contract_form.html'
    success_url = reverse_lazy('contract_list')

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        return super().form_valid(form)

class ContractUpdateViews(LoginRequiredMixin, UpdateView):
    model = Contract
    form_class = ContractForm
    template_name = 'contracts/contract_form.html'
    success_url = reverse_lazy('contract_list')

class ContractDeleteViews(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = Contract
    template_name = 'contracts/contract_confirm_delete.html'
    success_url = reverse_lazy('contract_list')

    def test_func(self):
        return self.request.user.is_superuser or self.request.user.user_type == 'HOD'

class ExporterOwnerMixin(UserPassesTestMixin):
    def test_func(self):
        obj = self.get_object()
        return obj.exporter.user == self.request.user or self.request.user.is_superuser

# Views for ContractID
class ContractIDListView(LoginRequiredMixin, ListView):
    model = ContractID
    template_name = 'contracts/contractid_list.html'
    context_object_name = 'contractids'
    paginate_by = 12

    def get_queryset(self):
        return ContractID.objects.filter(exporter__user=self.request.user)

class ContractIDCreateView(LoginRequiredMixin, CreateView):
    model = ContractID
    form_class = ContractIDForm
    template_name = 'contracts/contractid_form.html'
    success_url = reverse_lazy('contractid_list')

    def form_valid(self, form):
        form.instance.exporter = Exporter.objects.get(user=self.request.user)
        return super().form_valid(form)

class ContractIDDetailView(LoginRequiredMixin, ExporterOwnerMixin, DetailView):
    model = ContractID
    template_name = 'contracts/contractid_detail.html'

class ContractIDUpdateView(LoginRequiredMixin, ExporterOwnerMixin, UpdateView):
    model = ContractID
    form_class = ContractIDForm
    template_name = 'contracts/contractid_form.html'
    success_url = reverse_lazy('contractid_list')

class ContractIDDeleteView(LoginRequiredMixin, ExporterOwnerMixin, DeleteView):
    model = ContractID
    template_name = 'contracts/contractid_confirm_delete.html'
    success_url = reverse_lazy('contractid_list')

    def test_func(self):
        obj = self.get_object()
        return (obj.exporter.user == self.request.user) or self.request.user.is_superuser

# Views for CoffeeVariety models
class CoffeeVarietyListView(LoginRequiredMixin, ListView):
    model = CoffeeVariety
    template_name = 'coffee_variety/coffeevariety_list.html'
    context_object_name = 'coffee_variety'
    paginate_by = 12

class CoffeeVarietyCreateView(LoginRequiredMixin, CreateView):
    model = CoffeeVariety
    form_class = CoffeeVarietyForm
    template_name = 'coffee_variety/coffeevariety_form.html'
    success_url = reverse_lazy('coffeevariety_list')

class CoffeeVarietyDetailView(LoginRequiredMixin, DetailView):
    model = CoffeeVariety
    template_name = 'coffee_variety/coffeevariety_detail.html'

class CoffeeVarietyUpdateView(LoginRequiredMixin, UpdateView):
    model = CoffeeVariety
    form_class = CoffeeVarietyForm
    template_name = 'coffee_variety/coffeevariety_form.html'
    success_url = reverse_lazy('coffeevariety_list')

class CoffeeVarietyDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = CoffeeVariety
    template_name = 'coffee_variety/coffeevariety_confirm_delete.html'
    success_url = reverse_lazy('coffeevariety_list')

    def test_func(self):
        return self.request.user.is_superuser or self.request.user.user_type == 'HOD'
    
@login_required(login_url='login')
def index(request):
    # Initialize forms
    contract_form = ContractForm()
    coffee_export_form = CoffeeExportForm()
    exporter_form = ExporterForm()
    country_form = CountryForm()
    major_region_form = WorldMajorRegionForm()
    sub_region_form = WorldSubRegionForm()
    contract_id_form = ContractIDForm()
    quality_control_form = QualityControlForm()
    coffee_variety_form = CoffeeVarietyForm()
    coffee_shipment_form = ShipmentForm()
    create_user_form = CustomUserCreationForm()

    if request.method == 'POST':
        form_type = request.POST.get('form_type')

        # Determine which form to process based on form_type
        if form_type == 'coffee_export':
            coffee_export_form = CoffeeExportForm(request.POST, request.FILES)
            if coffee_export_form.is_valid():
                coffee_export_form.save()
                return JsonResponse({'success': True, 'message': 'SUCCESS! Coffee Export Contract was REGISTERED successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': coffee_export_form.errors})

        elif form_type == 'contract':
            contract_form = ContractForm(request.POST, request.FILES)
            if contract_form.is_valid():
                contract_form.save()
                return JsonResponse({'success': True, 'message': 'Contract saved successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': contract_form.errors})

        elif form_type == 'exporter':
            exporter_form = ExporterForm(request.POST, request.FILES)
            if exporter_form.is_valid():
                exporter_form.save()
                return JsonResponse({'success': True, 'message': 'Exporter saved successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': exporter_form.errors})

        elif form_type == 'country':
            country_form = CountryForm(request.POST, request.FILES)
            if country_form.is_valid():
                country_form.save()
                return JsonResponse({'success': True, 'message': 'Country saved successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': country_form.errors})

        elif form_type == 'major_region':
            major_region_form = WorldMajorRegionForm(request.POST, request.FILES)
            if major_region_form.is_valid():
                major_region_form.save()
                return JsonResponse({'success': True, 'message': 'Major Region saved successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': major_region_form.errors})

        elif form_type == 'sub_region':
            sub_region_form = WorldSubRegionForm(request.POST, request.FILES)
            if sub_region_form.is_valid():
                sub_region_form.save()
                return JsonResponse({'success': True, 'message': 'Sub Region saved successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': sub_region_form.errors})

        elif form_type == 'contract_id':
            contract_id_form = ContractIDForm(request.POST, request.FILES)
            if contract_id_form.is_valid():
                contract_id_form.save()
                return JsonResponse({'success': True, 'message': 'Contract ID saved successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': contract_id_form.errors})

        elif form_type == 'quality_control':
            quality_control_form = QualityControlForm(request.POST, request.FILES)
            if quality_control_form.is_valid():
                quality_control_form.save()
                return JsonResponse({'success': True, 'message': 'Quality Control saved successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': quality_control_form.errors})

        elif form_type == 'coffee_variety':
            coffee_variety_form = CoffeeVarietyForm(request.POST, request.FILES)
            if coffee_variety_form.is_valid():
                coffee_variety_form.save()
                return JsonResponse({'success': True, 'message': 'Coffee Variety saved successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': coffee_variety_form.errors})
        
        elif form_type == 'coffee_shipment':
            coffee_shipment_form = ShipmentForm(request.POST, request.FILES)
            if coffee_shipment_form.is_valid():
                coffee_shipment_form.save()
                return JsonResponse({'success': True, 'message': 'Coffee Shipment saved successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': coffee_shipment_form.errors})

        elif form_type == 'create_user':
            create_user_form = CustomUserCreationForm(request.POST, request.FILES)
            if create_user_form.is_valid():
                create_user_form.save()
                return JsonResponse({'success': True, 'message': 'User created successfully'})
            else:
                return JsonResponse({'success': False, 'errors': create_user_form.errors})
        else:
            return JsonResponse({'success': False, 'message': 'Invalid form type'})

    # Render the index page with all forms
    context = {
        'coffee_export_form': coffee_export_form,
        'contract_form': contract_form,
        'exporter_form': exporter_form,
        'country_form': country_form,
        'major_region_form': major_region_form,
        'sub_region_form': sub_region_form,
        'contract_id_form': contract_id_form,
        'quality_control_form': quality_control_form,
        'coffee_variety_form': coffee_variety_form,
        'coffee_shipment_form': coffee_shipment_form,
        'create_user_form': create_user_form,
    }
    return render(request, "contract/index.html", context)


logger = logging.getLogger(__name__)

@method_decorator(login_required(login_url='login'), name='dispatch')
class IndexView(View):
    template_name = "contract/index.html"

    def get(self, request):
        context = self.get_context_data()
        return render(request, self.template_name, context)

    def post(self, request):
        form_type = request.POST.get('form_type')
        form_class = self.get_form_class(form_type)

        if form_class:
            form = form_class(request.POST, request.FILES)
            if form.is_valid():
                try:
                    instance = form.save()
                    
                    if form_type == 'coffee_export':
                        success_message = 'Coffee Export Contract was registered successfully!'
                        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                            return JsonResponse({
                                'success': True,
                                'message': success_message,
                                'redirect_url': reverse('coffee_export_list')
                            })
                        messages.success(request, success_message)
                        return redirect(reverse('coffee_export_list'))
                    elif form_type == 'create_user':
                        success_message = 'User created successfully'
                        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                            return JsonResponse({'success': True, 'message': success_message})
                        messages.success(request, success_message)
                        return redirect(reverse('customuser_list'))  # Redirect to custom user list
                    
                    success_message = f'{form_type.replace("_", " ").title()} saved successfully!'
                    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                        return JsonResponse({'success': True, 'message': success_message})
                    messages.success(request, success_message)
                    return redirect(reverse('index'))  # Adjust this if you have a specific list view for each form type
                
                except IntegrityError as e:
                    logger.error(f"IntegrityError while saving {form_type}: {str(e)}")
                    error_message = f"A {form_type.replace('_', ' ')} with these details already exists."
                    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                        return JsonResponse({'success': False, 'message': error_message})
                    messages.error(request, error_message)
                except Exception as e:
                    logger.error(f"Unexpected error while saving {form_type}: {str(e)}")
                    error_message = f"An unexpected error occurred while saving the {form_type.replace('_', ' ')}."
                    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                        return JsonResponse({'success': False, 'message': error_message})
                    messages.error(request, error_message)
            else:
                logger.warning(f"Form validation failed for {form_type}: {form.errors}")
                if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                    return JsonResponse({'success': False, 'errors': form.errors})
                for field, errors in form.errors.items():
                    for error in errors:
                        messages.error(request, f"{field}: {error}")
        else:
            logger.warning(f"Invalid form type received: {form_type}")
            if request.headers.get('x-requested-with') == 'XMLHttpRequest':
                return JsonResponse({'success': False, 'message': 'Invalid form type'})
            messages.error(request, 'Invalid form type')

        # If we get here, there was an error, so re-render the form
        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            return JsonResponse({'success': False, 'message': 'Form submission failed. Please check the errors.'})
        context = self.get_context_data()
        return render(request, self.template_name, context)

    def get_context_data(self):
        return {
            'coffee_export_form': CoffeeExportForm(),
            'contract_form': ContractForm(),
            'exporter_form': ExporterForm(),
            'country_form': CountryForm(),
            'major_region_form': WorldMajorRegionForm(),
            'sub_region_form': WorldSubRegionForm(),
            'contract_id_form': ContractIDForm(),
            'quality_control_form': QualityControlForm(),
            'coffee_variety_form': CoffeeVarietyForm(),
            'coffee_shipment_form': ShipmentForm(),
            'create_user_form': CustomUserCreationForm(),
        }

    def get_form_class(self, form_type):
        form_classes = {
            'coffee_export': CoffeeExportForm,
            'contract': ContractForm,
            'exporter': ExporterForm,
            'country': CountryForm,
            'major_region': WorldMajorRegionForm,
            'sub_region': WorldSubRegionForm,
            'contract_id': ContractIDForm,
            'quality_control': QualityControlForm,
            'coffee_variety': CoffeeVarietyForm,
            'coffee_shipment': ShipmentForm,
            'create_user': CustomUserCreationForm,
        }
        return form_classes.get(form_type)

index_view = IndexView.as_view()

# Contract Update View
def update_contract(request, pk):
    contract = get_object_or_404(Contract, pk=pk)
    form = ContractForm(request.POST or None, instance=contract)
    if form.is_valid():
        form.save()
        return redirect('contract_list')
    return render(request, 'contract/components/contract_form.html', {'form': form})

# Contract Delete View
def contract_delete(request, pk):
    contract = get_object_or_404(Contract, pk=pk)
    if request.method == 'POST':
        contract.delete()
        return JsonResponse({'success': True})
    return render(request, 'contract_confirm_delete.html', {'contract': contract})

# Contract Views
# Using CustomView
def contract_detail(request, pk):
    contract = get_object_or_404(Contract, pk=pk)
    return render(request, 'contract/contract_detail.html', {'contract': contract})

# QualityControl Views

class QualityControlListView(LoginRequiredMixin, ListView):
    model = QualityControl
    template_name = 'quality_control/quality_control_list.html'
    context_object_name = 'quality_controls'
    paginate_by = 12

class QualityControlDetailView(LoginRequiredMixin, DetailView):
    model = QualityControl
    template_name = 'quality_control/quality_control_detail.html'
    context_object_name = 'quality_control'

class QualityControlCreateView(LoginRequiredMixin, CreateView):
    model = QualityControl
    form_class = QualityControlForm
    template_name = 'quality_control/quality_control_form.html'
    success_url = reverse_lazy('quality_control_list')

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        # form.instance.contract = contract
        return super().form_valid(form)
    
def quality_control_create(request, contract_id):
    contract = get_object_or_404(Contract, id=contract_id)
    if request.method == 'POST':
        form = QualityControlForm(request.POST)
        if form.is_valid():
            quality_control = form.save(commit=False)
            quality_control.contract = contract
            quality_control.save()
            return redirect('contract_list')
    else:
        form = QualityControlForm(initial={'contract': contract})
    return render(request, 'quality_control/quality_control_form.html', {'form': form, 'contract': contract})

class QualityControlUpdateView(LoginRequiredMixin, UpdateView):
    model = QualityControl
    form_class = QualityControlForm
    template_name = 'quality_control/quality_control_form.html'
    success_url = reverse_lazy('quality_control_list')

class QualityControlDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = QualityControl
    template_name = 'quality_control/quality_control_confirm_delete.html'
    success_url = reverse_lazy('quality_control_list')

    def test_func(self):
        return self.request.user.is_superuser or self.request.user.user_type == 'HOD'

@login_required
def check_quality_control(request):
    contract_id = request.GET.get('contract_id')
    contract = get_object_or_404(Contract, id=contract_id)
    qc = QualityControl.objects.filter(contract=contract).first()
    if qc:
        return JsonResponse({
            'exists': True,
            'edit_url': reverse('qc_edit', args=[qc.id])
        })
    return JsonResponse({'exists': False})

# quality_control_form is defined later with contract_id parameter

@login_required
def quality_control_create_ajax(request):
    if request.method == 'POST':
        form = QualityControlForm(request.POST)
        if form.is_valid():
            qc = form.save(commit=False)
            qc.created_by = request.user
            qc.save()
            return JsonResponse({'success': True, 'message': 'Quality Control created successfully.'})
    return JsonResponse({'success': False, 'errors': form.errors})


# Views for CoffeeVariety models
class ShipmentListView(LoginRequiredMixin, ListView):
    model = Shipment
    template_name = 'shipment/shipment_list.html'
    context_object_name = 'shipment'
    paginate_by = 12

class ShipmentCreateView(LoginRequiredMixin, CreateView):
    model = Shipment
    form_class = ShipmentForm
    template_name = 'shipment/shipment_form.html'
    success_url = reverse_lazy('shipment_list')

class ShipmentDetailView(LoginRequiredMixin, DetailView):
    model = Shipment
    template_name = 'shipment/shipment_detail.html'

class ShipmentUpdateView(LoginRequiredMixin, UpdateView):
    model = Shipment
    form_class = ShipmentForm
    template_name = 'shipment/shipment_form.html'
    success_url = reverse_lazy('shipment_list')

class ShipmentDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = Shipment
    template_name = 'shipment/shipment_confirm_delete.html'
    success_url = reverse_lazy('shipment_list')

    def test_func(self):
        return self.request.user.is_superuser or self.request.user.user_type == 'HOD'
    

def home(request):
    return render(request, "contract/home.html")



# User Management Views - Using Django-Allauth

class CustomLoginView(LoginView):
    """Custom login view using django-allauth"""
    template_name = 'account/login.html'
    redirect_authenticated_user = True

class CustomLogoutView(LogoutView):
    """Custom logout view"""
    next_page = 'account_login'

class UserManagementView(UserPassesTestMixin, TemplateView):
    """User management dashboard using django-allauth admin"""
    template_name = 'contract/user_management.html'

    def test_func(self):
        return self.request.user.is_superuser or self.request.user.user_type in ['ADMIN', 'HOD']

    def handle_no_permission(self):
        messages.error(self.request, 'You do not have permission to access user management.')
        return redirect('index')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update({
            'users': CustomUser.objects.all().order_by('-date_joined'),
            'total_users': CustomUser.objects.count(),
            'active_users': CustomUser.objects.filter(is_active=True).count(),
            'admin_users': CustomUser.objects.filter(user_type='ADMIN').count(),
            'staff_users': CustomUser.objects.filter(user_type='STAFF').count(),
        })
        return context

def contract_cards_list(request):
    contracts = Contract.objects.all()
    return render(request, 'contract/components/contract_card_list.html', {'contracts': contracts})

@login_required(login_url='login')
def contract_list(request):
    # Get search filters from the request
    contract_id = request.GET.get('id')
    year = request.GET.get('year')
    month = request.GET.get('month')
    contract_status = request.GET.get('contract_status')
    exporter_name = request.GET.get('exporter')
    farmer_group = request.GET.get('farmer_group')
    country = request.GET.get('country')
    
    # Check if the user is an admin (either staff or superuser)
    if request.user.is_staff or request.user.is_superuser:
        contracts = Contract.objects.all()  # Admin sees all contracts
    else:
        contracts = Contract.objects.filter(exporter__user=request.user)  # Regular users see only their own contracts

    # Apply additional filters
    if contract_id:
        contracts = contracts.filter(id=contract_id)
    
    if year:
        contracts = contracts.filter(shipment_date__year=year)
    
    if month:
        contracts = contracts.filter(shipment_date__month=month)
    
    if exporter_name:
        contracts = contracts.filter(exporter__exporter_name__icontains=exporter_name)
    
    if farmer_group:
        contracts = contracts.filter(farmer_group_name__icontains=farmer_group)
    
    if country:
        contracts = contracts.filter(member_country__country_name__icontains=country)

    if contract_status:
        contracts = contracts.filter(contract_status__icontains=contract_status)    

    # Set up pagination
    paginator = Paginator(contracts, 12)  # Show 12 contracts per page
    page_number = request.GET.get('page')  # Get the page number from the request
    page_obj = paginator.get_page(page_number)

    # Pass the filtered contracts and pagination object to the template
    context = {
        'contracts': contracts,  # Full queryset of contracts
        'page_obj': page_obj,    # Paginated contracts
    }

    return render(request, 'contract/components/contract_card_list.html', context)


@login_required(login_url='login')
def qc_verified_list(request):
    contract_id = request.GET.get('id')
    year = request.GET.get('year')
    month = request.GET.get('month')
    exporter = request.GET.get('exporter')
    farmer_group = request.GET.get('farmer_group')
    country = request.GET.get('country')
    
    contracts = Contract.objects.all()
    qc = QualityControl.objects.all()
    
    if contract_id:
        contracts = contracts.filter(id=contract_id)
    
    if year:
        contracts = contracts.filter(date_of_contract__year=year)
    
    if month:
        contracts = contracts.filter(date_of_contract__month=month)
    
    if exporter:
        contracts = contracts.filter(exporter__exporter_name__icontains=exporter)
    
    if farmer_group:
        contracts = contracts.filter(farmer_group_name__icontains=farmer_group)
    
    if country:
        contracts = contracts.filter(country__country_name__icontains=country)
    
    # Set up pagination
    paginator = Paginator(contracts, 10)  # Show 10 contracts per page
    page_number = request.GET.get('page')  # Get the page number from request
    page_obj = paginator.get_page(page_number)

    context = {
        'contracts': contracts,  # Pass the contracts to the template
        'qc': qc, # Pass the qc to the template
        'page_obj': page_obj,
    }
    
    return render(request, 'contract/components/qc_verified_list.html', context)


@login_required(login_url='login')
def contract_list_view(request):
    query = request.GET.get('q')
    contracts = Contract.objects.all()

    if query:
        contracts = contracts.filter(
            Q(contract_name__icontains=query) |  # Search by contract name
            Q(id__icontains=query)               # Search by contract ID
        )
    
    context = {
        'contracts': contracts,
    }
    return render(request, 'your_template.html', context)

@login_required(login_url='login')
def contract_form_view(request):
    if request.method == 'POST':
        form = ContractForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('success_url')  # Replace with your success URL
    else:
        form = ContractForm()
    return render(request, 'contract/contract_form.html', {'form': form})

@login_required(login_url='login')
def fetch_new_contract_reg_form(request):
    # Load the HTML file from the components folder
    form = ContractForm()
    template = get_template('contract/fetch_new_contract_reg_form.html')
    context = {
        'form': form,
    }
    content = template.render(context)

    # Return the HTML content as a response
    return HttpResponse(content)

class ContractListView(ListView):
    model = Contract
    template_name = 'contract/contract_list.html'
    context_object_name = 'contracts'

class ContractDetailView(DetailView):
    model = Contract
    template_name = 'contract/contract_detail.html'
    context_object_name = 'contract'

class ContractCreateView(CreateView):
    model = Contract
    form_class = ContractForm
    template_name = 'contract/contract_form.html'
    success_url = reverse_lazy('contract_list')

class ContractUpdateView(UpdateView):
    model = Contract
    form_class = ContractForm
    template_name = 'contract/contract_form.html'
    success_url = reverse_lazy('contract_list')

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"Contract '{self.object}' was saved successfully!")
        return response

class ContractDeleteView(DeleteView):
    model = Contract
    template_name = 'contract/contract_confirm_delete.html'
    success_url = reverse_lazy('contract_list')

# Major Reqions

def region_list(request):
    regions = WorldMajorRegion.objects.all()
    return render(request, 'contract/includes/htmx/region/major/region_list.html', {'regions': regions})

def region_create(request):
    if request.method == 'POST':
        form = WorldMajorRegionForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('region_list')
    else:
        form = WorldMajorRegionForm()
    return render(request, 'contract/includes/htmx/region/major/region_form.html', {'form': form})

def region_update(request, pk):
    region = get_object_or_404(WorldMajorRegion, pk=pk)
    if request.method == 'POST':
        form = WorldMajorRegionForm(request.POST, instance=region)
        if form.is_valid():
            form.save()
            return redirect('region_list')
    else:
        form = WorldMajorRegionForm(instance=region)
    return render(request, 'contract/includes/htmx/region/major/region_form.html', {'form': form})

def region_delete(request, pk):
    region = get_object_or_404(WorldMajorRegion, pk=pk)
    if request.method == 'POST':
        region.delete()
        return redirect('region_list')
    return render(request, 'contract/includes/htmx/region/major/region_confirm_delete.html', {'region': region})

# End of Major Region

# Sub Regions
def sub_region_list(request):
    subregions = WorldSubRegion.objects.all()
    return render(request, 'contract/includes/htmx/region/sub/sub_region_list.html', {'subregions': subregions})

# fetch_subregion_form is defined later with form context

def sub_region_create(request):
    if request.method == 'POST':
        form = WorldSubRegionForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('sub_region_list')
    else:
        form = WorldSubRegionForm()
    return render(request, 'contract/includes/htmx/region/sub/sub_region_form.html', {'form': form})

def sub_region_update(request, pk):
    subregion = get_object_or_404(WorldSubRegion, pk=pk)
    if request.method == 'POST':
        form = WorldSubRegionForm(request.POST, instance=subregion)
        if form.is_valid():
            form.save()
            return redirect('sub_region_list')
    else:
        form = WorldSubRegionForm(instance=subregion)
    return render(request, 'contract/includes/htmx/region/sub/sub_region_form.html', {'form': form})

def sub_region_delete(request, pk):
    subregion = get_object_or_404(WorldSubRegionForm, pk=pk)
    if request.method == 'POST':
        subregion.delete()
        return redirect('sub_region_list')
    return render(request, 'contract/includes/htmx/region/sub/sub_region_confirm_delete.html', {'subregion': subregion})

# End of Sub Region

def country_list(request):
    countries = Country.objects.all()
    return render(request, 'contract/includes/htmx/country/country_list.html', {'countries': countries})

def country_create(request):
    if request.method == 'POST':
        form = CountryForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('country')
    else:
        form = CountryForm()
    return render(request, 'contract/includes/htmx/country/country_create.html', {'form': form})
# Exporter
def exporter_list(request):
    exporters = Exporter.objects.all()
    context = {
        'exporters': exporters,
    }
    return render(request, 'exporters/exporter_list.html', context)

def coffee_variety_list(request):
    varieties = CoffeeVariety.objects.all()
    context = {
        'varities': varieties,
    }
    return render(request, 'contract/components/coffee_variety_list.html', context)

def quality_control_list(request):
    assessments = QualityControl.objects.all()
    context = {
        'assessments': assessments,
    }
    return render(request, 'contract/qc/quality_control_list.html', context)

def exporter_create(request):
    if request.method == 'POST':
        form = ExporterForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            return redirect('exporter_list')
    else:
        form = ExporterForm()
    return render(request, 'contract/includes/htmx/exporter/exporter_form.html', {'form': form})

def fetch_exporter_form(request):
    # Load the HTML file from the components folder
    form = ExporterForm()
    template = get_template('contract/includes/htmx/exporter/fetch_exporter_form.html')
    context = {
        'form': form,
    }
    content = template.render(context)

    # Return the HTML content as a response
    return HttpResponse(content)

def fetch_region_form(request):
    # Load the HTML file from the components folder
    form = WorldMajorRegionForm()
    template = get_template('contract/includes/htmx/region/major/fetch_region_form.html')
    context = {
        'form': form,
    }
    content = template.render(context)

    # Return the HTML content as a response
    return HttpResponse(content)

def fetch_subregion_form(request):
    # Load the HTML file from the components folder
    form = WorldSubRegionForm()
    template = get_template('contract/includes/htmx/region/sub/fetch_subregion_form.html')
    context = {
        'form': form,
    }
    content = template.render(context)

    # Return the HTML content as a response
    return HttpResponse(content)

def exporter_update(request, pk):
    exporter = get_object_or_404(Exporter, pk=pk)
    if request.method == 'POST':
        form = ExporterForm(request.POST, request.FILES, instance=exporter)
        if form.is_valid():
            form.save()
            return redirect('exporter_list')
    else:
        form = ExporterForm(instance=exporter)
    return render(request, 'contract/includes/htmx/exporter/exporter_form.html', {'form': form})

def exporter_delete(request, pk):
    exporter = get_object_or_404(ExporterForm, pk=pk)
    if request.method == 'POST':
        exporter.delete()
        return redirect('exporter_list')
    return render(request, 'contract/includes/htmx/exporter/exporter_confirm_delete.html', {'exporter': exporter})

# End of Exporter

def quality_control_form(request, contract_id):
    contract = get_object_or_404(Contract, id=contract_id)
    if request.method == "POST":
        form = QualityControlForm(request.POST)
        if form.is_valid():
            quality_control = form.save(commit=False)
            quality_control.contract = contract
            quality_control.save()
            return JsonResponse({'success': True})
    else:
        form = QualityControlForm(initial={'contract': contract})

    context = {'form': form, 'contract': contract}
    return render(request, 'contract/includes/qc_form.html', context)

# Custom authentication views removed - using django-allauth


@login_required
def change_contract_status(request, pk, status):
    contract = get_object_or_404(Contract, pk=pk)
    if status in dict(Contract.ContractStatus.choices):
        contract.contract_status = status
        contract.save()
        messages.success(request, f'Contract status changed to {contract.get_contract_status_display()}!')
    else:
        messages.error(request, 'Invalid status selected.')
    return redirect('contract_detail', pk=pk)


def request_contract_approval(request, contract_id):
    contract = get_object_or_404(Contract, pk=contract_id)
    contract.contract_status = Contract.ContractStatus.REQUESTED
    contract.save()

    recipients = ['rbauge@cic.org.pg', 'tkasi@cic.org.pg', 'rmuritawa@cic.org.pg']
    subject = f"Contract {contract.cic_contract_number} Requested for Approval"
    message = f"The contract {contract.cic_contract_number} by {contract.exporter.exporter_name} is now requested for export approval."
    send_mail(subject, message, 'rigobauge@gmail.com', recipients)

    return redirect(reverse('contract_detail', args=[contract.id]))


def approve_contract(request, contract_id):
    contract = get_object_or_404(Contract, pk=contract_id)
    contract.contract_status = Contract.ContractStatus.APPROVED
    contract.save()

    recipients = [contract.exporter.exporter_email, 'rbauge@cic.org.pg',]
    # subject = f"Contract {contract.contractid} Approved"
    subject = f"Contract {contract} Approved"
    contract_detail_url = request.build_absolute_uri(reverse('contract_detail', args=[contract_id]))

    # Render the HTML email template with context
    html_content = render_to_string('emails/contract_approval_email.html', {
        'contract': contract,
        'contract_detail_url': contract_detail_url,
    })

    # Send the email
    msg = EmailMultiAlternatives(subject, '', settings.DEFAULT_FROM_EMAIL, recipients)
    msg.attach_alternative(html_content, "text/html")
    msg.send()

    # Redirect to the contract detail page with success parameter
    return redirect(f'{reverse("contract_detail", args=[contract_id])}?success=true')

def email_view(request, pk):
    contract = get_object_or_404(Contract, pk=pk)
    return render(request, "emails/contract_approval_email.html", {'contract': contract})


# CoffeeExportListView is defined later with full features

class CoffeeExportDetailView(DetailView):
    model = CoffeeExport
    template_name = 'coffee_exports/coffee_export_detail.html'
    context_object_name = 'export'


class CoffeeExportRedirectView(RedirectView):
    permanent = True
    
    def get_redirect_url(self, *args, **kwargs):
        return reverse_lazy('coffee_export_list')

class CoffeeExportCreateView(LoginRequiredMixin, SuccessMessageMixin, CreateView):
    model = CoffeeExport
    form_class = CoffeeExportForm
    template_name = 'coffee_exports/coffee_export_form.html'
    success_url = reverse_lazy('coffee_export_list')
    success_message = "Coffee Export Contract was registered successfully!"

    def form_valid(self, form):
        response = super().form_valid(form)
        if self.request.headers.get('x-requested-with') == 'XMLHttpRequest':
            messages.success(self.request, self.success_message)
            html = render_to_string('coffee_exports/messages.html', {'messages': messages.get_messages(self.request)})
            return JsonResponse({'success': True, 'html': html})
        return response

    def form_invalid(self, form):
        response = super().form_invalid(form)
        if self.request.headers.get('x-requested-with') == 'XMLHttpRequest':
            html = render_to_string('coffee_exports/form_errors.html', {'form': form})
            return JsonResponse({'success': False, 'html': html})
        return response

class CoffeeExportUpdateView(LoginRequiredMixin, UpdateView):
    model = CoffeeExport
    form_class = CoffeeExportForm
    template_name = 'coffee_exports/coffee_export_form.html'
    success_url = reverse_lazy('coffee_export_list')

class CoffeeExportDeleteView(LoginRequiredMixin, DeleteView):
    model = CoffeeExport
    template_name = 'coffee_exports/coffee_export_confirm_delete.html'
    success_url = reverse_lazy('coffee_export_list')


class CoffeeExportListView(LoginRequiredMixin, ListView):
    model = CoffeeExport
    template_name = 'coffee_exports/coffee_export_list.html'
    context_object_name = 'coffee_exports'
    paginate_by = 12
    login_url = 'account_login'

    def get_queryset(self):
        # Check if the user is an admin (either staff or superuser)
        if self.request.user.is_staff or self.request.user.is_superuser:
            queryset = CoffeeExport.objects.all()  # Admin sees all coffee exports
        else:
            queryset = CoffeeExport.objects.filter(exporter__user=self.request.user)  # Regular users see only their own coffee exports

        # Get search filters from the request
        contract_id = self.request.GET.get('id')
        year = self.request.GET.get('year')
        month = self.request.GET.get('month')
        status = self.request.GET.get('status')
        exporter_name = self.request.GET.get('exporter')
        farmer = self.request.GET.get('farmer')
        country = self.request.GET.get('country')
        proforma_type = self.request.GET.get('proforma_type')

        # Apply filters
        if contract_id:
            queryset = queryset.filter(id=contract_id)  # Changed to exact match
        if year:
            queryset = queryset.filter(date_of_contract__year=year)
        if month:
            queryset = queryset.filter(date_of_contract__month=month)
        if status:
            queryset = queryset.filter(status__icontains=status)
        if exporter_name:
            queryset = queryset.filter(exporter__exporter_name__icontains=exporter_name)
        if farmer:
            queryset = queryset.filter(farmer__icontains=farmer)
        if country:
            queryset = queryset.filter(country_of_destination__country_name__icontains=country)
        if proforma_type:
            queryset = queryset.filter(proforma_type=proforma_type)

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['filter_params'] = self.request.GET.copy()
        return context


class CoffeeExportViewSet(viewsets.ModelViewSet):
    queryset = CoffeeExport.objects.all()
    serializer_class = CoffeeExportSerializer

    def perform_create(self, serializer):
        serializer.save()

    def perform_update(self, serializer):
        instance = self.get_object()
        if not instance.can_be_edited:
            return Response({"detail": "This contract cannot be edited."}, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.status != 'DRAFT':
            return Response({"detail": "Only draft contracts can be deleted."}, status=status.HTTP_400_BAD_REQUEST)
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=['post'])
    def submit(self, request, pk=None):
        coffee_export = self.get_object()
        if coffee_export.status != 'DRAFT':
            return Response({"detail": "Only draft contracts can be submitted."}, status=status.HTTP_400_BAD_REQUEST)
        coffee_export.status = 'SUBMITTED'
        coffee_export.save()
        return Response({"detail": "Contract submitted successfully."})

    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        coffee_export = self.get_object()
        if coffee_export.status != 'SUBMITTED':
            return Response({"detail": "Only submitted contracts can be approved."}, status=status.HTTP_400_BAD_REQUEST)
        coffee_export.status = 'APPROVED'
        coffee_export.save()
        return Response({"detail": "Contract approved successfully."})

    @action(detail=True, methods=['post'])
    def reject(self, request, pk=None):
        coffee_export = self.get_object()
        if coffee_export.status != 'SUBMITTED':
            return Response({"detail": "Only submitted contracts can be rejected."}, status=status.HTTP_400_BAD_REQUEST)
        coffee_export.status = 'REJECTED'
        coffee_export.save()
        return Response({"detail": "Contract rejected successfully."})

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        coffee_export = self.get_object()
        if coffee_export.status in ['APPROVED', 'REJECTED']:
            return Response({"detail": "Approved or rejected contracts cannot be cancelled."}, status=status.HTTP_400_BAD_REQUEST)
        coffee_export.status = 'CANCELLED'
        coffee_export.save()
        return Response({"detail": "Contract cancelled successfully."})


# QcVerifiedContractListView is defined later with updated filtering logic
# (using 'id' instead of 'contract_id' for primary key search)

class _QcVerifiedContractListView_OLD(LoginRequiredMixin, ListView):
    # This is the old version - keeping for reference but not used
    model = QcVerifiedContract
    template_name = 'qc_verified_contracts/qc_verified_contract_list.html'
    context_object_name = 'qc_verified_contracts'
    paginate_by = 12
    login_url = 'login'

    def get_queryset(self):
        # Check if the user is an admin (either staff or superuser)
        if self.request.user.is_staff or self.request.user.is_superuser:
            queryset = QcVerifiedContract.objects.all()  # Admin sees all contracts
        else:
            queryset = QcVerifiedContract.objects.filter(exporter__user=self.request.user)  # Regular users see only their own contracts

        # Get search filters from the request
        contract_id = self.request.GET.get('contract_id')
        year = self.request.GET.get('year')
        month = self.request.GET.get('month')
        status = self.request.GET.get('status')
        exporter_name = self.request.GET.get('exporter')
        buyer = self.request.GET.get('buyer')
        country = self.request.GET.get('country')
        proforma_type = self.request.GET.get('proforma_type')
        coffee_grade = self.request.GET.get('coffee_grade')

        # Apply filters
        if contract_id:
            queryset = queryset.filter(contract_id__icontains=contract_id)
        if year:
            queryset = queryset.filter(date_of_contract__year=year)
        if month:
            queryset = queryset.filter(date_of_contract__month=month)
        if status:
            queryset = queryset.filter(status__icontains=status)
        if exporter_name:
            queryset = queryset.filter(exporter__exporter_name__icontains=exporter_name)
        if buyer:
            queryset = queryset.filter(buyer__icontains=buyer)
        if country:
            queryset = queryset.filter(country_of_destination__country_name__icontains=country)
        if proforma_type:
            queryset = queryset.filter(proforma_type=proforma_type)
        if coffee_grade:
            queryset = queryset.filter(coffee_grade=coffee_grade)

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['filter_params'] = self.request.GET.copy()
        return context


class QcVerifiedCoffeeExportViewSet(viewsets.ModelViewSet):
    queryset = QcVerifiedContract.objects.all()
    serializer_class = QcVerifiedCoffeeExportSerializer

    def perform_create(self, serializer):
        serializer.save()

    def perform_update(self, serializer):
        instance = self.get_object()
        if not instance.can_be_edited:
            return Response({"detail": "This contract cannot be edited."}, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.status != 'DRAFT':
            return Response({"detail": "Only draft contracts can be deleted."}, status=status.HTTP_400_BAD_REQUEST)
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=['post'])
    def submit(self, request, pk=None):
        coffee_export = self.get_object()
        if coffee_export.status != 'DRAFT':
            return Response({"detail": "Only draft contracts can be submitted."}, status=status.HTTP_400_BAD_REQUEST)
        coffee_export.status = 'SUBMITTED'
        coffee_export.save()
        return Response({"detail": "Contract submitted successfully."})

    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        coffee_export = self.get_object()
        if coffee_export.status != 'SUBMITTED':
            return Response({"detail": "Only submitted contracts can be approved."}, status=status.HTTP_400_BAD_REQUEST)
        coffee_export.status = 'APPROVED'
        coffee_export.save()
        return Response({"detail": "Contract approved successfully."})

    @action(detail=True, methods=['post'])
    def reject(self, request, pk=None):
        coffee_export = self.get_object()
        if coffee_export.status != 'SUBMITTED':
            return Response({"detail": "Only submitted contracts can be rejected."}, status=status.HTTP_400_BAD_REQUEST)
        coffee_export.status = 'REJECTED'
        coffee_export.save()
        return Response({"detail": "Contract rejected successfully."})

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        coffee_export = self.get_object()
        if coffee_export.status in ['APPROVED', 'REJECTED']:
            return Response({"detail": "Approved or rejected contracts cannot be cancelled."}, status=status.HTTP_400_BAD_REQUEST)
        coffee_export.status = 'CANCELLED'
        coffee_export.save()
        return Response({"detail": "Contract cancelled successfully."})
    

class QcVerifiedContractListView(LoginRequiredMixin, ListView):
    model = QcVerifiedContract
    template_name = 'qc_verified_contracts/qc_verified_contract_list.html'
    context_object_name = 'contracts'
    paginate_by = 12
    login_url = 'login'

    def get_queryset(self):
        queryset = QcVerifiedContract.objects.all()

        # Check if the user is an admin (either staff or superuser)
        if not self.request.user.is_staff and not self.request.user.is_superuser:
            queryset = queryset.filter(exporter__user=self.request.user)

        # Get search filters from the request
        contract_id = self.request.GET.get('id')  # Use 'id' to search by primary key
        year = self.request.GET.get('year')
        month = self.request.GET.get('month')
        status = self.request.GET.get('status')
        exporter_name = self.request.GET.get('exporter')
        buyer = self.request.GET.get('buyer')
        country = self.request.GET.get('country')
        proforma_type = self.request.GET.get('proforma_type')
        coffee_grade = self.request.GET.get('coffee_grade')

        # Apply filters
        if contract_id:
            queryset = queryset.filter(id=contract_id)  # Exact match for primary key
        if year:
            queryset = queryset.filter(date_of_contract__year=year)
        if month:
            queryset = queryset.filter(date_of_contract__month=month)
        if status:
            queryset = queryset.filter(status__icontains=status)
        if exporter_name:
            queryset = queryset.filter(exporter__exporter_name__icontains=exporter_name)
        if buyer:
            queryset = queryset.filter(buyer__icontains=buyer)
        if country:
            queryset = queryset.filter(country_of_destination__country_name__icontains=country)
        if proforma_type:
            queryset = queryset.filter(proforma_type=proforma_type)
        if coffee_grade:
            queryset = queryset.filter(coffee_grade=coffee_grade)

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['filter_params'] = self.request.GET.copy()
        return context
    
    
class QcVerifiedContractDetailView(LoginRequiredMixin, DetailView):
    model = QcVerifiedContract
    template_name = 'qc_verified_contracts/qc_verified_contract_detail.html'
    context_object_name = 'contract'


class QcVerifiedContractCreateView(LoginRequiredMixin, CreateView):
    model = QcVerifiedContract
    form_class = QcVerifiedContractForm
    template_name = 'qc_verified_contracts/qc_verified_contract_form.html'
    success_url = reverse_lazy('qc_verified_contract_list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['user'] = self.request.user
        return context

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        form.instance.exporter = self.request.user.exporter_profile
        response = super().form_valid(form)
        if self.request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({
                'success': True,
                'message': 'QC Verified Contract created successfully.'
            })
        return response

    def form_invalid(self, form):
        if self.request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({
                'success': False,
                'errors': form.errors
            })
        return super().form_invalid(form)

    
class QcVerifiedContractUpdateView(LoginRequiredMixin, UpdateView):
    model = QcVerifiedContract
    form_class = QcVerifiedContractForm
    template_name = 'qc_verified_contracts/qc_verified_contract_form.html'
    success_url = reverse_lazy('qc_verified_contract_list')

    def form_valid(self, form):
        response = super().form_valid(form)
        if self.request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({
                'success': True,
                'message': 'QC Verified Contract updated successfully.'
            })
        return response

    def form_invalid(self, form):
        if self.request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({
                'success': False,
                'errors': form.errors
            })
        return super().form_invalid(form)
    

class QcVerifiedContractDeleteView(DeleteView):
    model = QcVerifiedContract
    template_name = 'qc_verified_contracts/qc_verified_contract_confirm_delete.html'
    success_url = reverse_lazy('qc_verified_contract_list')

    def form_invalid(self, form):
        if self.request.is_ajax():
            return JsonResponse({
                'success': False,
                'errors': form.errors
            })
        return super().form_invalid(form)

def qc_verified_contract_form(request, pk=None):
    if pk:
        contract = get_object_or_404(QcVerifiedContract, pk=pk)
        form = QcVerifiedContractForm(instance=contract)
    else:
        form = QcVerifiedContractForm()

    if request.method == 'POST':
        if pk:
            form = QcVerifiedContractForm(request.POST, instance=contract)
        else:
            form = QcVerifiedContractForm(request.POST)

        if form.is_valid():
            form.save()
            return JsonResponse({'success': True})
        else:
            return JsonResponse({'success': False, 'errors': form.errors})

    context = {'form': form}
    html_form = render_to_string('qc_verified_contracts/qc_verified_contract_form.html', context, request=request)
    return JsonResponse({'html_form': html_form})


class DashboardView(TemplateView):
    template_name = 'contract/dashboard/dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # Coffee Grade Distribution
        context['grade_data'] = QcVerifiedContract.objects.values('coffee_grade').annotate(count=Count('id'))
        
        # Bags by Country
        context['bags_data'] = QcVerifiedContract.objects.values('country__country_name').annotate(total_bags=Sum('quantity_in_bags'))
        
        # FOB Price vs Exchange Rate
        context['fob_exchange_data'] = QcVerifiedContract.objects.values('month_of_export').annotate(
            avg_fob=Avg('fob_price_pgk'),
            avg_exchange=Avg('exchange_rate')
        ).order_by('month_of_export')
        
        # Processing Methods Distribution
        context['processing_data'] = QcVerifiedContract.objects.exclude(processing_method__isnull=True).values('processing_method').annotate(count=Count('id'))
        
        # Shipment Mode Distribution
        context['shipment_mode_data'] = QcVerifiedContract.objects.values('shipment_mode').annotate(count=Count('id'))
        
        # Contract Status Overview
        context['status_data'] = QcVerifiedContract.objects.values('status').annotate(count=Count('id'))

        # New statistics
        context['total_contracts'] = QcVerifiedContract.objects.count()
        context['total_bags'] = QcVerifiedContract.objects.aggregate(Sum('quantity_in_bags'))['quantity_in_bags__sum'] or 0
        context['total_fob_value'] = QcVerifiedContract.objects.aggregate(Sum('fob_price_pgk'))['fob_price_pgk__sum'] or 0
        
        # Get the current year
        current_year = datetime.now().year

        # Generate monthly data for the entire year
        monthly_data = []
        for month in range(1, 13):
            date = datetime(current_year, month, 1)
            monthly_avg = QcVerifiedContract.objects.filter(
                date_of_contract__year=current_year,
                date_of_contract__month=month
            ).aggregate(
                avg_exchange=Avg('exchange_rate'),
                avg_fob=Avg('fob_price_pgk')
            )
            monthly_data.append({
                'month': date.strftime('%b'),
                'avg_exchange': monthly_avg['avg_exchange'] or 0,
                'avg_fob': monthly_avg['avg_fob'] or 0
            })
        
        # Highest vs Lowest FOB
        fob_extremes = QcVerifiedContract.objects.aggregate(
            highest_fob=Max('fob_price_pgk'),
            lowest_fob=Min('fob_price_pgk')
        )
        context['highest_fob'] = fob_extremes['highest_fob']
        context['lowest_fob'] = fob_extremes['lowest_fob']

        context['monthly_data'] = monthly_data
        
        return context


class DashboardView2(TemplateView):
    template_name = 'contract/dashboard/dashboard2.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # Get filter parameters from request
        year = self.request.GET.get('year')
        month = self.request.GET.get('month')
        
        # Base queryset
        queryset = QcVerifiedContract.objects.all()
        
        # Apply filters if provided
        if year:
            queryset = queryset.filter(year=year)
        if month:
            queryset = queryset.filter(month=month)
        
        # Prepare data for charts
        context['grade_data'] = queryset.values('coffee_grade').annotate(count=Count('id'))
        context['bags_data'] = queryset.values('country__country_name').annotate(total_bags=Sum('quantity_in_bags'))
        context['fob_exchange_data'] = queryset.values('month_of_export').annotate(
            avg_fob=Avg('fob_price_pgk'),
            avg_exchange=Avg('exchange_rate')
        ).order_by('month_of_export')
        context['processing_data'] = queryset.exclude(processing_method__isnull=True).values('processing_method').annotate(count=Count('id'))
        context['shipment_mode_data'] = queryset.values('shipment_mode').annotate(count=Count('id'))
        context['status_data'] = queryset.values('status').annotate(count=Count('id'))
        
        # Calculate statistics
        context['total_contracts'] = queryset.count()
        context['total_bags'] = queryset.aggregate(Sum('quantity_in_bags'))['quantity_in_bags__sum'] or 0
        context['total_fob_value'] = queryset.aggregate(Sum('fob_price_pgk'))['fob_price_pgk__sum'] or 0
        
        # Get available years and months for filtering
        context['available_years'] = QcVerifiedContract.objects.values_list('year', flat=True).distinct().order_by('-year')
        context['available_months'] = range(1, 13)
        
        return context


def dashboard_data_api(request):
    year = request.GET.get('year')
    month = request.GET.get('month')
    
    queryset = QcVerifiedContract.objects.all()
    
    if year:
        queryset = queryset.filter(created__year=year)
    if month:
        queryset = queryset.filter(created__month=month)
    
    data = {
        'grade_data': list(queryset.values('coffee_grade').annotate(count=Count('id'))),
        'bags_data': list(queryset.values('country__country_name').annotate(total_bags=Sum('quantity_in_bags'))),
        'fob_exchange_data': list(queryset.annotate(month=TruncMonth('month_of_export')).values('month').annotate(
            avg_fob=Avg('fob_price_pgk'),
            avg_exchange=Avg('exchange_rate')
        ).order_by('month')),
        'processing_data': list(queryset.exclude(processing_method__isnull=True).values('processing_method').annotate(count=Count('id'))),
        'shipment_mode_data': list(queryset.values('shipment_mode').annotate(count=Count('id'))),
        'status_data': list(queryset.values('status').annotate(count=Count('id'))),
        'total_contracts': queryset.count(),
        'total_bags': queryset.aggregate(Sum('quantity_in_bags'))['quantity_in_bags__sum'] or 0,
        'total_fob_value': queryset.aggregate(Sum('fob_price_pgk'))['fob_price_pgk__sum'] or 0,
    }
    
    return JsonResponse(data)


def multi_form_view(request):
    user_form = CustomUserCreationForm()
    exporter_form = ExporterForm()
    return render(request, 'contract/multi_form_page.html', {
        'user_form': user_form,
        'exporter_form': exporter_form
    })



@require_http_methods(["POST"])
def create_exporter(request):
    form = ExporterForm(request.POST, request.FILES)
    if form.is_valid():
        exporter = form.save()
        # Return the form with success message
        return render(request, 'contract/exporter_form.html', {
            'exporter_form': ExporterForm(),
            'success_message': 'Exporter created successfully!'
        })
    return render(request, 'contract/exporter_form.html', {
        'exporter_form': form
    })

# Additional views for specific model operations


@login_required
def exporter_list_view(request):
    exporters = Exporter.objects.active()  # Using the custom manager
    return render(request, 'contract/exporter_list.html', {'exporters': exporters})

@login_required
def region_overview(request):
    major_regions = WorldMajorRegion.objects.all().prefetch_related('sub_regions')
    return render(request, 'contract/region_overview.html', {'major_regions': major_regions})

@login_required
def country_list_view(request):
    countries = Country.objects.select_related('region__major_region').all()
    return render(request, 'contract/country_list.html', {'countries': countries})


# Keep your HTMX fetch views as they were
def load_user_form(request):
    form = CustomUserCreationForm()
    return render(request, 'contract/htmx_fetch/user_fetch_form.html', {'form': form})

def load_exporter_form(request):
    form = ExporterForm()
    return render(request, 'contract/htmx_fetch/exporter_fetch_form.html', {'form': form})

def load_country_form(request):
    form = CountryForm()
    return render(request, 'contract/htmx_fetch/country_fetch_form.html', {'form': form})

def load_region_form(request):
    form = WorldMajorRegionForm()
    return render(request, 'contract/htmx_fetch/region_fetch_form.html', {'form': form})

def load_subregion_form(request):
    form = WorldSubRegionForm()
    return render(request, 'contract/htmx_fetch/subregion_fetch_form.html', {'form': form})


def get_region_code_preview(request):
    if request.method == 'GET':
        major_region = request.GET.get('major_region')
        code_map = {
            'AFRICA': 'AF',
            'AMERICAS': 'AM', 
            'ASIA': 'AS',
            'EUROPE': 'EU',
            'OCEANIA': 'OC'
        }
        return HttpResponse(code_map.get(major_region, ''))
    return HttpResponse('', status=400)


class ProfileUpdateView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):
    """View for users to update their own profile."""
    model = CustomUser
    form_class = ProfileUpdateForm
    template_name = 'users/profile_update.html'
    success_url = reverse_lazy('index')  # Redirect to index or your desired page
    success_message = "Your profile was updated successfully!"

    def get_object(self):
        """Ensure users can only update their own profile."""
        return get_object_or_404(CustomUser, pk=self.request.user.pk)

    def get_form_kwargs(self):
        """Pass the current user to the form for validation."""
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs

    def form_valid(self, form):
        """Handle successful form submission."""
        response = super().form_valid(form)
        if self.request.headers.get('x-requested-with') == 'XMLHttpRequest':
            messages.success(self.request, self.success_message)
            html = render_to_string('coffee_exports/messages.html', {'messages': messages.get_messages(self.request)})
            return JsonResponse({'success': True, 'html': html})
        return response

    def form_invalid(self, form):
        """Handle invalid form submission."""
        if self.request.headers.get('x-requested-with') == 'XMLHttpRequest':
            html = render_to_string('coffee_exports/form_errors.html', {'form': form})
            return JsonResponse({'success': False, 'html': html})
        return super().form_invalid(form)