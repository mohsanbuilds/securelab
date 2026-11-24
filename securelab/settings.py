"""
Django settings for securelab project.

Loads sensitive values from environment variables via python-dotenv.
"""

import os
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote
from dotenv import load_dotenv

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
db_sslmode = os.environ.get('DB_SSLMODE', '')

if database_url:
    # Managed PostgreSQL connection URL (e.g. AWS RDS, Neon, Supabase, Render, Railway)
    parsed_db = urlparse(database_url)
    db_engine = os.environ.get('DB_ENGINE', 'django.db.backends.postgresql')
    if parsed_db.scheme in ('postgres', 'postgresql'):
        db_engine = 'django.db.backends.postgresql'
    elif parsed_db.scheme == 'sqlite':
        db_engine = 'django.db.backends.sqlite3'

    query_params = parse_qs(parsed_db.query)
    ssl_mode_param = query_params.get('sslmode', [db_sslmode])[0] if (query_params.get('sslmode') or db_sslmode) else None

    db_options = {}
    if ssl_mode_param:
        db_options['sslmode'] = ssl_mode_param

    DATABASES = {
        'default': {
            'ENGINE': db_engine,
            'NAME': unquote(parsed_db.path.lstrip('/')),
            'USER': unquote(parsed_db.username or ''),
            'PASSWORD': unquote(parsed_db.password or ''),
            'HOST': parsed_db.hostname or 'localhost',
            'PORT': str(parsed_db.port or '5432'),
            'CONN_MAX_AGE': conn_max_age,
            'OPTIONS': db_options,
        }
    }
else:
    # Discrete connection parameters (preserves existing local configuration)
    db_options = {}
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

EMAIL_BACKEND = os.environ.get(
    'EMAIL_BACKEND',
    'django.core.mail.backends.smtp.EmailBackend',
)
EMAIL_HOST = os.environ.get('EMAIL_HOST', 'smtp.gmail.com')
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', '587'))
EMAIL_USE_TLS = os.environ.get('EMAIL_USE_TLS', 'True').lower() in ('true', '1', 'yes')
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL') or (
    f"SecureLab <{EMAIL_HOST_USER}>" if EMAIL_HOST_USER else 'webmaster@localhost'
)
SERVER_EMAIL = EMAIL_HOST_USER or 'webmaster@localhost'
EMAIL_TIMEOUT = 15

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
