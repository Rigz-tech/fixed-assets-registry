from django.urls import path

from . import views

# app_name = 'theme'  # optional but recommended

urlpatterns = [
    path('test_tailwind/', views.test_tailwind, name='test_tailwind'),
]
