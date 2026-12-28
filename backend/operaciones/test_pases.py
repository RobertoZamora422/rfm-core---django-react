from datetime import timedelta
from io import BytesIO
from unittest.mock import patch
from uuid import uuid4
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.utils import timezone
from rest_framework.test import APITestCase
from PIL import Image
from . import services as svc, pases
from .models import PaseDigital, Reserva, Ingreso


class PasesTests(APITestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user(username="admin-pase", is_staff=True)
        self.client.force_authenticate(self.admin)
        self.hoy = timezone.localdate()
        self.fecha = self.hoy + timedelta(days=1)
        svc.configurar(self.fecha, self.admin, 100, "Navideña")
        m, _ = svc.capturar(dict(cuenta="Pichincha", referencia="pase-test", fecha=self.hoy,
            pagador="Persona ficticia", valor=15000), self.admin)
        svc.verificar(m.id, self.admin)
        self.rid = svc.aplicar(self.fecha, m.id, self.admin,
            grupo=dict(grupo="Coral", responsable="Ficticio", telefono_contacto="0990000000",
                personas=17, menu="Cena", tarifa=2100, hora="19:30"))["reserva_id"]
        self.base = f"/api/operaciones/jornadas/{self.fecha}/grupos/{self.rid}/"
        self.url = "/api/operaciones/pases/"
        self.factura = dict(identificacion="0000000000", nombres_factura="Ficticio",
            direccion_factura="Simulada", telefono_factura="000", correo_factura="ejemplo@example.test")

    def editar(self, **datos):
        r = Reserva.objects.get(pk=self.rid)
        response = self.client.post(self.base+"editar/", dict(revision=r.revision, **datos), format="json")
        self.assertEqual(response.status_code, 200, response.data)
        return response

    def emitir(self):
        self.editar(**self.factura)
        return PaseDigital.objects.get(reserva_id=self.rid)

    def rol(self, nombre):
        u = get_user_model().objects.create_user(username="pase-"+nombre)
        u.groups.add(Group.objects.get_or_create(name="RFM "+nombre)[0])
        self.client.force_authenticate(u)

    def validar(self, p):
        return self.client.post(self.url+"validar/", {"codigo": pases.formato(p.codigo)}, format="json")

    def ingreso(self, p, n, intento=None):
        return self.client.post(self.url+"entrada/", dict(codigo=pases.formato(p.codigo), cantidad=n,
            intento=intento or str(uuid4())), format="json")

    def imagen(self, p):
        return self.client.get(self.url+f"{p.id}/imagen/")

    def test_emision_idempotente_png_privado(self):
        self.assertFalse(PaseDigital.objects.exists())
        p = self.emitir()
        self.editar(**self.factura)
        self.assertEqual(PaseDigital.objects.count(), 1)
        response = self.imagen(p)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/png")
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertEqual(Image.open(BytesIO(response.content)).size, (1080, 1360))
        self.assertEqual(response.content, self.imagen(p).content)
        self.assertEqual(self.validar(p).data["estado"], "otra_fecha")
        self.rol("Puerta")
        self.assertEqual(self.imagen(p).status_code, 403)
        self.assertEqual(self.validar(p).status_code, 200)
        self.rol("Atención")
        self.assertEqual(self.validar(p).status_code, 403)
        self.assertEqual(self.ingreso(p, 1).status_code, 403)

    def test_tandas_con_limite_e_idempotencia(self):
        p = self.emitir()
        self.rol("Puerta")
        self.assertEqual(self.ingreso(p, 1).status_code, 409)
        with patch("operaciones.pases.timezone.localdate", return_value=self.fecha):
            self.assertEqual(self.validar(p).data["estado"], "vigente")
            self.assertEqual(Ingreso.objects.filter(reserva_id=self.rid).count(), 0)
            intento = str(uuid4())
            r = self.ingreso(p, 7, intento)
            self.assertEqual(r.status_code, 200, r.data)
            self.assertEqual(r.data["pase"]["restantes"], 10)
            r = self.ingreso(p, 7, intento)
            self.assertEqual(r.data["resultado"], "repetida")
            self.assertEqual(self.ingreso(p, 11).status_code, 409)
            self.assertEqual(self.ingreso(p, 10).data["pase"]["estado"], "completo")
            self.assertEqual(self.validar(p).data["restantes"], 0)
            self.assertEqual(self.ingreso(p, 1).status_code, 409)
        self.assertEqual(Ingreso.objects.filter(reserva_id=self.rid).count(), 2)

    def test_revoca_y_reemite_por_cantidad_edicion_y_ficha(self):
        p1 = self.emitir()
        self.editar(personas=18, grupo="Coral corregido", hora="20:00")
        p2 = PaseDigital.objects.filter(reserva_id=self.rid).order_by("-version").first()
        self.assertNotEqual(p1.codigo, p2.codigo)
        self.assertEqual(p2.personas, 18)
        self.assertEqual(self.validar(p1).data["estado"], "desactualizado")
        self.assertEqual(self.imagen(p1).status_code, 404)
        with patch("operaciones.pases.timezone.localdate", return_value=self.fecha):
            self.assertEqual(self.ingreso(p1, 1).status_code, 409)
        svc.configurar(self.fecha, self.admin, 100, "Corporativa")
        p3 = PaseDigital.objects.filter(reserva_id=self.rid).order_by("-version").first()
        self.assertNotEqual(p2.codigo, p3.codigo)
        self.assertEqual(p3.edicion, "Corporativa")
        self.editar(direccion_factura="")
        self.assertEqual(self.validar(p3).data["estado"], "desactualizado")
        self.editar(**self.factura)
        p4 = PaseDigital.objects.filter(reserva_id=self.rid).order_by("-version").first()
        self.assertNotEqual(p3.codigo, p4.codigo)
        svc.cancelar(self.fecha, self.rid, self.admin, "Prueba")
        self.assertEqual(self.validar(p4).data["estado"], "cancelado")
        self.assertEqual(self.imagen(p4).status_code, 404)

    def test_traslado_reemplaza_fecha(self):
        p = self.emitir()
        nueva = self.fecha + timedelta(days=1)
        svc.configurar(nueva, self.admin, 100, "Institucional")
        svc.trasladar(self.fecha, self.rid, self.admin, nueva, "Prueba")
        actual = PaseDigital.objects.filter(reserva_id=self.rid).order_by("-version").first()
        self.assertNotEqual(p.codigo, actual.codigo)
        self.assertEqual(actual.fecha, nueva)
        self.assertEqual(self.validar(p).data["estado"], "desactualizado")
