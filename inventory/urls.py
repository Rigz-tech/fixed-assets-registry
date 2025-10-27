from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path

from . import views
from .views import AddItem, Dashboard, DeleteItem, EditItem, Index, SignUpView

app_name = 'inventory'

urlpatterns = [
    # Core URLs
    path('', Index.as_view(), name='index'),
    path('dashboard/', Dashboard.as_view(), name='dashboard'),

    # ============================================================================
    # Tender URLs (Unchanged)
    # ============================================================================
    path('tenders/', views.TenderListView.as_view(), name='tender_list'),
    path('tenders/dashboard/', views.TenderDashboardView.as_view(), name='tender_dashboard'),
    path('tenders/create/', views.TenderCreateView.as_view(), name='tender_create'),
    path('tenders/<int:pk>/', views.TenderDetailView.as_view(), name='tender_detail'),
    path('tenders/<int:pk>/update/', views.TenderUpdateView.as_view(), name='tender_update'),
    path('tenders/<int:pk>/delete/', views.TenderDeleteView.as_view(), name='tender_delete'),
    path('tenders/<int:pk>/assign-items/', views.TenderAssignItemsView.as_view(), name='tender_assign_items'),
    path('tenders/<int:pk>/award/', views.TenderAwardView.as_view(), name='tender_award'),
    path('tenders/<int:tender_pk>/bids/create/', views.TenderBidCreateView.as_view(), name='tenderbid_create'),
    path('bids/<int:pk>/update/', views.TenderBidUpdateView.as_view(), name='tenderbid_update'),
    path('bids/<int:pk>/delete/', views.TenderBidDeleteView.as_view(), name='tenderbid_delete'),
    path('tenders/<int:pk>/update-status/', views.update_tender_status, name='update_tender_status'),
    path('tenders/<int:tender_id>/items/', views.get_tender_items, name='get_tender_items'),
    
    # NEW: Additional Tender URLs
    path('tenders/bulk-assign/', views.BulkTenderAssignmentView.as_view(), name='bulk_tender_assignment'),
    path('tender-eligibility/', views.ItemTenderEligibilityView.as_view(), name='item_tender_eligibility'),
    path('tenders/<int:tender_id>/financial-summary/', views.tender_financial_summary, name='tender_financial_summary'),
    path('tenders/quick-create/', views.quick_tender_create, name='quick_tender_create'),

    # ============================================================================
    # Category URLs
    # ============================================================================
    path('category/', views.InventoryCategoryListView.as_view(), name='inventory_category_list'),
    path('category/create/', views.InventoryCategoryCreateView.as_view(), name='inventory_category_create'),
    path('category/<int:pk>/', views.InventoryCategoryDetailView.as_view(), name='inventory_category_detail'),
    path('category/<int:pk>/update/', views.InventoryCategoryUpdateView.as_view(), name='inventory_category_update'),
    path('category/<int:pk>/delete/', views.InventoryCategoryDeleteView.as_view(), name='inventory_category_delete'),

    # ============================================================================
    # Program URLs
    # ============================================================================
    path('program/', views.InventoryProgramListView.as_view(), name='inventory_program_list'),
    path('program/create/', views.InventoryProgramCreateView.as_view(), name='inventory_program_create'),
    path('program/<int:pk>/', views.InventoryProgramDetailView.as_view(), name='inventory_program_detail'),
    path('program/<int:pk>/update/', views.InventoryProgramUpdateView.as_view(), name='inventory_program_update'),
    path('program/<int:pk>/delete/', views.InventoryProgramDeleteView.as_view(), name='inventory_program_delete'),

    # ============================================================================
    # Office URLs
    # ============================================================================
    path('office/', views.OfficeListView.as_view(), name='office_list'),
    path('office/create/', views.OfficeCreateView.as_view(), name='office_create'),
    path('office/<int:pk>/', views.OfficeDetailView.as_view(), name='office_detail'),
    path('office/<int:pk>/update/', views.OfficeUpdateView.as_view(), name='office_update'),
    path('office/<int:pk>/delete/', views.OfficeDeleteView.as_view(), name='office_delete'),

    # ============================================================================
    # Supplier URLs
    # ============================================================================
    path('supplier/', views.SupplierListView.as_view(), name='supplier_list'),
    path('supplier/create/', views.SupplierCreateView.as_view(), name='supplier_create'),
    path('supplier/<int:pk>/', views.SupplierDetailView.as_view(), name='supplier_detail'),
    path('supplier/<int:pk>/update/', views.SupplierUpdateView.as_view(), name='supplier_update'),
    path('supplier/<int:pk>/delete/', views.SupplierDeleteView.as_view(), name='supplier_delete'),

    # ============================================================================
    # Unit URLs
    # ============================================================================
    path('unit/', views.UnitListView.as_view(), name='unit_list'),
    path('unit/create/', views.UnitCreateView.as_view(), name='unit_create'),
    path('unit/<int:pk>/', views.UnitDetailView.as_view(), name='unit_detail'),
    path('unit/<int:pk>/update/', views.UnitUpdateView.as_view(), name='unit_update'),
    path('unit/<int:pk>/delete/', views.UnitDeleteView.as_view(), name='unit_delete'),

    # ============================================================================
    # Location URLs
    # ============================================================================
    path('location/', views.LocationListView.as_view(), name='location_list'),
    path('location/create/', views.LocationCreateView.as_view(), name='location_create'),
    path('location/<int:pk>/', views.LocationDetailView.as_view(), name='location_detail'),
    path('location/<int:pk>/update/', views.LocationUpdateView.as_view(), name='location_update'),
    path('location/<int:pk>/delete/', views.LocationDeleteView.as_view(), name='location_delete'),

    # ============================================================================
    # InventoryItem URLs
    # ============================================================================
    path('item/', views.InventoryItemListView.as_view(), name='item_list'),
    path('item/create/', views.InventoryItemCreateView.as_view(), name='item_create'),
    path('item/<slug:sku>/', views.InventoryItemDetailView.as_view(), name='item_detail'),
    path('item/<slug:sku>/update/', views.InventoryItemUpdateView.as_view(), name='item_update'),
    path('item/<slug:sku>/delete/', views.InventoryItemDeleteView.as_view(), name='item_delete'),
    # Fallback URLs using PK
    path('item/by-id/<int:pk>/', views.InventoryItemDetailView.as_view(), name='item_detail_by_pk'),
    path('item/by-id/<int:pk>/update/', views.InventoryItemUpdateView.as_view(), name='item_update_by_pk'),
    path('item/by-id/<int:pk>/delete/', views.InventoryItemDeleteView.as_view(), name='item_delete_by_pk'),
    # Backward compatibility
    path('add-item/', AddItem.as_view(), name='add-item'),
    path('edit-item/<int:pk>/', EditItem.as_view(), name='edit-item'),
    path('delete-item/<int:pk>/', DeleteItem.as_view(), name='delete-item'),

    # ============================================================================
    # VEHICLE MAINTENANCE URLs (NEW)
    # ============================================================================
    path('maintenance/', views.VehicleMaintenanceListView.as_view(), name='maintenance_list'),
    path('maintenance/create/', views.VehicleMaintenanceCreateView.as_view(), name='maintenance_create'),
    path('maintenance/<int:pk>/', views.VehicleMaintenanceDetailView.as_view(), name='maintenance_detail'),
    path('maintenance/<int:pk>/update/', views.VehicleMaintenanceUpdateView.as_view(), name='maintenance_update'),
    path('maintenance/<int:pk>/delete/', views.VehicleMaintenanceDeleteView.as_view(), name='maintenance_delete'),
    path('maintenance/upcoming/', views.upcoming_maintenance_view, name='upcoming_maintenance'),

    # ============================================================================
    # BID ITEM URLs (NEW)
    # ============================================================================
    path('bid-items/', views.BidItemListView.as_view(), name='biditem_list'),
    path('bid-items/create/', views.BidItemCreateView.as_view(), name='biditem_create'),
    path('bid-items/<int:pk>/update/', views.BidItemUpdateView.as_view(), name='biditem_update'),
    path('bid-items/<int:pk>/delete/', views.BidItemDeleteView.as_view(), name='biditem_delete'),

    # ============================================================================
    # NOTIFICATION URLs (NEW)
    # ============================================================================
    path('notifications/', views.NotificationListView.as_view(), name='notification_list'),
    path('notifications/<int:pk>/mark-read/', views.mark_notification_read, name='mark_notification_read'),
    path('notifications/mark-all-read/', views.mark_all_notifications_read, name='mark_all_notifications_read'),
    path('api/notifications/count/', views.notification_count_api, name='notification_count_api'),

    # ============================================================================
    # OFFICER CHECKLIST URLs (ENHANCED)
    # ============================================================================
    path('checklists/', views.OfficerChecklistListView.as_view(), name='checklist_list'),
    path('checklists/create/', views.OfficerChecklistCreateView.as_view(), name='checklist_create'),
    path('checklists/<int:pk>/', views.OfficerChecklistDetailView.as_view(), name='checklist_detail'),
    path('checklists/<int:pk>/update/', views.OfficerChecklistUpdateView.as_view(), name='checklist_update'),
    path('checklists/<int:pk>/delete/', views.OfficerChecklistDeleteView.as_view(), name='checklist_delete'),
    path('checklists/<int:checklist_id>/dispose-assets/', views.dispose_asset_view, name='checklist_dispose_assets'),
    # Legacy URLs for backward compatibility
    path('officer-checklist/<int:officer_id>/', views.officer_checklist_view, name='officer_checklist'),
    path('officer-checklist/<int:officer_id>/audit-trail/<int:checklist_id>/', views.checklist_audit_trail_view, name='checklist_audit_trail'),

    # ============================================================================
    # INVENTORY HISTORY URLs (NEW)
    # ============================================================================
    path('history/', views.InventoryHistoryListView.as_view(), name='history_list'),
    path('history/<int:pk>/', views.InventoryHistoryDetailView.as_view(), name='history_detail'),

    # ============================================================================
    # REPORT URLs (NEW)
    # ============================================================================
    path('reports/', views.ReportDashboardView.as_view(), name='report_dashboard'),
    path('reports/inventory-summary/', views.generate_inventory_summary_report, name='report_inventory_summary'),
    path('reports/low-stock/', views.generate_low_stock_report, name='report_low_stock'),
    path('reports/tender-status/', views.generate_tender_status_report, name='report_tender_status'),
    path('reports/valuation/', views.generate_valuation_report, name='report_valuation'),
    path('reports/maintenance/', views.generate_maintenance_report, name='report_maintenance'),
    path('reports/export/<str:report_type>/csv/', views.export_report_csv, name='export_report_csv'),
    # Legacy report URLs
    path('depreciation-report/', views.depreciation_report_view, name='depreciation_report'),

    # ============================================================================
    # Authentication URLs
    # ============================================================================
    path('signup/', SignUpView.as_view(), name='signup'),
    path('login/', auth_views.LoginView.as_view(template_name='inventory/login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(template_name='inventory/logout.html'), name='logout'),

    # ============================================================================
    # Miscellaneous URLs
    # ============================================================================
    path('items/export-pdf/', views.export_inventory_pdf, name='item_export_pdf'),
    
    # ============================================================================
    # Multi Form Index URLs
    # ============================================================================
    path('multi/forms/', views.multi_form_index, name='multi_forms'),

    # ============================================================================
    # Transaction URLs
    # ============================================================================
    path('transactions/', views.TransactionListView.as_view(), name='transaction_list'),
    path('transactions/create/', views.TransactionCreateView.as_view(), name='transaction_create'),
    path('transactions/<int:pk>/', views.TransactionDetailView.as_view(), name='transaction_detail'),
    path('transactions/<int:pk>/update/', views.TransactionUpdateView.as_view(), name='transaction_update'),
    path('transactions/<int:pk>/delete/', views.TransactionDeleteView.as_view(), name='transaction_delete'),
    path('transactions/bulk-import/', views.BulkTransactionImportView.as_view(), name='transaction_bulk_import'),
    
    # ============================================================================
    # AJAX endpoints
    # ============================================================================
    path('api/item/<int:item_id>/stock-info/', views.get_item_stock_info, name='item_stock_info_api'),
    path('api/transactions/summary/', views.transaction_summary_api, name='transaction_summary_api'),
    path('api/item/<int:item_id>/depreciation-data/', views.get_item_depreciation_data, name='item_depreciation_data_api'),
    path('api/item/<int:item_id>/quick-disposal/', views.quick_item_disposal, name='quick_item_disposal_api'),
    path('api/item/<int:item_id>/schedule-maintenance/', views.schedule_maintenance_ajax, name='schedule_maintenance_api'),
    path('api/update-item-tender-status/<int:item_id>/', views.update_item_tender_status, name='update_item_tender_status_api'),
    # ============================================================================
    # WORKFLOW GUIDANCE URLs (NEW)
    # ============================================================================
    path('workflow/', views.WorkflowGuideView.as_view(), name='workflow_guide'),
    path('workflow/quick-access/', views.QuickAccessDashboardView.as_view(), name='quick_access_dashboard'),
    path('workflow/api/<str:role>/', views.RoleBasedWorkflowAPIView.as_view(), name='workflow_api'),
    path('workflow/complete-step/<str:step_id>/', views.WorkflowCompletionView.as_view(), name='complete_workflow_step'),
    path('workflow/training/', views.TrainingMaterialsView.as_view(), name='training_materials'),

    # ============================================================================
    # DOCUMENTATION URLs (NEW)
    # ============================================================================
    path('documentation/', views.DocumentationView.as_view(), name='documentation'),
    path('documentation/pdf/', views.documentation_pdf_view, name='documentation_pdf'),
    
    # ============================================================================
    # AUTOMATION DOCUMENTATION URLs
    # ============================================================================
    path('documentation/automation/', views.AutomationDocumentationView.as_view(), name='automation_documentation'),
    path('documentation/automation/pdf/', views.automation_documentation_pdf_view, name='automation_documentation_pdf'),
    
    # ============================================================================
    # HELP GUIDE URLs
    # ============================================================================
    path('help/', views.InventoryHelpView.as_view(), name='inventory_help'),
    path('help/depreciation/', views.DepreciationGuideView.as_view(), name='depreciation_guide'),
    path('help/tender/', views.TenderManagementGuideView.as_view(), name='tender_guide'),
    path('help/asset-classification/', views.AssetClassificationGuideView.as_view(), name='asset_classification_guide'),
    
    # EXPORT CATALOG PDF
    path('catalog/', views.InventoryCatalogView.as_view(), name='inventory_catalog'),
    path('catalog/export-pdf/', views.export_inventory_pdf, name='export_inventory_pdf'),

    # Make workflow guide the default page (optional - you can keep index as default)
    # path('', views.WorkflowGuideView.as_view(), name='index'),
]
