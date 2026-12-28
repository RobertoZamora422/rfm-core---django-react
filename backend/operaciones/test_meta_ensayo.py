from datetime import timedelta
from hashlib import sha256
import hmac
import json
from unittest.mock import patch
from uuid import uuid4
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from . import meta_ensayo as lab, meta_whatsapp as meta
from .models import MetaEnsayoEnvio, MetaEnsayoEvento, Aviso, Reserva


@override_settings(ROOT_URLCONF="config.urls_ensayo",RFM_META_ENSAYO=True,RFM_META_MODO="simulado")
class LabSimuladoTests(APITestCase):
    base="/api/operaciones/meta/"
    def setUp(self):
        self.admin=get_user_model().objects.create_user(username="meta-admin",is_staff=True)
        self.client.force_authenticate(self.admin)
        self.destino=self.estado()["destinatarios"][0]["id"]

    def estado(self):
        r=self.client.get(self.base+"estado/")
        self.assertEqual(r.status_code,200)
        return r.data

    def enviar(self,tipo="confirmacion",intento=None,destino=None):
        return self.client.post(self.base+"enviar/",dict(intento=intento or str(uuid4()),tipo=tipo,
            destino=destino or self.destino,confirmado=True),format="json")

    def test_ensayo_flujo_completo_y_cero_red(self):
        with patch("operaciones.meta_whatsapp.transporte_https") as red:
            self.assertEqual(self.enviar().status_code,409)
            self.assertEqual(self.client.post(self.base+"simular-recepcion/",{}).status_code,200)
            self.assertTrue(self.estado()["destinatarios"][0]["ventana_abierta"])
            intento=str(uuid4())
            for tipo in ("confirmacion","datos","pase"):
                r=self.enviar(tipo,intento if tipo=="confirmacion" else None)
                self.assertEqual(r.status_code,200,r.data)
                self.assertEqual(r.data["estado"],"read")
            self.assertEqual(self.enviar(intento=intento).data["estado"],"read")
            self.assertEqual(MetaEnsayoEnvio.objects.count(),3)
            self.assertEqual(MetaEnsayoEvento.objects.count(),10)
            self.assertFalse(Reserva.objects.exists())
            self.assertFalse(Aviso.objects.exists())
            self.assertEqual(self.client.post(self.base+"webhook/",{}).status_code,404)
            red.assert_not_called()

    def test_limite_destinos_e_idempotencia(self):
        self.client.post(self.base+"simular-recepcion/",{})
        self.assertEqual(self.enviar(destino="a"*64).status_code,400)
        intento=str(uuid4())
        self.assertEqual(self.enviar(intento=intento).status_code,200)
        self.assertEqual(self.enviar("datos",intento).status_code,409)
        for _ in range(9):
            self.assertEqual(self.enviar().status_code,200)
        self.assertEqual(self.enviar().status_code,409)
        self.assertEqual(MetaEnsayoEnvio.objects.count(),10)

    def test_acceso_solo_admin_y_sin_rutas_en_core(self):
        otro=get_user_model().objects.create_user(username="meta-caja")
        otro.groups.add(Group.objects.get_or_create(name="RFM Caja")[0])
        self.client.force_authenticate(otro)
        self.assertEqual(self.client.get(self.base+"estado/").status_code,403)
        self.assertEqual(self.client.post(self.base+"simular-recepcion/",{}).status_code,403)
        self.assertEqual(self.enviar().status_code,403)
        self.client.force_authenticate(self.admin)
        with override_settings(ROOT_URLCONF="config.urls"):
            self.assertEqual(self.client.get(self.base+"estado/").status_code,404)
            self.assertEqual(self.client.post(self.base+"webhook/",{}).status_code,404)


@override_settings(ROOT_URLCONF="config.urls_ensayo",RFM_META_ENSAYO=True,
    RFM_META_MODO="sandbox",RFM_META_CLOUD=True,RFM_META_COSTO_CERO_VERIFICADO=True,
    RFM_META_NUMERO_PRUEBA_VERIFICADO=True,RFM_META_VERSION_API="v25.0",
    RFM_META_PHONE_ID="123456",RFM_META_WABA_ID="543210",RFM_META_DESTINATARIOS="593990000000",
    RFM_META_ACCESS_TOKEN="token-ficticio-no-real-123456",RFM_META_APP_SECRET="a"*32,
    RFM_META_VERIFY_TOKEN="b"*40)
