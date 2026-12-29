from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import connection, connections
from django.test import TransactionTestCase
from django.utils import timezone
from rest_framework.test import APITestCase, APIClient

from . import services as svc
from .models import Aplicacion, Aviso, Gasto, Ingreso, Jornada, Movimiento, Reserva
from financiero.services import dashboard_financiero

User = get_user_model()


class OperacionesTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin-op", password="prueba", is_staff=True)
        self.hoy = timezone.localdate()
        self.fecha = self.hoy + timedelta(days=1)
        self.base = f"/api/operaciones/jornadas/{self.fecha}/"
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.put(self.base, {"umbral_alerta": 250, "edicion": "Navideña"}).status_code, 200)
    def operador(self, name):
        u = User.objects.create_user(username=name, password="prueba")
        u.groups.add(Group.objects.get_or_create(name="RFM "+name)[0])
        return u
    def pago(self, ref, monto, verificar=True):
        resp = self.client.post("/api/operaciones/movimientos/", dict(
            cuenta="Pichincha", fecha=str(self.hoy), pagador="Pagador de prueba",
            referencia=ref, valor=monto, jornada_sugerida=str(self.fecha)))
        self.assertIn(resp.status_code, (200, 201), resp.data)
        mid = resp.data["id"]
        if verificar:
            self.assertEqual(self.client.post(f"/api/operaciones/movimientos/{mid}/verificar/",
                {"aceptado":True}, format="json").status_code, 200)
        return mid
    def confirmar(self, ref="A1", n=17, valor=15000, tarifa=2100, mid=None, base=None, hora="19:30", **kwargs):
        mid = mid or self.pago(ref, valor)
        return self.client.post((base or self.base)+"confirmar/", dict(movimiento=mid, grupo="Coral",
            responsable="Persona ficticia", personas=n, menu="Navideño", tarifa=tarifa,
            hora=hora, **kwargs), format="json")
    def coral(self):
        r = self.confirmar()
        self.assertEqual(r.data["resultado"],"confirmacion")
        return r.data["reserva_id"]
    def url(self, rid, accion):
        return self.base+f"grupos/{rid}/{accion}/"
    def test_no_reserva_sin_pago_verificado(self):
        mid = self.pago("A", 1, False)
        r=self.confirmar(mid=mid)
        self.assertEqual(r.status_code, 409)
        self.assertFalse(Reserva.objects.exists())
        self.assertEqual(self.client.get(self.base).data["personas"],0)
    def test_primer_abono_y_mensajes(self):
        r=self.confirmar(valor=1)
        self.assertEqual(r.data["resultado"],"confirmacion")
        fila=self.client.get(self.base).data["grupos"][0]
        self.assertEqual((fila["saldo"],fila["pagado"],fila["personas"]),(35699,1,17))
        self.assertEqual([a["tipo"] for a in fila["avisos"]],["confirmacion","datos"])
        for etiqueta in ("Cédula o RUC:", "Nombres:", "Dirección:", "Teléfono:", "Correo electrónico:"):
            self.assertIn(etiqueta, fila["avisos"][1]["texto"])
    def test_contacto_reutilizado_por_celular(self):
        from negocio.models import Persona
        a=self.confirmar(telefono_contacto="0991234567")
        b=self.confirmar(ref="B",n=5,telefono_contacto="+593991234567")
        self.assertEqual(a.data["resultado"],"confirmacion")
        self.assertEqual(b.data["resultado"],"confirmacion")
        self.assertEqual(Persona.objects.count(),1)
        self.assertEqual(Reserva.objects.get(pk=a.data["reserva_id"]).contacto_id,
                         Reserva.objects.get(pk=b.data["reserva_id"]).contacto_id)
        pid=Persona.objects.get().pk
        detalle=self.client.get(f"/api/personas/{pid}/").data
        self.assertEqual(detalle["clasificacion"],"cliente")
        self.assertEqual(detalle["reservas_count"],2)
        self.assertEqual(len(detalle["reservas_operativas"]),2)
        self.assertEqual(self.client.get("/api/personas/resumen/").data["clientes"],1)
    def test_referencia_repetida_y_abono_de_tercero(self):
        rid=self.coral()
        mid=self.pago(" SIM 4812 ",20700)
        self.assertEqual(mid,self.pago("sim4812",20700))
        for esperado in ("abono","ya_aplicado"):
            r=self.client.post(self.url(rid,"abonar"),{"movimiento":mid})
            self.assertEqual(r.data["resultado"],esperado)
        fila=self.client.get(self.base).data["grupos"][0]
        self.assertEqual(fila["saldo"],0)
        self.assertEqual(len(fila["pagos"]),2)
        self.assertEqual(Aviso.objects.filter(tipo="abono").count(),1)
    def test_umbral_no_rechaza_y_alerta_solo_si_superado(self):
        for ref, n in (("A",150),("B",100),("C",1)):
            r=self.confirmar(ref=ref, n=n, hora="19:30", hora_fin="22:00")
            self.assertEqual(r.data["resultado"],"confirmacion")
            self.assertEqual(r.data["ocupacion"]["estado"],"prevista" if ref=="C" else "normal")
        data=self.client.get(self.base).data
        self.assertEqual((data["personas"],data["ocupacion"]["pico_previsto"]),(251,251))
        self.assertEqual(Aplicacion.objects.count(),3)
        self.assertEqual(data["ocupacion"]["umbral"],250)
        self.assertNotIn("libres",data)
        self.assertEqual(self.client.put(self.base,{"umbral_alerta":200,"edicion":"Navideña"}).status_code,200)
    def test_turnos_contiguos_no_alertan_por_total_del_dia(self):
        self.confirmar(ref="A",n=200,hora="10:00",hora_fin="12:00")
        r=self.confirmar(ref="B",n=200,hora="12:00",hora_fin="14:00")
        self.assertEqual(r.data["resultado"],"confirmacion")
        self.assertEqual(r.data["ocupacion"]["estado"],"normal")
        self.assertEqual(r.data["ocupacion"]["pico_posible"],200)
        self.assertEqual(self.client.get(self.base).data["personas"],400)
    def test_horarios_incompletos_solo_alerta_posible(self):
        self.confirmar(ref="A",n=160,hora="10:00")
        r=self.confirmar(ref="B",n=120,hora="15:00")
        o=r.data["ocupacion"]
        self.assertEqual((o["estado"],o["pico_previsto"],o["pico_posible"]),("posible",160,280))
        self.assertEqual(Aplicacion.objects.count(),2)
    def test_previsualizacion_sin_escritura_y_edicion(self):
        rid=self.confirmar(n=150,hora_fin="22:00").data["reserva_id"]
        p=self.client.get(self.base,{"previsualizar":"1","personas":110,"hora":"20:00","hora_fin":"21:00"})
        self.assertEqual((p.data["estado"],p.data["pico_previsto"]),("prevista",260))
        self.assertEqual(Reserva.objects.count(),1)
        p=self.client.get(self.base,{"previsualizar":"1","personas":260,"hora":"19:30","hora_fin":"22:00","reserva":rid})
        self.assertEqual(p.data["pico_previsto"],260)
        r=self.client.post(self.url(rid,"editar"),{"revision":1,"personas":260},format="json")
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.data["ocupacion"]["estado"],"prevista")
        self.assertEqual(Reserva.objects.get(pk=rid).personas,260)
        self.client.force_authenticate(self.operador("Puerta"))
        self.assertEqual(self.client.get(self.base,{"previsualizar":"1","personas":1}).status_code,403)
    def test_traslado_no_bloquea_por_umbral(self):
        rid=self.confirmar(n=200,hora_fin="22:00").data["reserva_id"]
        otra=self.fecha+timedelta(days=1)
        base=f"/api/operaciones/jornadas/{otra}/"
        self.client.put(base,{"umbral_alerta":250,"edicion":"Especial"})
        self.confirmar(ref="otro",n=100,base=base,hora_fin="22:00")
        r=self.client.post(self.url(rid,"trasladar"),{"nueva":str(otra),"motivo":"Acuerdo"},format="json")
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.data["ocupacion"]["estado"],"prevista")
        self.assertEqual(Reserva.objects.get(pk=rid).jornada.fecha,otra)
        self.assertEqual(Aplicacion.objects.count(),2)
    def test_fin_siguiente_dia_y_coincidencia_entre_jornadas(self):
        self.confirmar(n=200,hora="23:00",hora_fin="02:00")
        otra=self.fecha+timedelta(days=1)
        base=f"/api/operaciones/jornadas/{otra}/"
        self.client.put(base,{"umbral_alerta":250,"edicion":"Especial"})
        r=self.confirmar(ref="B",n=80,base=base,hora="00:30",hora_fin="01:30")
        self.assertEqual(r.data["ocupacion"]["pico_previsto"],280)
        self.assertEqual(self.client.get(self.base).data["ocupacion"]["estado"],"prevista")
    def test_horario_invalido_no_aplica_pago(self):
        r=self.confirmar(hora="19:30",hora_fin="19:30")
        self.assertEqual(r.status_code,400)
        self.assertFalse(Aplicacion.objects.exists())
        self.assertEqual(Movimiento.objects.count(),1)
    def test_reserva_individual_superior_a_la_antigua_cifra(self):
        r=self.confirmar(n=451,hora_fin="22:00")
        self.assertEqual(r.data["resultado"],"confirmacion")
        self.assertEqual(r.data["ocupacion"]["pico_previsto"],451)
    def test_cierre_reduccion_y_control_version(self):
        rid=self.coral()
        self.assertEqual(self.client.post(self.url(rid,"editar"),{"revision":1,"personas":15},format="json").status_code,200)
        self.assertEqual(Reserva.objects.get(pk=rid).total,31500)
        self.client.post(self.base+"cerrar/",{})
        self.client.post(self.url(rid,"editar"),{"revision":2,"personas":13},format="json")
        r=Reserva.objects.get(pk=rid)
        self.assertEqual((r.personas,r.cobrables,r.puestos,r.version),(13,15,15,3))
        self.assertEqual(self.client.post(self.url(rid,"editar"),{"revision":2,"personas":12},format="json").status_code,409)
        self.assertEqual(self.client.post(self.url(rid,"editar"),{"revision":3,"personas":20},format="json").status_code,409)
    def test_revision_facturacion_prepara_pase(self):
        rid=self.coral()
        resp=self.client.post(self.url(rid,"editar"),{"revision":1,"identificacion":"0000000000",
            "nombres_factura":"Ficticio","direccion_factura":"Dirección simulada","telefono_factura":"000",
            "correo_factura":"ejemplo@example.test"},format="json")
        self.assertEqual(resp.status_code,200)
        self.assertTrue(Aviso.objects.filter(tipo="pase",estado="pendiente").exists())
    def test_privacidad_roles_y_revocacion(self):
        rid=self.coral()
        for role, keys in [("Puerta",["pagado","pagos","cobrables","identificacion","responsable"]),
                           ("Servicio",["pagado","pagos","identificacion","responsable"])]:
            u=self.operador(role)
            self.client.force_authenticate(u)
            data=self.client.get(self.base).data["grupos"][0]
            for key in keys:
                self.assertNotIn(key,data)
            if role=="Servicio":
                self.assertEqual(data["cobrables"],17)
            self.assertEqual(self.client.get("/api/operaciones/movimientos/").status_code,403)
            self.assertEqual(self.client.get("/api/contratos/").status_code,403)
            self.assertEqual(self.client.post(self.url(rid,"editar"),{}).status_code,403)
            u.groups.clear()
            self.assertEqual(self.client.get(self.base).status_code,403)
    def test_login_operador_sin_staff(self):
        u=self.operador("Caja")
        c=APIClient()
        response=c.post("/api/auth/login/",{"username":u.username,"password":"prueba"})
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.data["user"]["rol_operaciones"],"caja")
        self.assertFalse(response.data["user"]["is_staff"])
    def test_mismo_dia_exige_tres_condiciones(self):
        base=f"/api/operaciones/jornadas/{self.hoy}/"
        self.client.put(base,{"umbral_alerta":5,"edicion":"Institucional"})
        p=self.pago("P1",10500)
        self.assertIn("requiere_autorizacion",self.confirmar(base=base,n=5,mid=p).data["resultado"])
        self.assertEqual(self.confirmar(base=base,n=5,mid=p,cocina=True,autorizacion=True).data["resultado"],"confirmacion")
    def test_puerta_fecha_y_tandas_repetidas(self):
        rid=self.coral()
        intento=str(uuid4())
        self.assertEqual(self.client.post(self.url(rid,"entrada"),{"intento":intento,"cantidad":7},format="json").status_code,409)
        # Simula el día del evento.
        with patch("operaciones.services.timezone.localdate",return_value=self.fecha):
            for expect in ["ingreso","repetida"]:
                resp=self.client.post(self.url(rid,"entrada"),{"intento":intento,"cantidad":7},format="json")
                self.assertEqual(resp.data["resultado"],expect)
            self.assertEqual(self.client.post(self.url(rid,"entrada"),{"intento":str(uuid4()),"cantidad":11},format="json").status_code,409)
        self.assertEqual(Ingreso.objects.count(),1)
        self.assertEqual(self.client.get(self.base).data["grupos"][0]["ingresados"],7)
    def test_cancelacion_y_traslado_preservan_el_pago(self):
        rid=self.coral()
        siguiente=self.fecha+timedelta(days=1)
        base=f"/api/operaciones/jornadas/{siguiente}/"
        self.client.put(base,{"umbral_alerta":40,"edicion":"Especial"})
        self.assertEqual(self.client.post(self.url(rid,"trasladar"),{"nueva":str(siguiente),"motivo":"Acuerdo"},format="json").status_code,200)
        self.assertEqual(Aplicacion.objects.count(),1)
        self.assertEqual(self.client.get(self.base).data["personas"],0)
        self.assertEqual(self.client.post(base+f"grupos/{rid}/cancelar/",{"motivo":"Acuerdo"}).status_code,200)
        self.assertEqual(self.client.get(base).data["grupos"][0]["pagado"],15000)
    def test_core_incluye_solo_jornadas_revisadas_gasto_unico(self):
        self.coral()
        for _ in range(2):
            self.assertEqual(self.client.post(self.base+"gasto/",{"clave":"DJ","concepto":"DJ","valor":12000}).status_code,200)
        self.assertEqual(Gasto.objects.count(),1)
        d=dashboard_financiero(self.fecha.month,self.fecha.year)["operaciones"]
        self.assertEqual(d["total"]["vendido"],35700)
        self.assertEqual(d["incluido"]["vendido"],0)
        self.assertEqual(self.client.post(self.base+"conciliar/",{"incluir":True,"nota":"Cotejado con contratos de prueba",
            "huella_revision":self.client.get(self.base).data["huella_revision"]},format="json").status_code,200)
        d=dashboard_financiero(self.fecha.month,self.fecha.year)["operaciones"]
        self.assertEqual(d["consolidado"]["ingresos"],"357.00")
        self.assertEqual(d["consolidado"]["costos_directos"],"120.00")
        self.assertEqual(d["consolidado"]["utilidad_neta"],"237.00")
    def revisar(self, huella=None):
        if huella is None:
            huella = self.client.get(self.base).data["huella_revision"]
        return self.client.post(self.base+"conciliar/",{"incluir":True,"nota":"Revisión de prueba",
            "huella_revision":huella},format="json")
    def test_revisar_requiere_huella_y_cambios_invalidan(self):
        rid=self.coral()
        self.assertEqual(self.revisar("").status_code,409)
        self.assertEqual(self.revisar().status_code,200)
        anterior=self.client.get(self.base).data["huella_revision"]
        self.assertTrue(self.client.get(self.base).data["conciliada"])
        mid=self.pago("nuevo",100)
        self.assertEqual(self.client.post(self.url(rid,"abonar"),{"movimiento":mid}).data["resultado"],"abono")
        self.assertFalse(self.client.get(self.base).data["conciliada"])
        self.assertEqual(self.revisar(anterior).status_code,409)
        self.assertEqual(self.revisar().status_code,200)
        self.assertEqual(self.client.post(self.url(rid,"editar"),{"revision":1,"personas":18},format="json").status_code,200)
        self.assertFalse(self.client.get(self.base).data["conciliada"])
        self.assertEqual(self.revisar().status_code,200)
        self.assertEqual(self.client.post(self.url(rid,"cancelar"),{"motivo":"Prueba"}).status_code,200)
        self.assertFalse(self.client.get(self.base).data["conciliada"])
        self.assertEqual(Aplicacion.objects.count(),2)
        self.assertEqual(dashboard_financiero(self.fecha.month,self.fecha.year)["operaciones"]["incluido"]["jornadas"],0)
    def test_cambio_core_invalida_sin_modificar_jornada(self):
        from financiero.models import GastoAdicional
        self.coral()
        self.assertEqual(self.revisar().status_code,200)
        anterior=self.client.get(self.base).data["huella_revision"]
        GastoAdicional.objects.create(concepto="Prueba CORE",valor="10.00",fecha=self.fecha)
        datos=self.client.get(self.base).data
        self.assertTrue(Jornada.objects.get(fecha=self.fecha).conciliada)
        self.assertFalse(datos["conciliada"])
        self.assertEqual(datos["motivo_revision"],"datos_cambiaron")
        self.assertEqual(datos["gastos_core"][0]["valor"],"10.00")
        self.assertEqual(self.revisar(anterior).status_code,409)
        self.assertEqual(dashboard_financiero(self.fecha.month,self.fecha.year)["operaciones"]["incluido"]["jornadas"],0)
    def test_pago_aplicado_con_discrepancia_preserva_registro_y_excluye_consolidado(self):
        mid=self.pago("DISPUTADO",15000)
        rid=self.confirmar(mid=mid).data["reserva_id"]
        self.assertEqual(self.revisar().status_code,200)
        respuesta=self.client.post("/api/operaciones/extractos/",{"cuenta":"Pichincha","confirmado":True,
            "creditos":[{"referencia":"DISPUTADO","valor":14000,"fecha":str(self.hoy),"pagador":"Ficticio"}]},format="json")
        self.assertEqual(respuesta.data["conflictos"],1)
        datos=self.client.get(self.base).data
        self.assertFalse(datos["conciliada"])
        self.assertEqual(datos["motivo_revision"],"discrepancia_bancaria")
        self.assertEqual(datos["conflictos_aplicados"][0]["movimiento_id"],mid)
        self.assertEqual(datos["grupos"][0]["pagado"],15000)
        self.assertTrue(datos["grupos"][0]["discrepancia_bancaria"])
        self.assertNotIn("confirmacion",[a["tipo"] for a in datos["grupos"][0]["avisos"]])
        self.assertEqual(self.revisar().status_code,409)
        self.assertEqual(Aplicacion.objects.filter(reserva_id=rid,movimiento_id=mid).count(),1)
        d=dashboard_financiero(self.fecha.month,self.fecha.year)["operaciones"]
        self.assertEqual(d["incluido"]["jornadas"],0)
        self.assertEqual(d["total"]["cobrado"],15000)
        self.assertEqual((d["jornadas_en_disputa"],d["cobros_en_disputa"]),(1,15000))
    def test_roles_usando_token_real_y_minimo_privilegio(self):
        rid=self.coral()
        for nombre, accesofinanzas in [("Caja",True),("Atención",False),("Servicio",False),("Puerta",False)]:
            u=self.operador(nombre)
            c=APIClient()
            r=c.post("/api/auth/login/",{"username":u.username,"password":"prueba"})
            self.assertEqual(r.status_code,200,r.data)
            c.credentials(HTTP_AUTHORIZATION="Token "+r.data["auth"]["token"])
            j=c.get(self.base)
            self.assertEqual(j.status_code,200)
            self.assertIn("no-store",j["Cache-Control"])
            self.assertEqual("pagado" in j.data["grupos"][0],accesofinanzas)
            self.assertEqual(c.get("/api/operaciones/movimientos/").status_code,200 if accesofinanzas else 403)
            self.assertEqual(c.get("/api/operaciones/extractos/").status_code,200 if accesofinanzas else 403)
            self.assertEqual(c.get("/api/contratos/").status_code,403)
            self.assertEqual(c.get("/api/personas/").status_code,403)
            self.assertEqual(c.post(self.base+"conciliar/",{}).status_code,403)
            if not accesofinanzas:
                self.assertEqual(c.post(self.url(rid,"editar"),{}).status_code,403)
            u.groups.clear()
            self.assertEqual(c.get(self.base).status_code,403)
        self.assertEqual(APIClient().get(self.base).status_code,401)
    def test_transaccion_pagoyaviso_reversion(self):
        mid=self.pago("fallo",15000)
        with patch("operaciones.services.aviso",side_effect=RuntimeError("simulado")):
            with self.assertRaisesRegex(RuntimeError,"simulado"):
                self.confirmar(mid=mid)
        self.assertFalse(Reserva.objects.exists())
        self.assertFalse(Aplicacion.objects.exists())
        self.assertTrue(Movimiento.objects.get(pk=mid).verificado)
        self.assertEqual(self.confirmar(mid=mid).data["resultado"],"confirmacion")


