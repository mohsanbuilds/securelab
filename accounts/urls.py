from django.urls import path, reverse_lazy
from django.contrib.auth import views as auth_views
from django.conf import settings
from . import views
from .forms import LoginForm, AdminPasswordResetForm

app_name = 'accounts'

urlpatterns = [
    # Registration & Email Verification
    path('register/', views.register, name='register'),
    path('verification-sent/', views.verification_sent, name='verification_sent'),
    path('activate/<uidb64>/<token>/', views.activate, name='activate'),
    path('resend-verification/', views.resend_verification, name='resend_verification'),

    # Authentication
    path('login/', auth_views.LoginView.as_view(
        template_name='accounts/login.html',
        authentication_form=LoginForm,
        redirect_authenticated_user=True,
    ), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),

    # Administrator-only login portal & password reset flow
    path('admin-login/', views.admin_login, name='admin_login'),
    path('admin-password-reset/', auth_views.PasswordResetView.as_view(
        template_name='accounts/admin_password_reset.html',
        form_class=AdminPasswordResetForm,
        email_template_name='accounts/admin_password_reset_email.html',
        subject_template_name='accounts/admin_password_reset_subject.txt',
        extra_email_context={'site_url': getattr(settings, 'SITE_URL', '')},
        success_url=reverse_lazy('accounts:admin_password_reset_done'),
    ), name='admin_password_reset'),
    path('admin-password-reset/done/', auth_views.PasswordResetDoneView.as_view(
        template_name='accounts/admin_password_reset_done.html',
    ), name='admin_password_reset_done'),
    path('admin-password-reset-confirm/<uidb64>/<token>/', views.AdminPasswordResetConfirmView.as_view(
        template_name='accounts/admin_password_reset_confirm.html',
        success_url=reverse_lazy('accounts:admin_password_reset_complete'),
    ), name='admin_password_reset_confirm'),
    path('admin-password-reset/complete/', auth_views.PasswordResetCompleteView.as_view(
        template_name='accounts/admin_password_reset_complete.html',
    ), name='admin_password_reset_complete'),

    # Password Reset (Django built-in secure flow)
    path('password-reset/', auth_views.PasswordResetView.as_view(
        template_name='accounts/password_reset.html',
        email_template_name='accounts/password_reset_email.html',
        subject_template_name='accounts/password_reset_subject.txt',
        extra_email_context={'site_url': getattr(settings, 'SITE_URL', '')},
        success_url=reverse_lazy('accounts:password_reset_done'),
    ), name='password_reset'),
    path('password-reset/done/', auth_views.PasswordResetDoneView.as_view(
        template_name='accounts/password_reset_done.html',
    ), name='password_reset_done'),
    path('password-reset-confirm/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(
        template_name='accounts/password_reset_confirm.html',
        success_url=reverse_lazy('accounts:password_reset_complete'),
    ), name='password_reset_confirm'),
    path('password-reset-complete/', auth_views.PasswordResetCompleteView.as_view(
        template_name='accounts/password_reset_complete.html',
    ), name='password_reset_complete'),
]
