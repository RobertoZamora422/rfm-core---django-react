"""Configuración exclusiva de RFM Operaciones Ensayo. Nunca usar en CORE producción."""
import os
from pathlib import Path
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured

os.environ["PYTHON_DOTENV_DISABLED"] = "1"
modo = os.environ.get("RFM_ENSAYO_MODE")
if modo not in {"local", "cloud"}:
    raise ImproperlyConfigured("Este ambiente requiere RFM_ENSAYO_MODE=local o cloud.")

raiz = Path(__file__).resolve().parents[2]
if modo == "local":
    # Rechazar explícitamente cualquier conexión externa heredada.
    if os.environ.get("DATABASE_URL"):
        raise ImproperlyConfigured("El ensayo local no admite DATABASE_URL.")
    os.environ.update(DJANGO_DEBUG="True", DJANGO_ALLOWED_HOSTS=os.environ.get("RFM_ENSAYO_HOST", "127.0.0.1"),
                      DJANGO_SECRET_KEY=os.environ.get("RFM_ENSAYO_SECRET", "solo-ensayo-local-desarrollo"))
else:
    url = urlsplit(os.environ.get("DATABASE_URL", ""))
    esperado = os.environ.get("RFM_ENSAYO_DB_HOST", "")
    if not esperado or url.hostname != esperado or url.path != "/rfm_ensayo" or not url.scheme.startswith("postgres"):
        raise ImproperlyConfigured("La conexión no corresponde a la base independiente rfm_ensayo.")
    host = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "")
    if not host.endswith(".onrender.com"):
        raise ImproperlyConfigured("El entorno cloud de ensayo exige un hostname propio de Render.")
    os.environ.update(DJANGO_DEBUG="False", DJANGO_ALLOWED_HOSTS=host,
                      CORS_ALLOWED_ORIGINS="https://"+host, CSRF_TRUSTED_ORIGINS="https://"+host,
                      FRONTEND_PUBLIC_URL="https://"+host, DATABASE_CONN_MAX_AGE="0")

from .settings import *  # noqa: E402,F403

ROOT_URLCONF = "config.urls_ensayo"
FRONTEND_DIST = raiz / "frontend" / "dist"
# Archivos de código e idioma de OCR servidos por el mismo host, jamás por CDN de terceros.
WHITENOISE_ROOT = str(FRONTEND_DIST)
WHITENOISE_AUTOREFRESH = DEBUG  # noqa: F405
WHITENOISE_MAX_AGE = 3600
if modo == "local":
    directorio = raiz / ".rfm-ensayo"
    directorio.mkdir(exist_ok=True)
    if directorio.is_symlink() or (directorio / "ensayo.sqlite3").is_symlink():
        raise ImproperlyConfigured("La ruta del ensayo no puede ser un enlace simbólico.")
    DATABASES = {"default": {"ENGINE":"django.db.backends.sqlite3",
                              "NAME": directorio / "ensayo.sqlite3"}}
    STATIC_ROOT = directorio / "staticfiles"
# El panel aislado no acepta solicitudes públicas de cotización.
MIDDLEWARE = ["config.middleware_ensayo.AislarEnsayo", *MIDDLEWARE]  # noqa: F405

# Nunca abrir conversaciones ni activar un transporte real en datos ficticios.
RFM_OPERACIONES_HABILITADO = True
RFM_MENSAJERIA_ASISTIDA = False
RFM_PASE_ENSAYO = True

# Laboratorio autónomo: la bandeja de reservas continúa en modo simulado.
# Solo settings_ensayo expone sus rutas; ningún secreto se guarda en Git.
RFM_META_ENSAYO = True
RFM_META_MODO = os.getenv("RFM_META_MODO", "simulado")
RFM_META_CLOUD = modo == "cloud"
RFM_META_VERSION_API = os.getenv("RFM_META_VERSION_API", "")
RFM_META_PHONE_ID = os.getenv("RFM_META_PHONE_ID", "")
RFM_META_WABA_ID = os.getenv("RFM_META_WABA_ID", "")
RFM_META_DESTINATARIOS = os.getenv("RFM_META_DESTINATARIOS", "")
RFM_META_ACCESS_TOKEN = os.getenv("RFM_META_ACCESS_TOKEN", "")
RFM_META_APP_SECRET = os.getenv("RFM_META_APP_SECRET", "")
RFM_META_VERIFY_TOKEN = os.getenv("RFM_META_VERIFY_TOKEN", "")
RFM_META_NUMERO_PRUEBA_VERIFICADO = os.getenv("RFM_META_NUMERO_PRUEBA_VERIFICADO", "").lower() == "true"
RFM_META_COSTO_CERO_VERIFICADO = os.getenv("RFM_META_COSTO_CERO_VERIFICADO", "").lower() == "true"
