from django.urls import include, path
from django.views.generic import TemplateView
from rest_framework.routers import DefaultRouter

from . import views
from .views import (
                    CoffeeExportRedirectView,
                    CoffeeExportViewSet,
                    ContractCreateView,
                    ContractDeleteView,
                    ContractDetailView,
                    ContractListView,
                    ContractUpdateView,
                    DashboardView,
                    DashboardView2,
                    QcVerifiedCoffeeExportViewSet,
                    QcVerifiedContractCreateView,
                    QcVerifiedContractDeleteView,
                    QcVerifiedContractDetailView,
                    QcVerifiedContractListView,
                    QcVerifiedContractUpdateView,
                    approve_contract,
                    change_contract_status,
                    contract_detail,
                    create_exporter,
                    dashboard_data_api,
                    email_view,
                    landing_page,
                    load_country_form,
                    load_exporter_form,
                    load_region_form,
                    load_subregion_form,
                    multi_form_view,
                    quality_control_create,
                    request_contract_approval,
)

# app_name = 'contract'


urlpatterns = [
    # Landing page
    path('', views.landing_page, name='landing_page'),
    # CustomUser URLs
    path('custom_users/', views.CustomUserListView.as_view(), name='customuser_list'),
    path('custom_users/<int:pk>/', views.CustomUserDetailView.as_view(), name='customuser_detail'),
    path('custom_users/create/', views.CustomUserCreateView.as_view(), name='customuser_create'),
    path('custom_users/<int:pk>/update/', views.CustomUserUpdateView.as_view(), name='customuser_update'),
    path('custom_users/<int:pk>/delete/', views.CustomUserDeleteView.as_view(), name='customuser_delete'),

    # Exporter URLs
    path('exporters/', views.ExporterListView.as_view(), name='exporter_list'),
    path('exporters/<int:pk>/', views.ExporterDetailView.as_view(), name='exporter_detail'),
    path('exporters/create/', views.ExporterCreateView.as_view(), name='exporter_create'),
    path('exporters/<int:pk>/update/', views.ExporterUpdateView.as_view(), name='exporter_update'),
    path('exporters/<int:pk>/delete/', views.ExporterDeleteView.as_view(), name='exporter_delete'),

    # WorldMajorRegion URLs
    path('major-regions/', views.WorldMajorRegionListView.as_view(), name='worldmajorregion_list'),
    path('major-regions/<int:pk>/', views.WorldMajorRegionDetailView.as_view(), name='worldmajorregion_detail'),
    path('major-regions/create/', views.WorldMajorRegionCreateView.as_view(), name='worldmajorregion_create'),
    path('major-regions/<int:pk>/update/', views.WorldMajorRegionUpdateView.as_view(), name='worldmajorregion_update'),
    path('major-regions/<int:pk>/delete/', views.WorldMajorRegionDeleteView.as_view(), name='worldmajorregion_delete'),

    # WorldSubRegion URLs
    path('sub-regions/', views.WorldSubRegionListView.as_view(), name='worldsubregion_list'),
    path('sub-regions/<int:pk>/', views.WorldSubRegionDetailView.as_view(), name='worldsubregion_detail'),
    path('sub-regions/create/', views.WorldSubRegionCreateView.as_view(), name='worldsubregion_create'),
    path('sub-regions/<int:pk>/update/', views.WorldSubRegionUpdateView.as_view(), name='worldsubregion_update'),
    path('sub-regions/<int:pk>/delete/', views.WorldSubRegionDeleteView.as_view(), name='worldsubregion_delete'),

    # Country URLs
    path('countries/', views.CountryListView.as_view(), name='country_list'),
    path('countries/<int:pk>/', views.CountryDetailView.as_view(), name='country_detail'),
    path('countries/create/', views.CountryCreateView.as_view(), name='create_country'),
    path('countries/<int:pk>/update/', views.CountryUpdateView.as_view(), name='country_update'),
    path('countries/<int:pk>/delete/', views.CountryDeleteView.as_view(), name='country_delete'),

    # Contract URLs
    path('contracts/', views.ContractListViews.as_view(), name='contract_list_view'),
    path('contracts/<int:pk>/', views.ContractDetailViews.as_view(), name='contract_detail_view'),
    path('contracts/create/', views.ContractCreateViews.as_view(), name='contract_create_view'),
    path('contracts/<int:pk>/update/', views.ContractUpdateViews.as_view(), name='contract_update_view'),
    path('contracts/<int:pk>/delete/', views.ContractDeleteViews.as_view(), name='contract_delete_view'),
    path('contractids/', views.ContractIDListView.as_view(), name='contractid_list'),
    path('contractids/create/', views.ContractIDCreateView.as_view(), name='contractid_create'),
    path('contractids/<int:pk>/', views.ContractIDDetailView.as_view(), name='contractid_detail'),
    path('contractids/<int:pk>/update/', views.ContractIDUpdateView.as_view(), name='contractid_update'),
    path('contractids/<int:pk>/delete/', views.ContractIDDeleteView.as_view(), name='contractid_delete'),

    # Coffee Variety URLs
    path('coffee-variety/', views.CoffeeVarietyListView.as_view(), name='coffeevariety_list'),
    path('coffee-variety/<int:pk>/', views.CoffeeVarietyDetailView.as_view(), name='coffeevariety_detail'),
    path('coffee-variety/create/', views.CoffeeVarietyCreateView.as_view(), name='coffeevariety_create'),
    path('coffee-variety/<int:pk>/update/', views.CoffeeVarietyUpdateView.as_view(), name='coffeevariety_update'),
    path('coffee-variety/<int:pk>/delete/', views.CoffeeVarietyDeleteView.as_view(), name='coffeevariety_delete'),

    # Quality Control URLs
    path('qc/', views.QualityControlListView.as_view(), name='qc_list'),
    path('qc/<int:pk>/', views.QualityControlDetailView.as_view(), name='qc_detail'),
    path('qc/create/', views.QualityControlCreateView.as_view(), name='qc_create'),
    path('qc/<int:pk>/update/', views.QualityControlUpdateView.as_view(), name='qc_update'),
    path('qc/<int:pk>/delete/', views.QualityControlDeleteView.as_view(), name='qc_delete'),
    # QC Attachment URLs
    path('check-quality-control/', views.check_quality_control, name='check_quality_control'),
    path('quality-control-form/', views.quality_control_form, name='quality_control_form'),
    path('quality-control-create-ajax/', views.quality_control_create_ajax, name='quality_control_create_ajax'),

    # QC editing
    path('quality-control/create/<int:contract_id>/', quality_control_create, name='quality_control_create'),

    # Shipment URLs
    path('shipment/', views.ShipmentListView.as_view(), name='shipment_list'),
    path('shipment/<int:pk>/', views.ShipmentDetailView.as_view(), name='shipment_detail'),
    path('shipment/create/', views.ShipmentCreateView.as_view(), name='shipment_create'),
    path('shipment/<int:pk>/update/', views.ShipmentUpdateView.as_view(), name='shipment_update'),
    path('shipment/<int:pk>/delete/', views.ShipmentDeleteView.as_view(), name='shipment_delete'),

    # Custom user authentication URLs removed - using django-allauth
    path('', views.index, name='index'),
    path('home/', views.IndexView.as_view(), name='home'),
    path('contract_form/', views.contract_form_view, name='contract_form'),
    path('fetch_new_contract_reg_form/', views.fetch_new_contract_reg_form, name='fetch_new_contract_reg_form'),
    # path('contract/', views.ContractListView.as_view(), name='contract_list'),
    # path('contract_id/', views.contract_id_list, name='contract_id'),
    path('contract/', views.contract_list, name='contract_list'),
    path('qc_verified_list/', views.qc_verified_list, name='qc_verified_list'),
    # path('contract_create/', views.contract_create, name='contract_create'),
    path('<int:pk>/update_contract/', views.update_contract, name='update_contract'),
    path('<int:pk>/contract_delete/', views.contract_delete, name='contract_delete'),
    path('coffee_variety/', views.coffee_variety_list, name='coffee_variety_list'),
    path('quality_control/', views.quality_control_list, name='quality_control_list'),
    path('<int:pk>/', views.ContractDetailView.as_view(), name='contract_detail'),
    path('new/', views.ContractCreateView.as_view(), name='contract_create'),
    # path('<int:pk>/edit/', views.ContractUpdateView.as_view(), name='contract_update'),
    path('<int:pk>/delete/', views.ContractDeleteView.as_view(), name='contract_delete'),
    path('quality-control/<int:contract_id>/', views.quality_control_form, name='qc_form'),
    # Custom authentication URLs removed - using django-allauth
    ################################################################
    path('contract/<int:pk>/change-status/<str:status>/', change_contract_status, name='change_contract_status'),
    # path('contract/<int:contract_id>/request-approval/', request_contract_approval, name='request_contract_approval'),
    # path('contract/<int:contract_id>/approve/', approve_contract, name='approve_contract'),
    ################################
    path('contract/<int:contract_id>/approve/', approve_contract, name='approve_contract'),
    path('contract/<int:pk>/', contract_detail, name='contract_detail'),
    path('email_view/<int:pk>/', email_view, name='email_view'),
]

