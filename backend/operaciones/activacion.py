"""Activación explícita y segura frente a despliegues escalonados."""
from django.conf import settings
from django.db import DatabaseError, connection
from django.db.migrations.recorder import MigrationRecorder

# Actualizar al incorporar una nueva migración necesaria para el módulo.
MIGRACION_REQUERIDA = "0009_corte_financiero"


def solicitada():
    return settings.RFM_OPERACIONES_HABILITADO


def disponible():
    """Sin flag o sin migración, CORE continúa sin consultar tablas operativas."""
    if not solicitada():
        return False
    try:
        recorder = MigrationRecorder(connection)
        return recorder.migration_qs.filter(
            app="operaciones", name=MIGRACION_REQUERIDA
        ).exists()
    except DatabaseError:
        return False
