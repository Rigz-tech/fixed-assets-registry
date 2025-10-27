'''
from django.views.generic import ListView, DetailView, CreateView, UpdateView, DeleteView
from django.urls import reverse_lazy
from django.shortcuts import render, get_object_or_404, redirect
from django.http import HttpResponse
from django_filters.views import FilterView
from contract.models import Contract, Exporter, WorldMajorRegion, WorldSubRegion
from contract.filters import ContractFilter
from contract.forms import ContractForm, ExporterForm, WorldMajorRegionForm, WorldSubRegionForm
from django.template.loader import get_template

def fetch_region_form(request):
    # Load the HTML file from the components folder
    form = WorldMajorRegionForm()
    template = get_template('contract/includes/task_process/admin/tp01_add_region.html')
    context = {
        'form': form,
    }
    content = template.render(context)

    # Return the HTML content as a response
    return HttpResponse(content)
'''

'''
from django.http import HttpResponse
from django.shortcuts import render
from contract.forms import WorldMajorRegionForm
from django.template.loader import get_template

def fetch_region_form(request):
    # Create a new instance of the form
    form = WorldMajorRegionForm()
    
    # Load the HTML template
    template = get_template('contract/includes/task_process/admin/tp01_add_region.html')
    
    # Prepare the context with the form
    context = {
        'form': form,
    }
    
    # Render the template with the context
    content = template.render(context)

    # Return the rendered HTML content as a response
    return HttpResponse(content)
'''

'''
from django.http import HttpResponse
from django.shortcuts import render, redirect
from contract.forms import WorldMajorRegionForm
from django.template.loader import get_template

def fetch_region_form(request):
    if request.method == 'POST':
        form = WorldMajorRegionForm(request.POST)
        if form.is_valid():
            form.save()  # Save the form data to the database
            return redirect('success_url')  # Redirect to a success page or another view
    else:
        form = WorldMajorRegionForm()

    template = get_template('contract/includes/task_process/admin/tp01_add_region.html')
    context = {
        'form': form,
    }
    content = template.render(context)

    return HttpResponse(content)

'''

'''
from django.urls import reverse_lazy

def fetch_region_form(request):
    # ... existing code ...

    if request.method == 'POST':
        form = WorldMajorRegionForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect(reverse_lazy('success'))  # Redirect to the success URL
    else:
        form = WorldMajorRegionForm()

    # ... existing code ...

'''

from django.http import JsonResponse
from django.shortcuts import render
from contract.forms import WorldMajorRegionForm

def fetch_region_form(request):
    if request.method == 'POST':
        form = WorldMajorRegionForm(request.POST)
        if form.is_valid():
            form.save()
            # Return a success message
            return JsonResponse({'success': True, 'message': 'Region added successfully!'})
        else:
            # Return error messages
            return JsonResponse({'success': False, 'errors': form.errors})

    else:
        form = WorldMajorRegionForm()

    return render(request, 'contract/includes/task_process/admin/tp01_add_region.html', {'form': form})
