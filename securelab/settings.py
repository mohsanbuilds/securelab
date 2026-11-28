"""
Django settings for securelab project.

Loads sensitive values from environment variables via python-dotenv.
"""

import os
from pathlib import Path
from dotenv import load_dotenv
import dj_database_url

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Load .env file
load_dotenv(BASE_DIR / '.env')

# ----- Security & Environment -----

DEBUG = os.environ.get('DEBUG', 'True').lower() in ('true', '1', 'yes')

SECRET_KEY = os.environ.get('SECRET_KEY')
if DEBUG:
    if not SECRET_KEY:
        SECRET_KEY = 'django-insecure-dev-only-local-secret-key-change-in-production'
else:
    # In production, enforce a robust SECRET_KEY with no insecure fallbacks
    if not SECRET_KEY or SECRET_KEY.startswith('django-insecure-') or len(SECRET_KEY) < 50 or len(set(SECRET_KEY)) < 5:
        from django.core.exceptions import ImproperlyConfigured
        raise ImproperlyConfigured(
            'In production (DEBUG=False), a strong SECRET_KEY environment variable is required '
            '(at least 50 characters, not starting with "django-insecure-").'
        )

ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get('ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',')
    if h.strip()
]

# CSRF Trusted Origins for HTTPS production deployment & local development
csrf_trusted_raw = os.environ.get('CSRF_TRUSTED_ORIGINS', '')
if csrf_trusted_raw:
    CSRF_TRUSTED_ORIGINS = [
        origin.strip()
        for origin in csrf_trusted_raw.split(',')
        if origin.strip()
    ]
else:
    # Default: auto-derive origins from ALLOWED_HOSTS for development and HTTPS domains
    CSRF_TRUSTED_ORIGINS = []
    for host in ALLOWED_HOSTS:
        h = host.strip()
        if h and h != '*':
            if h in ('localhost', '127.0.0.1'):
                CSRF_TRUSTED_ORIGINS.extend([f'http://{h}', f'http://{h}:8000'])
            else:
                CSRF_TRUSTED_ORIGINS.append(f'https://{h}')

# Canonical Public Site URL (e.g., https://securelab.yourdomain.com or http://127.0.0.1:8000)
SITE_URL = os.environ.get('SITE_URL', '').rstrip('/')

# ----- Application definition -----

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # Local apps
    'accounts',
    'dashboard',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'securelab.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'securelab.wsgi.application'

# ----- Database -----

database_url = os.environ.get('DATABASE_URL')
conn_max_age = int(os.environ.get('CONN_MAX_AGE', '60' if not DEBUG else '0'))

if database_url:
    # Managed PostgreSQL (Neon, Supabase, RDS, etc.) parsed via dj-database-url
    # ssl_require=True automatically enforces SSL (sslmode='require') for Neon
    DATABASES = {
        'default': dj_database_url.config(
            env='DATABASE_URL',
            conn_max_age=conn_max_age,
            conn_health_checks=True,
            ssl_require=True,
        )
    }
else:
    # Discrete connection parameters (preserves existing local configuration)
    db_options = {}
    db_sslmode = os.environ.get('DB_SSLMODE', '')
    if db_sslmode:
        db_options['sslmode'] = db_sslmode

    DATABASES = {
        'default': {
            'ENGINE': os.environ.get('DB_ENGINE', 'django.db.backends.postgresql'),
            'NAME': os.environ.get('DB_NAME', 'civicdesk_lab_dev'),
            'USER': os.environ.get('DB_USER', 'civicdesk_app'),
            'PASSWORD': os.environ.get('DB_PASSWORD', ''),
            'HOST': os.environ.get('DB_HOST', 'localhost'),
            'PORT': os.environ.get('DB_PORT', '5432'),
            'CONN_MAX_AGE': conn_max_age,
            'OPTIONS': db_options,
        }
    }

# ----- Password validation -----

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# ----- Internationalization -----

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

# ----- Static files -----

STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'
WHITENOISE_MANIFEST_STRICT = False
STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage',
    },
}

# ----- Media files (private uploads) -----

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

# ----- Authentication -----

LOGIN_URL = '/accounts/login/'
LOGIN_REDIRECT_URL = '/dashboard/'
LOGOUT_REDIRECT_URL = '/accounts/login/'

# ----- Email -----


def _env_str(env, name, default=''):
    """Read a stripped env var string (unwrapping matching outer quotes), or default if blank."""
    value = env.get(name)
    if value is None:
        return default
    cleaned = str(value).strip()
    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in ('"', "'"):
        cleaned = cleaned[1:-1].strip()
    return cleaned if cleaned else default


