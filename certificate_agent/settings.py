"""
Django settings for certificate_agent project.
The Certificate Agent - HackIndia PS-01
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Load environment variables from .env file
load_dotenv(BASE_DIR / '.env')

# Quick-start development settings - unsuitable for production
SECRET_KEY = os.getenv('SECRET_KEY', 'django-insecure-hackindia-cert-agent-dev-key-2026-xyz')

# Production: DEBUG defaults to False unless explicitly set to True/1 in environment
DEBUG = os.getenv('DEBUG', 'False').lower() in ('true', '1', 't')

ALLOWED_HOSTS = [h.strip() for h in os.getenv('ALLOWED_HOSTS', 'localhost,127.0.0.1,testserver').split(',') if h.strip()]
if DEBUG and 'testserver' not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append('testserver')
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.getenv('CSRF_TRUSTED_ORIGINS', '').split(',') if o.strip()]

# Rejected development default keys for production startup guard
DEV_KEYS = (
    'django-insecure-hackindia-cert-agent-dev-key-2026-xyz',
    'hackindia-2026-hmac-sha256-secret-seed-key',
    'hackindia2026'
)

# Custom Certificate Agent Settings
SITE_URL = os.getenv('SITE_URL', os.getenv('BASE_URL', 'http://127.0.0.1:8000')).rstrip('/')
BASE_URL = SITE_URL
TRUST_PROXY = os.getenv('TRUST_PROXY', '0').lower() in ('1', 'true', 't')
HMAC_SECRET_KEY = os.getenv('HMAC_SECRET_KEY', DEV_KEYS[1])

# Admin Bootstrap Credentials
ADMIN_SEED_USERNAME = os.getenv('ADMIN_SEED_USERNAME', 'admin')
ADMIN_SEED_PASSWORD = os.getenv('ADMIN_SEED_PASSWORD', DEV_KEYS[2])
SHOW_DEMO_CREDENTIALS = os.getenv('SHOW_DEMO_CREDENTIALS', 'True' if DEBUG else 'False').lower() in ('true', '1', 't')

# Rendering Engine Toggle (1 = Playwright/ffmpeg enabled; 0 = serve pre-rendered bundle only)
RENDER_ENABLED = os.getenv('RENDER_ENABLED', '1' if DEBUG else '0').lower() in ('1', 'true', 't')

# ------------------------------------------------------------------------------
# Production Strict Security Guard: Refuse to start if dev secrets are used in production
# ------------------------------------------------------------------------------
if not DEBUG:
    if not SECRET_KEY or SECRET_KEY == DEV_KEYS[0] or SECRET_KEY.startswith('django-insecure'):
        raise ValueError(
            "CRITICAL SECURITY CONFIGURATION ERROR:\n"
            "SECRET_KEY is missing or using default development key while DEBUG is False.\n"
            "You MUST set a unique, unguessable SECRET_KEY in your production environment."
        )
    if not HMAC_SECRET_KEY or HMAC_SECRET_KEY == DEV_KEYS[1]:
        raise ValueError(
            "CRITICAL SECURITY CONFIGURATION ERROR:\n"
            "HMAC_SECRET_KEY is missing or using development default while DEBUG is False.\n"
            "You MUST set a secure HMAC_SECRET_KEY in your production environment."
        )
    if ADMIN_SEED_PASSWORD == DEV_KEYS[2]:
        raise ValueError(
            "CRITICAL SECURITY CONFIGURATION ERROR:\n"
            "ADMIN_SEED_PASSWORD is still set to development default while DEBUG is False.\n"
            "You MUST change ADMIN_SEED_PASSWORD before deploying."
        )

    # Production Cookie Security & Proxy HSTS
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    if TRUST_PROXY:
        SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
        SECURE_SSL_REDIRECT = True
        SECURE_HSTS_SECONDS = 31536000
        SECURE_HSTS_INCLUDE_SUBDOMAINS = True
        SECURE_HSTS_PRELOAD = True

# Application definition
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'whitenoise.runserver_nostatic',
    'django.contrib.staticfiles',
    # Project Apps
    'certificates.apps.CertificatesConfig',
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

ROOT_URLCONF = 'certificate_agent.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [
            BASE_DIR / 'frontend' / 'templates',
        ],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'certificate_agent.wsgi.application'

# Database: SQLite locally, Postgres in production via DATABASE_URL
import dj_database_url
DATABASE_URL = os.getenv('DATABASE_URL', '').strip()
if DATABASE_URL:
    DATABASES = {
        'default': dj_database_url.config(
            default=DATABASE_URL,
            conn_max_age=600,
            conn_health_checks=True,
        )
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

# Internationalization
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

# Static files (CSS, JavaScript, Images) with WhiteNoise
STATIC_URL = '/static/'
STATICFILES_DIRS = [
    BASE_DIR / 'frontend' / 'static',
]
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'

# Media files (Event logos, certificate downloads)
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

# Authentication URLs
LOGIN_URL = 'login'
LOGIN_REDIRECT_URL = 'organizer_dashboard'
LOGOUT_REDIRECT_URL = 'login'

# AI Agent Configuration (Phase 6)
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY', '').strip()
OPENAI_MODEL = os.getenv('OPENAI_MODEL', 'gpt-4o-mini').strip()
AI_MONTHLY_CALL_LIMIT = int(os.getenv('AI_MONTHLY_CALL_LIMIT', '500'))
AI_MAX_ROWS_PER_RUN = int(os.getenv('AI_MAX_ROWS_PER_RUN', '50'))
AI_REQUEST_TIMEOUT = 20
AI_MAX_RETRIES = 2
