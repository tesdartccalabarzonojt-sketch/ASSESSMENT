from django.urls import path
from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),

    path('qualifications/', views.qualifications_list, name='qualifications'),
    path('qualifications/import/', views.qualifications_import, name='qualifications_import'),

    path('assessors/', views.assessors_list, name='assessors'),

    path('applicants/', views.applicants_list, name='applicants'),
    path('records/import/', views.records_import, name='records_import'),

    path('schedules/', views.schedules_list, name='schedules'),
    path('schedules/<int:pk>/', views.schedule_detail, name='schedule_detail'),

    path('reports/', views.reports, name='reports'),
    path('reports/export.csv', views.export_records_csv, name='export_records_csv'),
]
