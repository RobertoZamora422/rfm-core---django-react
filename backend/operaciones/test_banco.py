from datetime import timedelta
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from .models import Aplicacion, CorreccionComprobante, CreditoBancario, LoteBancario, Movimiento, Reserva


class BancoAPI(TestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user("caja-test", is_staff=True)
        self.client=APIClient()
        self.client.force_authenticate(self.user)
        self.hoy=timezone.localdate()
        self.fecha=self.hoy+timedelta(days=1)
        self.url="/api/operaciones/extractos/"
        self.murl="/api/operaciones/movimientos/"
    def fila(self, ref="SIM-001", valor=12500, fecha=None):
        return dict(referencia=ref, valor=valor, fecha=str(fecha or self.hoy), pagador="Ejemplo")
    def importar(self, *filas, cuenta="Pichincha", confirmado=True):
        return self.client.post(self.url,dict(cuenta=cuenta,creditos=list(filas),confirmado=confirmado),format="json")
    def captura(self, ref="SIM-001", valor=12500, cuenta="Pichincha"):
        return self.client.post(self.murl,{**self.fila(ref,valor), "cuenta":cuenta,"jornada_sugerida":str(self.fecha)},format="json")
    def test_propuesta_no_confirma_dinero_y_exacta_concilia(self):
        m=self.captura();self.assertEqual(m.status_code,201)
        self.assertFalse(m.data["verificado"])
        self.assertEqual(self.importar(self.fila()).data["vinculados"],1)
        self.assertTrue(Movimiento.objects.get(pk=m.data["id"]).verificado)
        self.assertFalse(Reserva.objects.exists());self.assertFalse(Aplicacion.objects.exists())
        self.assertEqual(self.client.get(self.url).data[0]["estado"],"conciliado")
        self.assertEqual(self.client.get(self.murl).data[0]["verificacion"],"extracto")
    def test_extracto_primero_y_captura_posterior(self):
        self.assertEqual(self.importar(self.fila(ref="Sim 001")).status_code,201)
        m=self.captura(ref=" sim001 ")
        self.assertTrue(m.data["verificado"])
        self.assertEqual(CreditoBancario.objects.count(),1)
    def test_importaciones_superpuestas_sin_doble_credito(self):
        self.assertEqual(self.importar(self.fila(),self.fila()).data["nuevos"],1)
        r=self.importar(self.fila(), self.fila("SIM-002",5000))
        self.assertEqual((r.data["nuevos"],r.data["repetidos"]),(1,1))
        self.assertEqual(self.importar(self.fila(),self.fila("SIM-002",5000)).data["repetido"],True)
        self.assertEqual(CreditoBancario.objects.count(),2)
    def test_mismo_codigo_otra_cuenta_no_concilia(self):
        m=self.captura()
        self.importar(self.fila(),cuenta="Guayaquil")
        self.assertFalse(Movimiento.objects.get(pk=m.data["id"]).verificado)
    def test_discrepancia_no_acredita_y_correccion_auditada(self):
        m=self.captura(valor=12000).data["id"]
        r=self.importar(self.fila())
        self.assertEqual(r.data["conflictos"],1)
        self.assertEqual(self.client.get(self.url).data[0]["estado"],"conflicto")
        ver=self.client.post(self.murl+f"{m}/verificar/",{"aceptado":True},format="json")
        self.assertEqual(ver.status_code,409)
        nuevo=self.client.post(self.murl+f"{m}/corregir/",{**self.fila(),"cuenta":"Pichincha","motivo":"Importe OCR incorrecto"},format="json")
        self.assertEqual(nuevo.status_code,200,nuevo.data)
        self.assertTrue(nuevo.data["verificado"])
        self.assertEqual(CorreccionComprobante.objects.get().anterior["valor"],12000)
        self.assertEqual(self.client.post(self.murl+f"{m}/corregir/",{**self.fila(valor=1),"cuenta":"Pichincha","motivo":"Un cambio indebido"},format="json").status_code,409)
    def test_diferencia_fecha_no_concilia(self):
        m=self.captura().data["id"]
        r=self.importar(self.fila(fecha=self.hoy-timedelta(days=1)))
        self.assertEqual(r.data["conflictos"],1)
        self.assertFalse(Movimiento.objects.get(pk=m).verificado)
    def test_conflicto_de_extractos_revierte_lote_completo(self):
        self.importar(self.fila("Z-001"))
        r=self.importar(self.fila("A-001"),self.fila("Z-001",100))
        self.assertEqual(r.status_code,409)
        self.assertEqual(CreditoBancario.objects.count(),1)
        self.assertEqual(LoteBancario.objects.count(),1)
    def test_sin_comprobante_credito_disponible_para_asignar(self):
        r=self.importar(self.fila())
        self.assertEqual(r.data["sin_comprobante"],1)
        cid=CreditoBancario.objects.get().id
        for _ in range(2):
            m=self.client.post(self.url+f"{cid}/capturar/",{"pagador":"Responsable"},format="json")
            self.assertIn(m.status_code,[200,201])
            self.assertTrue(m.data["verificado"])
        self.assertEqual(Movimiento.objects.count(),1)
        self.assertFalse(Aplicacion.objects.exists())
    def test_rechaza_fechas_futuras_confirmacion_falsa_y_debito(self):
        self.assertEqual(self.importar(self.fila(), confirmado=False).status_code,400)
        self.assertEqual(self.importar(self.fila(fecha=self.hoy+timedelta(days=1))).status_code,400)
        self.assertEqual(self.importar(self.fila(valor=-500)).status_code,400)
        self.assertFalse(CreditoBancario.objects.exists())
    def test_puerta_atencion_no_acceden_extractos(self):
        for role in ["RFM Puerta","RFM Atención","RFM Servicio"]:
            u=get_user_model().objects.create_user(role)
            u.groups.add(Group.objects.create(name=role))
            self.client.force_authenticate(u)
            self.assertEqual(self.client.get(self.url).status_code,403)
            self.assertEqual(self.importar(self.fila()).status_code,403)

    def test_verificado_disputado_no_se_aplica_y_solo_admin_corrige(self):
        mid=self.captura(valor=12000).data["id"]
        self.assertEqual(self.client.post(self.murl+f"{mid}/verificar/",{"aceptado":True},format="json").status_code,200)
        self.assertEqual(self.importar(self.fila()).data["conflictos"],1)
        m=self.client.get(self.murl).data[0]
        self.assertTrue(m["verificado"])
        self.assertFalse(m["aplicable"])
        self.assertTrue(m["discrepancia"])
        base=f"/api/operaciones/jornadas/{self.fecha}/"
        self.assertEqual(self.client.put(base,{"umbral_alerta":250,"edicion":"Especial"}).status_code,200)
        r=self.client.post(base+"confirmar/",dict(movimiento=mid,grupo="Coral",responsable="Prueba",
            personas=10,menu="Cena",tarifa=2100,hora="19:30"),format="json")
        self.assertEqual(r.data["resultado"],"requiere_revision_bancaria")
        self.assertFalse(Aplicacion.objects.exists())
        caja=get_user_model().objects.create_user("operador-test")
        caja.groups.add(Group.objects.create(name="RFM Caja"))
        self.client.force_authenticate(caja)
        correccion=self.murl+f"{mid}/corregir/"
        d={**self.fila(),"cuenta":"Pichincha","motivo":"Extracto exacto"}
        self.assertEqual(self.client.post(correccion,d,format="json").status_code,409)
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.post(correccion,{**d,"valor":1},format="json").status_code,409)
        r=self.client.post(correccion,d,format="json")
        self.assertEqual(r.status_code,200,r.data)
        self.assertTrue(r.data["aplicable"])
        auditoria=CorreccionComprobante.objects.get()
        self.assertEqual((auditoria.anterior["valor"],auditoria.nuevo["valor"]),(12000,12500))
        self.assertTrue(auditoria.anterior["verificado"])
        self.assertTrue(auditoria.nuevo["verificado"])
        self.assertFalse(Aplicacion.objects.exists())
