from .base import *

import os

# ------------------------------------------------------------------------------
# Core
# ------------------------------------------------------------------------------
DEBUG = False

# Comma-separated hostnames, e.g. "expiro-api.notoverlandtech.com"
ALLOWED_HOSTS = [h.strip() for h in os.getenv("ALLOWED_HOSTS", "").split(",") if h.strip()]

# ------------------------------------------------------------------------------
# CORS / CSRF  (comma-separated full origins, e.g. "https://your-app.vercel.app")
# ------------------------------------------------------------------------------
CORS_ALLOWED_ORIGINS = [o.strip() for o in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",") if o.strip()]
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.getenv("CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]
CORS_ALLOW_CREDENTIALS = True

# ------------------------------------------------------------------------------
# Security — TLS is terminated at nginx, which forwards X-Forwarded-Proto
# ------------------------------------------------------------------------------
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
