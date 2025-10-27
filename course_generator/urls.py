from django.urls import path

from . import views

urlpatterns = [
    path('', views.course_generator, name='course_generator'),
    path('course/<uuid:course_id>/', views.course_detail, name='course_detail'),
    path('download/<uuid:content_id>/', views.download_content, name='download_content'),
    path('list/', views.course_list, name='course_list'),
]
