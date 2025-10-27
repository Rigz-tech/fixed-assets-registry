from django.urls import path

from . import views

app_name = 'locations'

urlpatterns = [
    # Index or home page (if you keep your index view)
    path('', views.index, name='index'),

    # Province URLs
    path('provinces/', views.ProvinceListView.as_view(), name='province_list'),
    path('provinces/add/', views.ProvinceCreateView.as_view(), name='province_create'),
    path('provinces/<int:pk>/edit/', views.ProvinceUpdateView.as_view(), name='province_update'),
    path('provinces/<int:pk>/delete/', views.ProvinceDeleteView.as_view(), name='province_delete'),

    # District URLs
    path('districts/', views.DistrictListView.as_view(), name='district_list'),
    path('districts/add/', views.DistrictCreateView.as_view(), name='district_create'),
    path('districts/<int:pk>/edit/', views.DistrictUpdateView.as_view(), name='district_update'),
    path('districts/<int:pk>/delete/', views.DistrictDeleteView.as_view(), name='district_delete'),

    # LLG Ward URLs
    path('llgwards/', views.LLGWardListView.as_view(), name='llgward_list'),
    path('llgwards/add/', views.LLGWardCreateView.as_view(), name='llgward_create'),
    path('llgwards/<int:pk>/edit/', views.LLGWardUpdateView.as_view(), name='llgward_update'),
    path('llgwards/<int:pk>/delete/', views.LLGWardDeleteView.as_view(), name='llgward_delete'),

    # Village URLs
    path('villages/', views.VillageListView.as_view(), name='village_list'),
    path('villages/add/', views.VillageCreateView.as_view(), name='village_create'),
    path('villages/<int:pk>/edit/', views.VillageUpdateView.as_view(), name='village_update'),
    path('villages/<int:pk>/delete/', views.VillageDeleteView.as_view(), name='village_delete'),
    
    # urls.py
    path('ajax/load-districts/', views.load_districts, name='ajax_load_districts'),
]
