from django.urls import path

from . import views

app_name = 'PartialContent'

urlpatterns = [
    path('fetch_customuser_list/', views.fetch_customuser_list, name='fetch_customuser_list'),
    path('customuser_list_filter/', views.customuser_list_filter, name='customuser_list_filter'),
]