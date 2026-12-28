from datetime import timedelta
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase
from .models import Aviso, Reserva, Registro
from . import services as svc


@override_settings(RFM_MENSAJERIA_ASISTIDA=False)
class BandejaMensajesTests(APITestCase):
    url = "/api/operaciones/mensajes/"

    def setUp(self):
        self.admin = get_user_model().objects.create_user(username="admin-msg",is_staff=True)
        self.client.force_authenticate(self.admin)
        self.hoy = timezone.localdate()
        self.fecha = self.hoy+timedelta(days=1)
        svc.configurar(self.fecha,self.admin,100,"Navideña")
        self.rid = self.reserva("1")
        self.base = f"/api/operaciones/jornadas/{self.fecha}/grupos/{self.rid}/"

    def pago(self, referencia, valor):
        m,_=svc.capturar(dict(cuenta="Pichincha",referencia=referencia,fecha=self.hoy,
            pagador="Pagador de prueba",valor=valor),self.admin)
        svc.verificar(m.id,self.admin)
        return m.id

    def reserva(self, ref, telefono="0990000000"):
        return svc.aplicar(self.fecha,self.pago(ref,15000),self.admin,grupo=dict(
            grupo="Grupo ficticio",responsable="Responsable de prueba",
            telefono_contacto=telefono,personas=17,menu="Cena",tarifa=2100))["reserva_id"]

    def bandeja(self):
        r=self.client.get(self.url)
        self.assertEqual(r.status_code,200,r.data)
        return r.data

    def registrar(self,a,confirmado=True):
        return self.client.post(self.url+f"{a['id']}/registrar/",{"firma":a["firma"],"confirmado":confirmado},format="json")

    def preparar(self,r):
        return self.client.post(self.url+"recordatorio/",{"reserva":r["reserva_id"],"firma":r["firma"]},format="json")

    def rol(self, nombre):
        u=get_user_model().objects.create_user(username=nombre)
        u.groups.add(Group.objects.get_or_create(name="RFM "+nombre)[0])
        self.client.force_authenticate(u)

    def test_confirmacion_datos_separados_y_orden_simulacion(self):
        b=self.bandeja()
        c,d=b["pendientes"]
        self.assertEqual(b["modo"],"ensayo")
        self.assertEqual((c["tipo"],d["tipo"]),("confirmacion","datos"))
        self.assertIn("Confirmamos su reserva",c["texto"])
        self.assertIn("$207.00",c["texto"])
        self.assertEqual(c["telefono"],"593990000000")
        self.assertIn("Hora aproximada de llegada:",d["texto"])
        self.assertIn("Cédula o RUC:",d["texto"])
        self.assertFalse(d["listo"])
        self.assertEqual(self.registrar(d).status_code,409)
        self.assertEqual(self.registrar(c,False).status_code,400)
        self.assertEqual(self.registrar(c).data["resultado"],"simulado")
        self.assertEqual(self.registrar(c).data["resultado"],"ya_registrado")
        d=self.bandeja()["pendientes"][0]
        self.assertTrue(d["listo"])
        self.assertEqual(self.registrar(d).data["resultado"],"simulado")
        self.assertEqual(Registro.objects.filter(accion="mensaje_simulado").count(),2)
        self.assertEqual(len(self.bandeja()["historial"]),2)

    def test_recordatorio_calculado_no_crea_duplicados(self):
        a=self.bandeja()["recordatorios"][0]
        self.assertEqual(Aviso.objects.count(),2)
        self.assertIn("$207.00",a["texto"])
        p=self.preparar(a)
        self.assertEqual(p.status_code,201,p.data)
        self.assertEqual(self.preparar(a).status_code,409)
        b=self.bandeja()
        self.assertFalse(b["recordatorios"])
        aviso=next(x for x in b["pendientes"] if x["tipo"]=="recordatorio")
        self.assertEqual(self.registrar(aviso).data["resultado"],"simulado")
        self.assertFalse(self.bandeja()["recordatorios"])
        self.assertEqual(Aviso.objects.filter(tipo="recordatorio").count(),1)

    def test_abono_invalida_texto_anterior_y_recordatorio(self):
        b=self.bandeja()
        c=b["pendientes"][0]
        r=b["recordatorios"][0]
        self.assertEqual(self.preparar(r).status_code,201)
        pendiente=next(a for a in self.bandeja()["pendientes"] if a["tipo"]=="recordatorio")
        svc.aplicar(self.fecha,self.pago("total",20700),self.admin,rid=self.rid)
        self.assertEqual(self.registrar(c).status_code,409)
        self.assertEqual(self.registrar(pendiente).status_code,409)
        b=self.bandeja()
        self.assertFalse(b["recordatorios"])
        self.assertFalse(any(a["tipo"]=="recordatorio" for a in b["pendientes"]))
        self.assertIn("Su reserva está pagada",b["pendientes"][0]["texto"])

    def test_vencido_es_alerta_interna_y_no_libera_puestos(self):
        with patch("operaciones.mensajeria.timezone.localdate",return_value=self.fecha):
            b=self.bandeja()
            self.assertFalse(b["recordatorios"])
            self.assertEqual(b["alertas"][0]["saldo"],20700)
            self.assertTrue(Reserva.objects.get(pk=self.rid).activa)
            self.assertEqual(Reserva.objects.get(pk=self.rid).puestos,17)
            self.rol("Caja")
            self.assertFalse(self.bandeja()["alertas"])

    def test_atencion_sin_importes_y_con_restriccion_servidor(self):
        c=self.bandeja()["pendientes"][0]
        r=self.bandeja()["recordatorios"][0]
        self.rol("Atención")
        b=self.bandeja()
        self.assertEqual([a["tipo"] for a in b["pendientes"]],["datos"])
        self.assertFalse(b["alertas"])
        self.assertFalse(b["recordatorios"])
        self.assertEqual(self.registrar(c).status_code,403)
        self.assertEqual(self.preparar(r).status_code,403)
        j=self.client.get(f"/api/operaciones/jornadas/{self.fecha}/").data
        self.assertEqual([a["tipo"] for a in j["grupos"][0]["avisos"]],["datos"])
        for nombre in ("Puerta","Servicio"):
            self.rol(nombre)
            self.assertEqual(self.client.get(self.url).status_code,403)

    def test_sin_celular_no_se_declara_enviado(self):
        rid=self.reserva("otro","")
        c=next(a for a in self.bandeja()["pendientes"] if a["reserva_id"]==rid and a["tipo"]=="confirmacion")
        self.assertFalse(c["listo"])
        self.assertIn("Falta vincular",c["bloqueo"])
        self.assertEqual(self.registrar(c).status_code,409)

    def test_no_repetir_solicitud_inalterada_y_habilitar_pase(self):
        c=self.bandeja()["pendientes"][0]
        self.registrar(c)
        d=self.bandeja()["pendientes"][0]
        self.registrar(d)
        resp=self.client.post(self.base+"editar/",{"revision":1,"personas":16},format="json")
        self.assertEqual(resp.status_code,200,resp.data)
        self.assertEqual(Aviso.objects.filter(tipo="datos").count(),1)
        resp=self.client.post(self.base+"editar/",dict(revision=2,grupo="Grupo ficticio",hora="19:30",
            identificacion="0000000000",nombres_factura="Ficticio",direccion_factura="Simulada",
            telefono_factura="000",correo_factura="ejemplo@example.test"),format="json")
        self.assertEqual(resp.status_code,200,resp.data)
        a=next(a for a in self.bandeja()["pendientes"] if a["tipo"]=="pase")
        self.assertTrue(a["listo"])
        self.assertIsNotNone(a["pase"])
        self.assertEqual(self.registrar(a).data["resultado"],"simulado")

    def test_cancelacion_revoca_borradores(self):
        c=self.bandeja()["pendientes"][0]
        svc.cancelar(self.fecha,self.rid,self.admin,"Prueba")
        self.assertFalse(self.bandeja()["pendientes"])
        self.assertFalse(self.bandeja()["recordatorios"])
        self.assertEqual(self.registrar(c).status_code,409)
