from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import connection
from django.db.migrations.recorder import MigrationRecorder
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from .activacion import MIGRACION_REQUERIDA
from .models import Jornada
from negocio.models import Persona


@override_settings(ALLOWED_HOSTS=["testserver"], RFM_OPERACIONES_HABILITADO=False)
class ActivacionTests(APITestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user("core-prueba", password="clave-prueba", is_staff=True)
        self.caja = get_user_model().objects.create_user("caja-prueba", password="clave-prueba")
        self.caja.groups.add(Group.objects.create(name="RFM Caja"))
        self.persona = Persona.objects.create(nombre="Ficticia", telefono="0990000000", telefono_normalizado="+593990000000")
        self.client.force_authenticate(self.admin)
        self.fecha = timezone.localdate()
        self.jornada = f"/api/operaciones/jornadas/{self.fecha}/"

    def verificar_core(self):
        me = self.client.get("/api/auth/me/")
        self.assertEqual(me.status_code, 200)
        self.assertFalse(me.data["operaciones_habilitado"])
        self.assertIsNone(me.data["rol_operaciones"])
        for url in ("/api/personas/", f"/api/personas/{self.persona.pk}/",
                    "/api/personas/resumen/", "/api/personas/?clasificacion=interesado",
                    "/api/personas/coincidencias/?buscar=Ficticia", "/api/inicio-resumen/",
                    f"/api/dashboard-financiero/?mes={self.fecha.month}&anio={self.fecha.year}",
                    f"/api/reportes/financiero/?mes={self.fecha.month}&anio={self.fecha.year}"):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, url)
        self.assertIsNone(self.client.get(f"/api/personas/{self.persona.pk}/").data["reservas_operativas"])

    def test_desactivado_conserva_core_y_bloquea_lectura_y_escritura_operativas(self):
        self.verificar_core()
        self.assertEqual(self.client.get("/api/ready/").status_code, 200)
        self.assertEqual(self.client.get(self.jornada).status_code, 403)
        self.assertEqual(self.client.put(self.jornada, {"umbral_alerta": 250, "edicion": "Especial"}).status_code, 403)
        self.assertFalse(Jornada.objects.exists())
        self.client.force_authenticate(None)
        response = self.client.post("/api/auth/login/", {"username":"core-prueba","password":"clave-prueba"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["user"]["operaciones_habilitado"])
        self.assertEqual(self.client.post("/api/auth/login/", {"username":"caja-prueba","password":"clave-prueba"}).status_code, 400)

    @override_settings(RFM_OPERACIONES_HABILITADO=True)
    def test_solicitud_sin_migracion_falla_cerrada(self):
        MigrationRecorder(connection).record_unapplied("operaciones", MIGRACION_REQUERIDA)
        try:
            self.verificar_core()
            self.assertEqual(self.client.get("/api/ready/").status_code, 503)
            self.assertEqual(self.client.get("/api/operaciones/semana/").status_code, 403)
        finally:
            MigrationRecorder(connection).record_applied("operaciones", MIGRACION_REQUERIDA)

    @override_settings(RFM_OPERACIONES_HABILITADO=True)
    def test_migrado_y_habilitado_respeta_roles(self):
        self.assertEqual(self.client.get("/api/ready/").status_code, 200)
        self.assertTrue(self.client.get("/api/auth/me/").data["operaciones_habilitado"])
        self.assertEqual(self.client.get("/api/operaciones/semana/").status_code, 200)
        self.client.force_authenticate(self.caja)
        self.assertEqual(self.client.get("/api/auth/me/").data["rol_operaciones"], "caja")
        self.assertEqual(self.client.get("/api/operaciones/semana/").status_code, 200)
        self.assertEqual(self.client.get("/api/personas/").status_code, 403)
