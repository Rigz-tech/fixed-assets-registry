from django.urls import path

from . import views
from .views import (
    CoffeeGrowerCreateView,
    CoffeeGrowerDeleteView,
    CoffeeGrowerDetailView,
    CoffeeGrowerListView,
    CoffeeGrowerUpdateView,
)

app_name = 'hr_app'


urlpatterns = [
    # path('', views.DashboardListView.as_view(), name='dashboard_view'),
    path('', views.home, name='home'),
    path('base/', views.base, name='base'),
    path('blank/', views.blank_page, name='blank_page'),
    path('error404/', views.error_404, name='error_404'),
    path('error500/', views.error_500, name='error_500'),
    path('login/', views.login, name='login'),
    path('register/', views.register, name='register'),
    path('hover/', views.hover_card, name='hover'),
    path('profiles/', views.profiles, name='profiles'),
    path('grower/<int:pk>/', views.grower_detail, name='grower_detail'),
    path('print/<int:pk>/', views.print_id, name='print'),
    path('grower_id_card/<int:pk>/', views.grower_detail_id_card, name='grower_detail_id_card'),
    # path('grower-model/', views.grower_model_view, name='grower_model_view'),
    
    path("farmer/", CoffeeGrowerListView.as_view(), name="grower_list"),  # List all growers
    path("farmer/<int:pk>/", CoffeeGrowerDetailView.as_view(), name="grower_detail"),  # View single grower
    path("farmer/create/", CoffeeGrowerCreateView.as_view(), name="grower_create"),  # Create a new grower
    
    # Updated grower_model_view
    path("add/new/grower/", views.grower_model_view, name="grower_model_view"),
    
    path("farmer/<int:pk>/update/", CoffeeGrowerUpdateView.as_view(), name="grower_update"),  # Edit grower
    path("farmer/<int:pk>/delete/", CoffeeGrowerDeleteView.as_view(), name="grower_delete"),  # Delete grower
    # Other URLs
    path('grower/<slug:slug>/pdf/', views.generate_pdf, name='grower_pdf'),
]