@skipUnless(connection.vendor=="postgresql","Requiere PostgreSQL real")
class ConcurrenciaPostgres(TransactionTestCase):
    def setUp(self):
        self.u=User.objects.create_user(username="caja-pg",is_staff=True)
        self.fecha=timezone.localdate()+timedelta(days=1)
        self.j=svc.configurar(self.fecha,self.u,100,"Institucional")
    def movimiento(self, ref, valor=100):
        m,_=svc.capturar(dict(cuenta="Pichincha",referencia=ref,fecha=timezone.localdate(),
                              pagador="Ficticio",valor=valor),self.u)
        svc.verificar(m.id,self.u)
        return m.id
    def grupo(self,n):
        return dict(grupo="Grupo",responsable="Ficticio",personas=n,tarifa=2100,menu="Cena")
    def paralelo(self,*operaciones):
        b=Barrier(len(operaciones),timeout=10)
        def trabajar(fn):
            try:
                with connection.cursor() as c:
                    c.execute("SELECT pg_backend_pid()")
                    pid=c.fetchone()[0]
                b.wait()
                return pid,fn()
            finally:
                connections.close_all()
        with ThreadPoolExecutor(len(operaciones)) as pool:
            resultados=[f.result(timeout=30) for f in [pool.submit(trabajar,fn) for fn in operaciones]]
        self.assertEqual(len({p for p,_ in resultados}),len(operaciones))
        return [r for _,r in resultados]
    def test_concurrentes_aceptan_ambos_y_alertan(self):
        svc.aplicar(self.fecha,self.movimiento("A"),self.u,grupo=self.grupo(91))
        a,b=self.movimiento("B"),self.movimiento("C")
        res=self.paralelo(lambda:svc.aplicar(self.fecha,a,self.u,grupo=self.grupo(9)),
                          lambda:svc.aplicar(self.fecha,b,self.u,grupo=self.grupo(9)))
        self.assertEqual([r["resultado"] for r in res],["confirmacion","confirmacion"])
        from .ocupacion import evaluar_jornada
        self.assertEqual(Reserva.objects.count(),3)
        self.assertEqual(Aplicacion.objects.count(),3)
        self.assertEqual(evaluar_jornada(self.j)["estado"],"posible")
        self.assertEqual(evaluar_jornada(self.j)["pico_posible"],109)
    def test_pago_simultaneo_distintas_jornadas(self):
        otra=self.fecha+timedelta(days=1)
        svc.configurar(otra,self.u,100,"Institucional")
        mid=self.movimiento("D")
        res=self.paralelo(lambda:svc.aplicar(self.fecha,mid,self.u,grupo=self.grupo(9)),
                          lambda:svc.aplicar(otra,mid,self.u,grupo=self.grupo(9)))
        self.assertEqual(sorted(r["resultado"] for r in res),["confirmacion","ya_aplicado"])
        self.assertEqual(Aplicacion.objects.filter(movimiento_id=mid).count(),1)
    def test_importacion_y_captura_concurrentes(self):
        from . import banco
        from .models import CreditoBancario
        datos=dict(referencia="SIM-XYZ", fecha=timezone.localdate(), valor=12500, pagador="Ficticio")
        self.paralelo(lambda:svc.capturar({"cuenta":"Pichincha",**datos},self.u),
                      lambda:banco.importar("Pichincha",[datos],self.u))
        m=Movimiento.objects.get(referencia="SIM-XYZ")
        self.assertTrue(m.verificado)
        self.assertEqual(m.evidencia_banco_id,CreditoBancario.objects.get(referencia="SIM-XYZ").id)
        self.assertFalse(Aplicacion.objects.exists())

    def test_extractos_concurrentes_mismo_credito(self):
        from . import banco
        from .models import CreditoBancario, LoteBancario
        datos=dict(referencia="SIM-REP", fecha=timezone.localdate(), valor=5500, pagador="Ficticio")
        resultado=self.paralelo(lambda:banco.importar("Pichincha",[datos],self.u),
                               lambda:banco.importar("Pichincha",[datos],self.u))
        self.assertEqual(sorted(x["nuevos"] for x in resultado),[0,1])
        self.assertEqual(CreditoBancario.objects.count(),1)
        self.assertEqual(LoteBancario.objects.count(),1)