class LabSandboxTests(APITestCase):
    base="/api/operaciones/meta/"
    numero="593990000000"

    def setUp(self):
        self.admin=get_user_model().objects.create_user(username="sandbox-admin",is_staff=True)
        self.client.force_authenticate(self.admin)
        self.c=lab.canal(); self.destino=self.c.destinatario(self.numero)

    def evento(self,mid="wamid.entrada",estado="recibido",numero=None,fecha=None,phone="123456",firma_valida=True):
        stamp=str(int((fecha or timezone.now()).timestamp()))
        value={"metadata":{"phone_number_id":phone}}
        numero=numero or self.numero
        if estado=="recibido":
            value["messages"]=[{"id":mid,"from":numero,"timestamp":stamp,"type":"text","text":{"body":"CONTENIDO PRIVADO"}}]
        else:
            value["statuses"]=[{"id":mid,"recipient_id":numero,"timestamp":stamp,"status":estado}]
        raw=json.dumps({"object":"whatsapp_business_account","entry":[{"id":"543210",
            "changes":[{"field":"messages","value":value}]}]}).encode()
        signature="sha256="+hmac.new(b"a"*32,raw,sha256).hexdigest()
        return self.client.post(self.base+"webhook/",raw,content_type="application/json",
            HTTP_X_HUB_SIGNATURE_256=signature if firma_valida else "sha256=incorrecta")

    def enviar(self,tipo="confirmacion",intento=None):
        return self.client.post(self.base+"enviar/",dict(intento=intento or str(uuid4()),
            tipo=tipo,destino=self.destino,confirmado=True),format="json")

    def test_coste_cero_y_challenge(self):
        with override_settings(RFM_META_COSTO_CERO_VERIFICADO=False):
            self.assertEqual(self.client.get(self.base+"estado/").data["modo"],"bloqueado")
            self.assertEqual(self.client.get(self.base+"webhook/").status_code,404)
            self.assertEqual(self.enviar().status_code,409)
        response=self.client.get(self.base+"webhook/",{"hub.mode":"subscribe","hub.verify_token":"b"*40,"hub.challenge":"12345"})
        self.assertEqual(response.content,b"12345")
        self.assertEqual(self.client.get(self.base+"webhook/",{"hub.mode":"subscribe","hub.verify_token":"mal","hub.challenge":"123"}).status_code,403)
        self.assertEqual(self.client.post(self.base+"simular-recepcion/").status_code,409)

    def test_firma_whitelist_dedup_y_ventana_real(self):
        with patch("operaciones.meta_whatsapp.transporte_https") as red:
            self.assertEqual(self.evento(firma_valida=False).status_code,403)
            self.assertEqual(self.evento(phone="999999").status_code,200)
            self.assertEqual(self.evento(numero="593990000001").status_code,200)
            self.assertEqual(MetaEnsayoEvento.objects.count(),0)
            self.assertEqual(self.evento(mid="wamid.antes",fecha=timezone.now()-timedelta(hours=25)).status_code,200)
            self.assertEqual(self.enviar().status_code,409)
            self.assertEqual(self.evento(mid="wamid.futuro",fecha=timezone.now()+timedelta(hours=2)).status_code,200)
            self.assertEqual(MetaEnsayoEvento.objects.count(),1)
            self.assertEqual(self.evento().status_code,200)
            self.assertEqual(self.evento().status_code,200)
            self.assertEqual(MetaEnsayoEvento.objects.count(),2)
            self.assertTrue(lab.ventana_abierta(lab.ultimo_recibido(self.c,self.destino)))
            red.assert_not_called()
        actual=str(list(MetaEnsayoEvento.objects.values()))
        self.assertNotIn(self.numero,actual)
        self.assertNotIn("CONTENIDO PRIVADO",actual)
        self.assertNotIn("wamid.",actual)

    def test_aceptado_webhook_fuera_de_orden_y_no_reintenta(self):
        self.evento()
        intento=str(uuid4())
        with patch("operaciones.meta_whatsapp.transporte_https",return_value={"messages":[{"id":"wamid.prueba"}]}) as red:
            r=self.enviar(intento=intento)
            self.assertEqual(r.status_code,200,r.data)
            self.assertEqual(r.data["estado"],"aceptado")
            self.assertEqual(self.enviar(intento=intento).data["estado"],"aceptado")
            red.assert_called_once()
        self.evento(mid="wamid.prueba",estado="read")
        self.evento(mid="wamid.prueba",estado="sent")
        self.evento(mid="wamid.prueba",estado="delivered")
        self.evento(mid="wamid.prueba",estado="delivered")
        self.assertEqual(self.client.get(self.base+"estado/").data["envios"][0]["estado"],"read")
        self.assertEqual(MetaEnsayoEvento.objects.count(),4)

    def test_envio_pase_y_resultado_incierto(self):
        self.evento()
        with patch("operaciones.meta_whatsapp.transporte_https",side_effect=[{"id":"12345"},{"messages":[{"id":"wamid.png"}]}]) as red:
            r=self.enviar("pase");self.assertEqual(r.data["estado"],"aceptado")
            self.assertEqual(red.call_count,2)
            self.assertIn(b"\x89PNG\r\n\x1a\n",red.call_args_list[0].args[2])
        intento=str(uuid4())
        with patch("operaciones.meta_whatsapp.transporte_https",side_effect=meta.EntregaIncierta()) as red:
            self.assertEqual(self.enviar("datos",intento).data["estado"],"incierto")
            self.assertEqual(self.enviar("datos",intento).data["estado"],"incierto")
            self.assertEqual(self.enviar("datos").status_code,409)
            red.assert_called_once()

    def test_simulado_no_abre_ventana_real(self):
        with override_settings(RFM_META_MODO="simulado"):
            lab.simular_recepcion()
        self.assertEqual(self.enviar().status_code,409)