crud_urlpatterns = [
    path('crud/', ContractListView.as_view(), name='contract-list'),
    path('<int:pk>/', ContractDetailView.as_view(), name='contract-detail'),
    path('create/', ContractCreateView.as_view(), name='contract-create'),
    path('<int:pk>/update/', ContractUpdateView.as_view(), name='contract-update'),
    path('<int:pk>/delete/', ContractDeleteView.as_view(), name='contract-delete'),
    # using DetailView
    path('contract/<int:pk>/', ContractDetailView.as_view(), name='contract_detail'),
    # using custom view model
    path('contract/<int:pk>/', contract_detail, name='contract_detail'),
]

crudhtmx_urlpatterns = [
    # Major Regions
    path('region/', views.region_list, name='region_list'),
    path('create_region/', views.region_create, name='region_create'),
    path('update_region/<int:pk>/', views.region_update, name='region_update'),
    path('delete_region/<int:pk>/', views.region_delete, name='region_delete'),
    # Sub Regions
    path('sub_region/', views.sub_region_list, name='sub_region_list'),
    path('sub_create_region/', views.sub_region_create, name='sub_region_create'),
    path('sub_update_region/<int:pk>/', views.sub_region_update, name='sub_region_update'),
    path('sub_delete_region/<int:pk>/', views.sub_region_delete, name='sub_region_delete'),
    # HTMX fetches - Sub Regions
    path('fetch_subregion_form/', views.fetch_subregion_form, name='fetch_subregion_form'),
    path('country/', views.country_list, name='country'),
    path('country_create/', views.country_create, name='country_create'),
    # Exporter
    # path('exporter/', views.exporter_list, name='exporter_list'),
    # path('create_exporter/', views.exporter_create, name='exporter_create'),
    path('update_exporter/<int:pk>/', views.exporter_update, name='update_exporter'),
    # path('delete_exporter/<int:pk>/', views.exporter_delete, name='exporter_delete'),
    # HTMX fetches - Exporter
    path('fetch_exporter_form/', views.fetch_exporter_form, name='fetch_exporter_form'),
    # HTMX fetches - Region
    path('fetch_region_form/', views.fetch_region_form, name='fetch_region_form'),
    # HTMX fetches - Region
    path('fetch_subregion_form/', views.fetch_subregion_form, name='fetch_subregion_form'),
    path('about/', TemplateView.as_view(template_name='contract/about.html'), name='about'),
]


