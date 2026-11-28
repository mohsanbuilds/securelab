from django.apps import AppConfig
from django.conf import settings
from django.core.checks import Warning, register


@register()
def check_email_configuration(app_configs, **kwargs):
    """Warn without leaking secrets if SMTP backend lacks required credentials."""
    if getattr(settings, 'EMAIL_BACKEND', '') != 'django.core.mail.backends.smtp.EmailBackend':
        return []

    missing = []
    if not getattr(settings, 'EMAIL_HOST_USER', ''):
        missing.append('EMAIL_HOST_USER')
    if not getattr(settings, 'EMAIL_HOST_PASSWORD', ''):
        missing.append('EMAIL_HOST_PASSWORD')

    if not missing:
        return []

    return [
        Warning(
            f"SMTP backend is enabled but {', '.join(missing)} is empty.",
            hint=(
                'Configure EMAIL_HOST_USER and EMAIL_HOST_PASSWORD (Gmail App Password) '
                'in your runtime environment variables so SMTP authentication succeeds '
                'and DEFAULT_FROM_EMAIL does not fall back away from your Gmail sender.'
            ),
            id='accounts.W001',
        )
    ]


class AccountsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'accounts'
