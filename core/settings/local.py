


from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env", override=True)

from .base import *

DEBUG = True
ALLOWED_HOSTS = ["*"]
CORS_ALLOW_METHODS = [
    "GET",
    "POST",
    "PUT",
    "DELETE",
    "PATCH",
    "OPTIONS",
]


CSRF_TRUSTED_ORIGINS = [
    "http://10.10.13.121:5173",
    "https://api.expiro.fr",
    "https://api.expiro.eu",
    "https://expiro-seven.vercel.app",
    "https://zznkjkkp-8000.inc1.devtunnels.ms",

]


CORS_ALLOW_CREDENTIALS = True

CORS_ALLOWED_ORIGINS = [
    "http://localhost:3000",
    "http://localhost:5173",
    # "http://10.10.13.121:3000",
    "http://localhost:5173",
    "http://10.10.13.121:5173",
    "https://expiro-seven.vercel.app",
    "https://api.expiro.fr",
    "https://api.expiro.eu",
    "https://zznkjkkp-8001.inc1.devtunnels.ms",
]


SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
