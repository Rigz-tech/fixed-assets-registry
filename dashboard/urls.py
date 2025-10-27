from django.urls import path

from .views import PharmacyDashboardView, download_report_pdf, q3_progress_report

app_name = 'dashboard_pharmacy'

urlpatterns = [
    path('dashboard/', PharmacyDashboardView.as_view(), name='pharmacy_dashboard'),
    path('q3-progress-report/', q3_progress_report, name='q3_progress_report'),
    path('download-q3-progress-report-pdf/', download_report_pdf, name='download_report_pdf'),
]