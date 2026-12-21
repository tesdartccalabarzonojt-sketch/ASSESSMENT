from django.conf import settings
from django.urls import path, re_path
from django.views.static import serve
from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('process-video/', views.process_video, name='process_video'),
    path('records/import/', views.records_import, name='records_import'),
    path('media/assessment-certification-process.mp4', views.assessment_video, name='assessment_video'),
]

# Dev static serving with HTTP Range support (needed for video seeking in browsers).
if settings.DEBUG:
    urlpatterns += [
        re_path(r'^static/(?P<path>.*)$', serve, {'document_root': settings.BASE_DIR / 'core' / 'static'}),
    ]
