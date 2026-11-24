from django.urls import path
from . import views

app_name = 'dashboard'

urlpatterns = [
    # User dashboard
    path('', views.home, name='home'),
    path('upload/', views.upload_document, name='upload'),
    path('message/', views.send_message, name='send_message'),
    path('document/<int:pk>/download/', views.serve_document, name='serve_document'),

    # Admin dashboard
    path('admin-panel/', views.admin_dashboard, name='admin_dashboard'),
    path('admin-panel/reply/<int:pk>/', views.admin_reply, name='admin_reply'),
    path('admin-panel/document/<int:pk>/status/', views.update_document_status, name='update_status'),
]

