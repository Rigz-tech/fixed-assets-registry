from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.template.loader import render_to_string
from django.urls import reverse_lazy
from django.views.generic import (
    CreateView,
    DeleteView,
    ListView,
    UpdateView,
)

from .forms import DistrictForm, LLGWardForm, ProvinceForm, VillageForm
from .models import District, LLGWard, Province, Village


# Province Views
class ProvinceListView(ListView):
    model = Province
    template_name = 'locations/province_list.html'
    context_object_name = 'provinces'


class ProvinceCreateView(CreateView):
    model = Province
    form_class = ProvinceForm
    template_name = 'locations/province_form.html'
    success_url = reverse_lazy('locations:province_list')


class ProvinceUpdateView(UpdateView):
    model = Province
    form_class = ProvinceForm
    template_name = 'locations/province_form.html'
    success_url = reverse_lazy('locations:province_list')


class ProvinceDeleteView(DeleteView):
    model = Province
    template_name = 'locations/province_confirm_delete.html'
    success_url = reverse_lazy('locations:province_list')


# locations/views.py
class DistrictListView(ListView):
    model = District
    template_name = 'locations/district_list.html'
    context_object_name = 'districts'
    paginate_by = 10  # Adjust as needed

    def get_queryset(self):
        queryset = super().get_queryset()
        province_id = self.request.GET.get('province')
        if province_id:
            queryset = queryset.filter(province_id=province_id)
        return queryset.order_by('province__name', 'name')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['provinces'] = Province.objects.all().order_by('name')
        
        """
        selected_province = self.request.GET.get('province')
        context['selected_province'] = selected_province or ''
        """
        
        selected_province = self.request.GET.get('province', '')
        context['selected_province'] = selected_province
        
        return context

    def get(self, request, *args, **kwargs):
        # Check if the request is from HTMX
        if request.headers.get('HX-Request') == 'true':
            self.template_name = 'locations/partials/district_table.html'
        return super().get(request, *args, **kwargs)


class DistrictCreateView(CreateView):
    model = District
    form_class = DistrictForm
    template_name = 'locations/district_form.html'
    success_url = reverse_lazy('locations:district_list')


class DistrictUpdateView(UpdateView):
    model = District
    form_class = DistrictForm
    template_name = 'locations/district_form.html'
    success_url = reverse_lazy('locations:district_list')


class DistrictDeleteView(DeleteView):
    model = District
    template_name = 'locations/district_confirm_delete.html'
    success_url = reverse_lazy('locations:district_list')

# load districts
def load_districts(request):
    province_id = request.GET.get('province_id')
    districts = District.objects.filter(province_id=province_id).order_by('name') if province_id else District.objects.none()
    html = render_to_string('locations/partials/district_options.html', {'districts': districts})
    return HttpResponse(html)


# LLGWard Views
class LLGWardListView(ListView):
    model = LLGWard
    template_name = 'locations/llgward_list.html'
    context_object_name = 'llgwards'
    paginate_by = 10  # optional pagination

    def get_queryset(self):
        queryset = super().get_queryset()
        province_id = self.request.GET.get('province')
        district_id = self.request.GET.get('district')

        if province_id:
            queryset = queryset.filter(district__province_id=province_id)
        if district_id:
            queryset = queryset.filter(district_id=district_id)

        return queryset.order_by('district__province__name', 'district__name', 'name')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['provinces'] = Province.objects.all().order_by('name')
        
        """
        selected_province = self.request.GET.get('province')
        context['selected_province'] = selected_province or ''
        context['selected_district'] = self.request.GET.get('district', '')
        """
        
        selected_province = self.request.GET.get('province', '')
        selected_district = self.request.GET.get('district', '')

        context['selected_province'] = selected_province
        context['selected_district'] = selected_district
        
        if selected_province:
            context['districts'] = District.objects.filter(province_id=selected_province).order_by('name')
        else:
            context['districts'] = District.objects.none()
    
        return context


    def get(self, request, *args, **kwargs):
        if request.headers.get('HX-Request') == 'true':
            self.template_name = 'locations/partials/llgward_table.html'
        return super().get(request, *args, **kwargs)


class LLGWardCreateView(CreateView):
    model = LLGWard
    form_class = LLGWardForm
    template_name = 'locations/llgward_form.html'
    success_url = reverse_lazy('locations:llgward_list')