def _env_bool(env, name, default=False):
    """Parse a boolean environment variable safely."""
    cleaned = _env_str(env, name, '')
    if not cleaned:
        return default
    normalized = cleaned.lower()
    if normalized in ('true', '1', 'yes', 'on'):
        return True
    if normalized in ('false', '0', 'no', 'off'):
        return False
    from django.core.exceptions import ImproperlyConfigured
    raise ImproperlyConfigured(f'Invalid boolean value for environment variable {name}.')


def _env_int(env, name, default):
    """Parse an integer environment variable safely."""
    cleaned = _env_str(env, name, '')
    if not cleaned:
        return default
    try:
        return int(cleaned)
    except ValueError as exc:
        from django.core.exceptions import ImproperlyConfigured
        raise ImproperlyConfigured(f'Invalid integer value for environment variable {name}.') from exc


def build_email_settings(env):
    """Resolve SMTP and sender settings cleanly from environment variables."""
    email_backend = _env_str(
        env,
        'EMAIL_BACKEND',
        'django.core.mail.backends.smtp.EmailBackend',
    )
    email_host = _env_str(env, 'EMAIL_HOST', 'smtp.gmail.com')
    email_port = _env_int(env, 'EMAIL_PORT', 587)
    email_use_tls = _env_bool(env, 'EMAIL_USE_TLS', True)
    email_host_user = _env_str(env, 'EMAIL_HOST_USER', '')
    email_host_password = (env.get('EMAIL_HOST_PASSWORD') or '').strip()

    raw_default_from = _env_str(env, 'DEFAULT_FROM_EMAIL', '')
    if raw_default_from and raw_default_from.lower() != 'webmaster@localhost':
        default_from_email = raw_default_from
    elif email_host_user:
        default_from_email = f'SecureLab <{email_host_user}>'
    else:
        default_from_email = 'SecureLab <noreply@securelab.local>'

    server_email = email_host_user or default_from_email
    email_timeout = _env_int(env, 'EMAIL_TIMEOUT', 15)

    return {
        'EMAIL_BACKEND': email_backend,
        'EMAIL_HOST': email_host,
        'EMAIL_PORT': email_port,
        'EMAIL_USE_TLS': email_use_tls,
        'EMAIL_HOST_USER': email_host_user,
        'EMAIL_HOST_PASSWORD': email_host_password,
        'DEFAULT_FROM_EMAIL': default_from_email,
        'SERVER_EMAIL': server_email,
        'EMAIL_TIMEOUT': email_timeout,
    }


_email_cfg = build_email_settings(os.environ)
EMAIL_BACKEND = _email_cfg['EMAIL_BACKEND']
EMAIL_HOST = _email_cfg['EMAIL_HOST']
EMAIL_PORT = _email_cfg['EMAIL_PORT']
EMAIL_USE_TLS = _email_cfg['EMAIL_USE_TLS']
EMAIL_HOST_USER = _email_cfg['EMAIL_HOST_USER']
EMAIL_HOST_PASSWORD = _email_cfg['EMAIL_HOST_PASSWORD']
DEFAULT_FROM_EMAIL = _email_cfg['DEFAULT_FROM_EMAIL']
SERVER_EMAIL = _email_cfg['SERVER_EMAIL']
EMAIL_TIMEOUT = _email_cfg['EMAIL_TIMEOUT']

# Token validity timeout in seconds (24 hours)
PASSWORD_RESET_TIMEOUT = 86400

# ----- File upload limits -----

MAX_UPLOAD_SIZE_MB = 10
DATA_UPLOAD_MAX_MEMORY_SIZE = MAX_UPLOAD_SIZE_MB * 1024 * 1024  # 10 MB

# ----- Default primary key field type -----

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# ----- Production security (applied when DEBUG=False) -----

if not DEBUG:
    SECURE_BROWSER_XSS_FILTER = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    X_FRAME_OPTIONS = 'DENY'
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = int(os.environ.get('SECURE_HSTS_SECONDS', 31536000))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = os.environ.get('SECURE_HSTS_INCLUDE_SUBDOMAINS', 'True').lower() in ('true', '1')
    # HSTS preload is disabled until production domain and HTTPS certificates are fully validated
    SECURE_HSTS_PRELOAD = os.environ.get('SECURE_HSTS_PRELOAD', 'False').lower() in ('true', '1')
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
