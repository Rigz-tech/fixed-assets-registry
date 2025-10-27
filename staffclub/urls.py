from django.urls import path

from . import views

app_name = 'staffclub'


urlpatterns = [
    # Landing page
    path('staffclub/', views.index, name='staffclub_home'),
]

