from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta, time
from threading import Barrier
from unittest import skipUnless
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import connection, connections
from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework.test import APITestCase, APIClient

from . import services as svc, banco, cortes
from .models import Aplicacion, CorteJornada, Jornada, Registro, Reserva


class CortesTests(APITestCase):
    def setUp(self):
        self.admin=get_user_model().objects.create_user("admin-corte",password="prueba",is_staff=True)
        self.client.force_authenticate(self.admin)
        self.hoy=timezone.localdate()
        self.fecha=self.hoy+timedelta(days=1)
        self.j=svc.configurar(self.fecha,self.admin,250,"Especial")
        self.base=f"/api/operaciones/jornadas/{self.fecha}/"
        self.url=self.base+"cortes/"

    def movimiento(self,ref,valor,fecha_jornada,verificar=True):
        m,_=svc.capturar(dict(cuenta="Pichincha",referencia=ref,fecha=self.hoy,pagador="Ficticio",
                             valor=valor,jornada_sugerida=fecha_jornada),self.admin)
        if verificar:
            svc.verificar(m.id,self.admin)
        return m

    def grupo(self,fecha,ref,n,valor,tarifa=1000):
        m=self.movimiento(ref,valor,fecha)
        r=svc.aplicar(fecha,m.id,self.admin,grupo=dict(grupo=ref,responsable="Ficticio",
            personas=n,menu="Cena",tarifa=tarifa,hora=time(19,30)),autorizacion=True,cocina=True)
        self.assertEqual(r["resultado"],"confirmacion")
        return r["reserva_id"],m

    def registrar(self,huella=None,url=None):
        url=url or self.url
        if huella is None:
            huella=self.client.get(url).data["actual"]["huella"]
        return self.client.post(url,dict(huella=huella,nota="Revisión ficticia de incidencias",confirmado=True),format="json")

    def test_cortes_historicos_no_bloquean_abonos_y_detectan_cambios(self):
        rid,m=self.grupo(self.fecha,"CORTE1",10,5000)
        svc.gasto(self.fecha,self.admin,"COCINA","Insumos ficticios",2500)
        original=self.client.get(self.url).data
        self.assertEqual(original["estado"],"sin_corte")
        self.assertEqual(original["actual"]["datos"]["totales"]["saldo_registrado"],5000)
        self.assertEqual(CorteJornada.objects.count(),0)
        a=self.registrar()
        self.assertEqual(a.status_code,201,a.data)
        original_datos=a.data["datos"]
        self.assertEqual(a.data["numero"],1)
        self.assertEqual(self.registrar().status_code,200)
        self.assertEqual(CorteJornada.objects.count(),1)
        self.assertEqual(Registro.objects.filter(accion="corte_financiero").count(),1)
        self.assertEqual(self.client.get(self.url).data["estado"],"vigente")
        n=self.movimiento("ABONOPOST",2000,self.fecha)
        r=svc.aplicar(self.fecha,n.id,self.admin,rid=rid)
        self.assertEqual(r["resultado"],"abono")
        nuevo=self.client.get(self.url).data
        self.assertEqual(nuevo["estado"],"cambios")
        self.assertEqual(nuevo["actual"]["datos"]["totales"]["saldo_registrado"],3000)
        self.assertEqual(self.registrar(original["actual"]["huella"]).status_code,409)
        b=self.registrar()
        self.assertEqual(b.status_code,201,b.data)
        self.assertEqual(b.data["numero"],2)
        self.assertEqual(self.client.get(self.url,{"numero":1}).data["datos"],original_datos)
        self.assertEqual(CorteJornada.objects.get(numero=1).datos,original_datos)
        self.assertEqual(Aplicacion.objects.count(),2)
        self.assertFalse(Jornada.objects.get(fecha=self.fecha).conciliada)
        self.assertIsNone(Jornada.objects.get(fecha=self.fecha).cierre)
        self.assertEqual(self.client.get(self.url,{"numero":0}).status_code,400)
        self.assertEqual(self.client.get(self.url,{"numero":9}).status_code,404)

    def test_diferencia_movimientos_y_creditos_nunca_incluidos_en_aplicado(self):
        svc.configurar(self.hoy,self.admin,250,"Especial")
        rid,exacto=self.grupo(self.hoy,"EXACTO",10,10000)
        cancelado,_=self.grupo(self.hoy,"CANCELADO",2,2000)
        disputado,_=self.grupo(self.hoy,"DISPUTADO",3,3000)
        svc.cancelar(self.hoy,cancelado,self.admin,"Motivo ficticio")
        self.movimiento("PENDIENTE",800,self.hoy,False)
        self.movimiento("OTRA",900,self.fecha,True)
        self.movimiento("SINJORNADA",700,None,True)
        banco.importar("Pichincha",[dict(fecha=self.hoy,referencia=ref,valor=v,pagador="Ficticio")
             for ref,v in [("EXACTO",10000),("DISPUTADO",2500),("NOIDENT",600)]],self.admin)
        svc.gasto(self.hoy,self.admin,"GASTO","Gasto de ensayo",1500)
        url=f"/api/operaciones/jornadas/{self.hoy}/cortes/"
        a=self.client.get(url).data["actual"]["datos"]
        t=a["totales"]
        self.assertEqual(t["venta"],13000)
        self.assertEqual(t["aplicado_activos"],13000)
        self.assertEqual(t["aplicado_cancelados"],2000)
        self.assertEqual(t["aplicado_extracto"],10000)
        self.assertEqual(t["aplicado_manual"],2000)
        self.assertEqual(t["aplicado_en_disputa"],3000)
        self.assertEqual(t["pendientes_jornada"],800)
        self.assertEqual(t["pendientes_sin_jornada"],700)
        self.assertEqual(t["creditos_sin_comprobante"],600)
        self.assertEqual(t["resultado_directo_estimado"],11500)
        self.assertEqual(self.registrar(url=url).status_code,201)
        self.assertEqual(Aplicacion.objects.count(),3)
        self.assertFalse(Jornada.objects.get(fecha=self.hoy).conciliada)
        self.assertEqual(self.client.get(self.url).data["actual"]["datos"]["totales"]["pendientes_jornada"],900)
        self.assertNotIn("Ficticio",str(a))
        self.assertEqual(Reserva.objects.filter(activa=False).count(),1)
        self.assertTrue(Reserva.objects.filter(pk=disputado,activa=True).exists())

    def test_actualizar_verificacion_pendiente_invalida_corte_sin_movimiento_de_dinero(self):
        m=self.movimiento("PEND",123,self.fecha,False)
        antes=self.client.get(self.url).data["actual"]["huella"]
        self.assertEqual(self.registrar(antes).status_code,201)
        svc.verificar(m.id,self.admin)
        self.assertEqual(self.registrar(antes).status_code,409)
        d=self.client.get(self.url).data
        self.assertEqual(d["estado"],"cambios")
        self.assertEqual(d["actual"]["datos"]["pendientes_jornada"][0]["estado"],"manual")
        self.assertFalse(Aplicacion.objects.exists())

    def test_permisos_y_confirmacion_explicita(self):
        h=self.client.get(self.url).data["actual"]["huella"]
        self.assertEqual(self.client.post(self.url,dict(huella=h,nota="Prueba sin confirmar",confirmado=False),format="json").status_code,409)
        for nombre,lectura in [("Caja",200),("Atención",403),("Servicio",403),("Puerta",403)]:
            u=get_user_model().objects.create_user("corte-"+nombre)
            u.groups.add(Group.objects.get_or_create(name="RFM "+nombre)[0])
            self.client.force_authenticate(u)
            self.assertEqual(self.client.get(self.url).status_code,lectura)
            self.assertEqual(self.registrar(h).status_code,403)
        self.assertEqual(APIClient().get(self.url).status_code,401)
        self.assertFalse(CorteJornada.objects.exists())

    def test_pase_vigente_visible_a_recepcion_sin_exponer_ficha(self):
        rid,_=self.grupo(self.fecha,"PASE",3,3000)
        svc.editar(self.fecha,rid,self.admin,1,dict(identificacion="0000000000",nombres_factura="Ficticio",
             direccion_factura="Simulada",telefono_factura="000",correo_factura="prueba@example.test"))
        u=get_user_model().objects.create_user("recepcion-corte")
        u.groups.add(Group.objects.get_or_create(name="RFM Puerta")[0])
        self.client.force_authenticate(u)
        fila=self.client.get(self.base).data["grupos"][0]
        self.assertTrue(fila["codigo_pase"].startswith("RF-"))
        for k in ["pagado","identificacion","telefono_factura","responsable","correo_factura"]:
            self.assertNotIn(k,fila)


@skipUnless(connection.vendor=="postgresql","Requiere PostgreSQL real")
class CorteConcurrente(TransactionTestCase):
    def test_reintento_concurrente_no_duplica_corte(self):
        u=get_user_model().objects.create_user("corte-concurrencia",is_staff=True)
        fecha=timezone.localdate()+timedelta(days=1)
        j=svc.configurar(fecha,u,250,"Especial")
        huella=cortes.instantanea(j)["huella"]
        b=Barrier(2,timeout=10)
        def ejecutar():
            try:
                b.wait()
                return cortes.registrar(fecha,u,huella,"Revisión concurrente",True)[1]
            finally:
                connections.close_all()
        with ThreadPoolExecutor(2) as pool:
            a=pool.submit(ejecutar);c=pool.submit(ejecutar)
            self.assertEqual(sorted([a.result(timeout=30),c.result(timeout=30)]),[False,True])
        self.assertEqual(CorteJornada.objects.count(),1)
        self.assertEqual(Registro.objects.filter(accion="corte_financiero").count(),1)
