#!/bin/sh
set -eu
# settings_ensayo rechaza bases ajenas o hosts no coincidentes antes de cualquier migración.
python manage.py migrate --noinput
python manage.py collectstatic --noinput
if [ -n "${DJANGO_SUPERUSER_PASSWORD:-}" ]; then
  DJANGO_SUPERUSER_USERNAME=ensayo-admin python manage.py create_admin_from_env
fi
exec gunicorn config.wsgi:application --bind "0.0.0.0:${PORT:-10000}" --workers 1 --threads 4 --timeout 90
