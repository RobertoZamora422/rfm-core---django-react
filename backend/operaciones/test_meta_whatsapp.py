import hmac
import json
from hashlib import sha256
from unittest.mock import Mock
from dataclasses import replace
from django.test import SimpleTestCase
from .meta_whatsapp import (ConfigPrueba, MetaPrueba, CanalBloqueado, EntregaIncierta,
    eventos_verificados, verificar_desafio)


class MetaPruebaTests(SimpleTestCase):
    def setUp(self):
        self.n = "593990000000"
        self.config = ConfigPrueba("v25.0", "123456", "654321", frozenset({self.n}),
            "token-ficticio", habilitado=True, numero_prueba_verificado=True)
        self.trans = Mock(return_value={"messages":[{"id":"wamid.ficticio"}]})

    def test_bloquea_sin_config_y_no_autorizados(self):
        for cfg, destino in [(replace(self.config,habilitado=False),self.n),
                             (replace(self.config,numero_prueba_verificado=False),self.n),
                             (self.config,"593990000001")]:
            with self.assertRaises(CanalBloqueado):
                MetaPrueba(cfg,self.trans).enviar_texto(destino,"Prueba")
        self.trans.assert_not_called()
        with self.assertRaises(CanalBloqueado):
            MetaPrueba(self.config).enviar_texto(self.n,"Prueba")

    def test_texto_aceptado_no_entregado(self):
        r=MetaPrueba(self.config,self.trans).enviar_texto(self.n,"Prueba")
        self.assertEqual(r,{"estado":"aceptado","id":"wamid.ficticio"})
        url, headers, raw=self.trans.call_args.args
        self.assertEqual(url,"https://graph.facebook.com/v25.0/123456/messages")
        self.assertEqual(json.loads(raw)["text"]["body"],"Prueba")
        self.assertEqual(json.loads(raw)["to"],self.n)

    def test_media_then_message(self):
        self.trans.side_effect=[{"id":"12345"},{"messages":[{"id":"wamid.png"}]}]
        cliente=MetaPrueba(self.config,self.trans)
        with self.assertRaises(ValueError):
            cliente.enviar_pase(self.n,b"no-png","Prueba")
        self.trans.assert_not_called()
        r=cliente.enviar_pase(self.n,b"\x89PNG\r\n\x1a\nprueba","Prueba")
        self.assertEqual(r["estado"],"aceptado")
        first, second=self.trans.call_args_list
        self.assertTrue(first.args[0].endswith("/media"))
        self.assertIn(b'name="file"; filename="pase.png"',first.args[2])
        self.assertEqual(json.loads(second.args[2])["image"]["id"],"12345")

    def test_resultado_incierto_no_reintento(self):
        self.trans.return_value={"messages":[]}
        with self.assertRaises(EntregaIncierta):
            MetaPrueba(self.config,self.trans).enviar_texto(self.n,"Prueba")
        self.trans.assert_called_once()

    def test_webhook_firma_whitelist_y_deduplicacion(self):
        self.assertEqual(verificar_desafio("subscribe","prueba","123","prueba"),"123")
        with self.assertRaises(CanalBloqueado):
            verificar_desafio("subscribe","otro","123","prueba")
        status={"id":"wamid.prueba","status":"delivered","recipient_id":self.n}
        payload={"object":"whatsapp_business_account","entry":[{"id":"654321","changes":[{
            "field":"messages","value":{"metadata":{"phone_number_id":"123456"},
            "statuses":[status,status,dict(status,recipient_id="593990000001"),dict(status,status=[])],
            "messages":[{"id":"wamid.entrada","from":self.n,"text":{"body":"privado"}}]}}]}]}
        raw=json.dumps(payload).encode()
        signature="sha256="+hmac.new(b"secreto",raw,sha256).hexdigest()
        eventos=eventos_verificados(raw,signature,"secreto",self.config)
        self.assertEqual(len(eventos),2)
        self.assertNotIn("privado",str(eventos))
        with self.assertRaises(CanalBloqueado):
            eventos_verificados(raw+b" ",signature,"secreto",self.config)
        self.assertEqual(eventos_verificados(raw,signature,"secreto",replace(self.config,phone_number_id="999999")),[])
