"""
URL configuration for core project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.shortcuts import redirect
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from pharmacy.views import PrescriptionItemViewSet

router = DefaultRouter()
router.register(r'presscription-items', PrescriptionItemViewSet, basename='prescriptionitem')

urlpatterns = [
    path('api/', include(router.urls)),
    path('admin/', admin.site.urls),
    
    # Redirect old login URLs to allauth
    path('login/', lambda request: redirect('/accounts/login/')),
    path('logout/', lambda request: redirect('/accounts/logout/')),
    path('', include('contract.urls')),
    path('', include('contract.customuser_urls')),

    path('', include('staffclub.urls')),
    path('inventory/', include('inventory.urls')),
    path('pharmacy/', include('pharmacy.urls')),
    path('locations/', include('locations.urls')),
    path('dashboard/pharmacy/', include('dashboard.urls')),
    path('PartialContent/', include('PartialContent.urls')),
    path('hr/', include('hr_app.urls')),
    path('courses/', include('course_generator.urls')),
    path('', include('theme.urls')),
    path('__reload__/', include('django_browser_reload.urls')),

    # Django-allauth URLs
    path('accounts/', include('allauth.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