class LLGWardUpdateView(UpdateView):
    model = LLGWard
    form_class = LLGWardForm
    template_name = 'locations/llgward_form.html'
    success_url = reverse_lazy('locations:llgward_list')


class LLGWardDeleteView(DeleteView):
    model = LLGWard
    template_name = 'locations/llgward_confirm_delete.html'
    success_url = reverse_lazy('locations:llgward_list')


# Village Views
class VillageListView(ListView):
    model = Village
    template_name = 'locations/village_list.html'
    context_object_name = 'villages'
    paginate_by = 10  # optional pagination

    def get_queryset(self):
        queryset = super().get_queryset()
        province_id = self.request.GET.get('province')
        district_id = self.request.GET.get('district')
        llgward_id = self.request.GET.get('llg_ward')

        if province_id:
            queryset = queryset.filter(llg_ward__district__province_id=province_id)
        if district_id:
            queryset = queryset.filter(llg_ward__district_id=district_id)
        if llgward_id:
            queryset = queryset.filter(llg_ward_id=llgward_id)

        return queryset.order_by(
            'llg_ward__district__province__name',
            'llg_ward__district__name',
            'llg_ward__name',
            'name'
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['provinces'] = Province.objects.all().order_by('name')

        selected_province = self.request.GET.get('province', '')
        selected_district = self.request.GET.get('district', '')
        selected_llgward = self.request.GET.get('llg_ward', '')

        context['selected_province'] = selected_province
        context['selected_district'] = selected_district
        context['selected_llgward'] = selected_llgward

        # Filter districts by selected province or empty queryset
        if selected_province:
            context['districts'] = District.objects.filter(province_id=selected_province).order_by('name')
        else:
            context['districts'] = District.objects.none()

        # Filter llgwards by selected district or empty queryset
        if selected_district:
            context['llgwards'] = LLGWard.objects.filter(district_id=selected_district).order_by('name')
        else:
            context['llgwards'] = LLGWard.objects.none()

        return context

    def get(self, request, *args, **kwargs):
        if request.headers.get('HX-Request') == 'true':
            self.template_name = 'locations/partials/village_table.html'
        return super().get(request, *args, **kwargs)


class VillageCreateView(CreateView):
    model = Village
    form_class = VillageForm
    template_name = 'locations/village_form.html'
    success_url = reverse_lazy('locations:village_list')


class VillageUpdateView(UpdateView):
    model = Village
    form_class = VillageForm
    template_name = 'locations/village_form.html'
    success_url = reverse_lazy('locations:village_list')


class VillageDeleteView(DeleteView):
    model = Village
    template_name = 'locations/village_confirm_delete.html'
    success_url = reverse_lazy('locations:village_list')


# locations/views.py
@login_required(login_url='login')
def index(request):
    # Initialize all forms
    province_form = ProvinceForm()
    district_form = DistrictForm()
    llg_ward_form = LLGWardForm()
    village_form = VillageForm()

    if request.method == 'POST':
        form_type = request.POST.get('form_type')

        # Determine which form to process based on form_type
        if form_type == 'province':
            province_form = ProvinceForm(request.POST)
            if province_form.is_valid():
                province_form.save()
                return JsonResponse({'success': True, 'message': 'Province saved successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': province_form.errors})

        elif form_type == 'district':
            district_form = DistrictForm(request.POST)
            if district_form.is_valid():
                district_form.save()
                return JsonResponse({'success': True, 'message': 'District saved successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': district_form.errors})

        elif form_type == 'llg_ward':
            llg_ward_form = LLGWardForm(request.POST)
            if llg_ward_form.is_valid():
                llg_ward_form.save()
                return JsonResponse({'success': True, 'message': 'LLG Ward saved successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': llg_ward_form.errors})

        elif form_type == 'village':
            village_form = VillageForm(request.POST)
            if village_form.is_valid():
                village_form.save()
                return JsonResponse({'success': True, 'message': 'Village saved successfully!'})
            else:
                return JsonResponse({'success': False, 'errors': village_form.errors})
        else:
            return JsonResponse({'success': False, 'message': 'Invalid form type'})

    # Render the index page with all forms
    context = {
        'province_form': province_form,
        'district_form': district_form,
        'llg_ward_form': llg_ward_form,
        'village_form': village_form,
    }
    return render(request, "locations/index.html", context)