coffee_export_urlpatterns = [
    path('coffee_exports/', views.CoffeeExportListView.as_view(), name='coffee_export_list'),
    path('coffee_exports/<int:pk>/', views.CoffeeExportDetailView.as_view(), name='coffee_export_detail'),
    path('coffee_exports/create/', views.CoffeeExportCreateView.as_view(), name='coffee_export_create'),
    path('coffee_exports/<int:pk>/update/', views.CoffeeExportUpdateView.as_view(), name='coffee_export_update'),
    path('coffee_exports/<int:pk>/delete/', views.CoffeeExportDeleteView.as_view(), name='coffee_export_delete'),
    # Optional: redirect root to list view
    path('coffee_exports', CoffeeExportRedirectView.as_view(pattern_name='coffee_export_list', permanent=True)),
]


router = DefaultRouter()
router.register(r'coffee-exports', CoffeeExportViewSet)
router.register(r'qcv-coffee-exports', QcVerifiedCoffeeExportViewSet)

urlpatterns_api = [
    path('api/', include(router.urls)),
]

urlpatterns_qcv = [
    path('qc-verified-contracts/', QcVerifiedContractListView.as_view(), name='qc_verified_contract_list'),
    path('qc-verified-contracts/<int:pk>/', QcVerifiedContractDetailView.as_view(), name='qc_verified_contract_detail'),
    path('qc-verified-contracts/create/', QcVerifiedContractCreateView.as_view(), name='qc_verified_contract_create'),
    path('qc-verified-contracts/<int:pk>/update/', QcVerifiedContractUpdateView.as_view(), name='qc_verified_contract_update'),
    path('qc-verified-contracts/<int:pk>/delete/', QcVerifiedContractDeleteView.as_view(), name='qc_verified_contract_delete'),
    path('dashboard/', DashboardView.as_view(), name='dashboard'),
    path('dashboard2/', DashboardView2.as_view(), name='dashboard2'),
    path('api/dashboard-data/', dashboard_data_api, name='dashboard_data_api'),
]

