import io
import json

# from kofis_app.EmailBackEnd import EmailBackEnd
import pandas as pd
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.core.paginator import Paginator
from django.http import FileResponse, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import get_template
from django.urls import reverse_lazy
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    UpdateView,
)
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas
from rest_framework import viewsets
from rest_framework.decorators import api_view
from rest_framework.response import Response

# from xhtml2pdf import pisa # istall and add
from .forms import CoffeeGrowerProfileForm, JSONDataForm
from .models import CoffeeGrowerProfile, Jobs, JSONData, Product, Student
from .serializers import CoffeeGrowerSerializer, JobsSerializer

# Create your views here.


def upload_json(request):
    if request.method == 'POST':
        form = JSONDataForm(request.POST, request.FILES)
        if form.is_valid():
            name = form.cleaned_data['name']
            json_file = form.cleaned_data['json_file']
            
            # Process and save the JSON data
            data = json.loads(json_file.read())
            # You can further process or validate the JSON data before saving it
            JSONData.objects.create(name=name, json_file=json_file)
            return redirect('success_page')
    else:
        form = JSONDataForm()
    
    return render(request, 'upload_json.html', {'form': form})


"""
def grower_model_view(request):
    if request.method == 'POST':
        form = CoffeeGrowerProfileForm(request.POST)
        if form.is_valid():
            # Process form data when it's valid
            form.save()
        else:
            # Form is not valid, handle accordingly
            print(form.errors)
    else:
        form = CoffeeGrowerProfileForm()

    grower_model_objects = CoffeeGrowerProfile.objects.all()
    
    return render(request, 'pages/grower_model_template.html', {'form': form, 'grower_model_objects': grower_model_objects})
"""
def grower_model_view(request):
    if request.method == 'POST':
        form = CoffeeGrowerProfileForm(request.POST, request.FILES)  # Include FILES
        if form.is_valid():
            form.save()
            return redirect('home')  # Redirect after successful submission
        else:
            print(form.errors)
    else:
        form = CoffeeGrowerProfileForm()

    grower_model_objects = CoffeeGrowerProfile.objects.all()
    return render(request, 'pages/temp.html', {'form': form, 'grower_model_objects': grower_model_objects})
    # return render(request, 'pages/grower_model_template.html', {'form': form, 'grower_model_objects': grower_model_objects})

'''
class DashboardListView(ListView):
    queryset = Dashboard.objects.all()
    context_object_name = 'dashboard'
    paginate_by = 3
    template_name = 'dashboard/home.html'
'''
def home(request):
    growers = CoffeeGrowerProfile.objects.all()
    return render(request, 'dashboard/home.html', {'growers': growers})

def base(request):
    return render(request, 'core/base.html')

def blank_page(request):
    growers = CoffeeGrowerProfile.objects.all()
    return render(request, 'pages/blank_page.html', {'growers': growers})

def error_404(request):
    return render(request, 'pages/error_404.html')

def error_500(request):
    return render(request, 'pages/error_500.html')

def login(request):
    return render(request, 'pages/login.html')

def register(request):
    return render(request, 'pages/register.html')

def hover_card(request):
    growers = CoffeeGrowerProfile.objects.all()
    return render(request, 'components/profile_cards/hover_card.html', {'growers': growers})

def profiles(request):
    growers = CoffeeGrowerProfile.objects.all()
    return render(request, 'components/main_panel_components/profiles.html', {'growers': growers})

def grower_detail(request, pk):
    grower = get_object_or_404(CoffeeGrowerProfile, pk=pk)
    return render(request, 'pages/grower_detail.html', {'grower': grower})

def print_id(request, pk):
    grower = get_object_or_404(CoffeeGrowerProfile, pk=pk)
    return render(request, 'pages/print_card_front.html', {'grower': grower})

def grower_detail_id_card(request, pk):
    grower = get_object_or_404(CoffeeGrowerProfile, pk=pk)
    return render(request, 'pages/grower_detail_id_card.html', {'grower': grower})



# 🚀 LIST VIEW (READ ALL)
class CoffeeGrowerListView(ListView):
    model = CoffeeGrowerProfile
    template_name = "growers/grower_list.html"
    context_object_name = "growers"
    paginate_by = 12  # Pagination (12 per page)

# 📌 DETAIL VIEW (READ ONE)
class CoffeeGrowerDetailView(DetailView):
    model = CoffeeGrowerProfile
    template_name = "growers/grower_detail.html"
    context_object_name = "grower"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['can_download_pdf'] = True  # Indicate PDF download is available
        return context

# 📝 CREATE VIEW (CREATE NEW)
class CoffeeGrowerCreateView(CreateView):
    model = CoffeeGrowerProfile
    form_class = CoffeeGrowerProfileForm
    template_name = "growers/grower_form.html"
    success_url = reverse_lazy("home")  # Redirect to list after success

# 🔄 UPDATE VIEW (EDIT EXISTING)
class CoffeeGrowerUpdateView(UpdateView):
    model = CoffeeGrowerProfile
    form_class = CoffeeGrowerProfileForm
    template_name = "growers/grower_form.html"
    success_url = reverse_lazy("grower_list")

# ❌ DELETE VIEW (REMOVE RECORD)
class CoffeeGrowerDeleteView(DeleteView):
    model = CoffeeGrowerProfile
    template_name = "growers/grower_confirm_delete.html"
    success_url = reverse_lazy("grower_list")


def generate_pdf(request, slug):
    grower = get_object_or_404(CoffeeGrowerProfile, slug=slug)
    template_path = 'growers/grower_detail.html'  # Path to your template
    context = {'grower': grower}

    # Create a Django response object, and specify content_type as pdf
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="grower_profile_{grower.slug}.pdf"'

    # find the template and render it.
    template = get_template(template_path)
    html = template.render(context)

    # create a pdf
    pisa_status = pisa.CreatePDF(
    html, dest=response)
    # if error then show some funy page
    if pisa_status.err:
        return HttpResponse('We had some errors <pre>' + html + '</pre>')
    return response
