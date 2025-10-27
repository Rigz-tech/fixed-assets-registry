# contracts/urls.py
from django.urls import path

from .customuser_views import (
    CustomUserCreateView,
    CustomUserDetailView,
    CustomUserListView,
    CustomUserUpdateView,
    download_qr_code,
    generate_qr_code,
    user_profile,
)

app_name = 'customuser'

urlpatterns = [
    # User management
    path('users/customuser/list', CustomUserListView.as_view(), name='customuser_list'),
    path('users/customuser/create/', CustomUserCreateView.as_view(), name='customuser_create'),
    path('users/customuser/<int:pk>/', CustomUserDetailView.as_view(), name='customuser_detail'),
    path('users/customuser/<int:user_id>/qr/generate/', generate_qr_code, name='generate_qr_code'),
    path('users/customuser/<int:user_id>/qr/download/', download_qr_code, name='download_qr_code'),
    
    # Profile management
    path('users/customuser/profile/', user_profile, name='customuser_profile'),
    path('users/customuser/<int:pk>/edit/', CustomUserUpdateView.as_view(), name='customuser_edit'),
    
    # Authentication handled by django-allauth
]