multi_form_urls = [
    path('multi-forms/', multi_form_view, name='multi_form_view'),
    path('create-exporter/', create_exporter, name='create_exporter'),
]

htmx_fetch_urls = [
    path('', landing_page, name='landing_page'),
    path('load-user-form/', landing_page, name='load_user_form'),
    path('load-exporter-form/', landing_page, name='load_exporter_form'),
    path('load-country-form/', landing_page, name='load_country_form'),
    path('load-region-form/', landing_page, name='load_region_form'),
    path('load-subregion-form/', landing_page, name='load_subregion_form'),
    path('get-code-preview/', views.get_region_code_preview, name='get_region_code_preview'),
]

list_view_urls = [
    path('exporter-list/', views.exporter_list_view, name='exporter_list_view'),
    path('region-overview/', views.region_overview, name='region_overview'),
    path('country-list/', views.country_list_view, name='country_list_view'),
    path('forms/get_form/', views.get_form, name='get_form'),
    path('users/filter/', views.customuser_list_filter, name='customuser_list_filter'),
    path('handle-landing-page-get/', views.handle_landing_page_get, name='handle_landing_page_get'),
    path('get/user-list/context/', views.get_user_list_context, name='get_user_list_context'),
    path('forms-tabs/', views.forms_tabs_view, name='get_forms_tabs'),
    path('profile/update/', views.ProfileUpdateView.as_view(), name='profile_update'),
]

urlpatterns += crud_urlpatterns + crudhtmx_urlpatterns + coffee_export_urlpatterns + urlpatterns_api + urlpatterns_qcv + multi_form_urls + htmx_fetch_urls + list_view_urls

'''
fetchview_urlpatterns = [
    path('add-region/', fetch_region_form, name='fetch_region_form'),
    path('success/', TemplateView.as_view(template_name='success.html'), name='success'),
]


urlpatterns += fetchview_urlpatterns
'''
