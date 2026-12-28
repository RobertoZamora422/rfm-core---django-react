"""Laboratorio separado del flujo de clientes. Modo real solo tras autorización
y verificación del número de prueba y coste cero; ningún reenvío automático.
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone as utc
import hashlib
import hmac
import json
import re
from types import SimpleNamespace
from uuid import uuid4

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from . import meta_whatsapp as meta, pases
from .models import MetaEnsayoEnvio, MetaEnsayoEvento, MetaEnsayoSesion
from .services import Conflicto

# Nunca se utiliza un número de cliente ni se acepta texto libre para enviar.
SIM_NUMERO = "19999999999"
TIPOS = {"confirmacion", "datos", "pase"}
ENTRADAS = {"text","image","audio","video","document","location","contacts","button","interactive","sticker"}
VENTANA = timedelta(hours=24)
MARGEN = timedelta(minutes=5)
LIMITE_DIARIO = 10
MENSAJES = {
    "confirmacion": "ENSAYO RFM · Confirmamos la reserva ficticia Grupo Coral, 37 personas. Hemos registrado el abono de prueba. Este mensaje no corresponde a una reserva real.",
    "datos": "ENSAYO RFM · Para completar la ficha: Cédula o RUC, nombres, dirección, teléfono, correo electrónico, nombre del grupo y hora si faltan. No envíes datos reales en esta prueba.",
    "pase": "ENSAYO RFM · Pase digital ficticio. No es válido para eventos reales.",
}


def huella(valor):
    # Huella no reversible sin el secreto; el número y wamid no se almacenan.
    return hmac.new(settings.SECRET_KEY.encode(), valor.encode(), hashlib.sha256).hexdigest()


@dataclass(frozen=True)
class Canal:
    modo: str
    alcance: str = ""
    config: object = field(default=None,repr=False)
    app_secret: str = field(default="",repr=False)
    verify_token: str = field(default="",repr=False)

    def destinatario(self, numero):
        return huella(self.alcance + ":contacto:" + numero)

    def mensaje(self, mid):
        return huella(self.alcance + ":mensaje:" + mid)


def canal():
    if not getattr(settings, "RFM_META_ENSAYO", False):
        raise NotFound()
    modo = getattr(settings,"RFM_META_MODO","simulado")
    if modo == "simulado":
        return Canal(modo,huella("meta-ensayo-simulado"),meta.ConfigPrueba(
            "v25.0","12345","54321",frozenset({SIM_NUMERO}),"token-ficticio",True,True),
            "secreto-simulado-no-publico","")
    if modo != "sandbox" or not getattr(settings,"RFM_META_CLOUD",False):
        return Canal("bloqueado")
    if not getattr(settings,"RFM_META_COSTO_CERO_VERIFICADO",False):
        return Canal("bloqueado")
    nums=frozenset(n.strip() for n in getattr(settings,"RFM_META_DESTINATARIOS","").split(",") if n.strip())
    cfg=meta.ConfigPrueba(getattr(settings,"RFM_META_VERSION_API",""),getattr(settings,"RFM_META_PHONE_ID",""),
        getattr(settings,"RFM_META_WABA_ID",""),nums,getattr(settings,"RFM_META_ACCESS_TOKEN",""),
        True,getattr(settings,"RFM_META_NUMERO_PRUEBA_VERIFICADO",False))
    secreto=getattr(settings,"RFM_META_APP_SECRET","")
    verify=getattr(settings,"RFM_META_VERIFY_TOKEN","")
    if len(secreto)<32 or len(verify)<32 or secreto==verify or len(cfg.token)<20 or not nums:
        return Canal("bloqueado")
    try:
        cfg.comprobar(next(iter(nums)))
    except meta.CanalBloqueado:
        return Canal("bloqueado")
    return Canal("sandbox",huella("meta-ensayo:"+cfg.waba_id+":"+cfg.phone_number_id),cfg,secreto,verify)


def bloquear(c):
    MetaEnsayoSesion.objects.get_or_create(alcance=c.alcance)
    MetaEnsayoSesion.objects.select_for_update().get(alcance=c.alcance)


def _instante(valor,ahora):
    if not isinstance(valor,(str,int)) or isinstance(valor,bool) or not re.fullmatch(r"[0-9]{1,12}",str(valor)):
        return None
    try:
        dt=datetime.fromtimestamp(int(valor),tz=utc.utc)
    except (ValueError,OverflowError,OSError):
        return None
    # Un evento atrasado no abre la ventana por el mero hecho de recibirse ahora.
    if dt>ahora or dt<ahora-timedelta(days=30):
        return None
    return dt


@transaction.atomic
def registrar_webhook(c,raw,firma):
    verificados=meta.eventos_verificados(raw,firma,c.app_secret,c.config)
    ahora=timezone.now()
    nuevos=0
    for e in verificados:
        instante=_instante(e.get("timestamp"),ahora)
        if instante is None or (e["estado"]=="recibido" and (not isinstance(e.get("tipo"),str) or e["tipo"] not in ENTRADAS)):
            continue
        _,creado=MetaEnsayoEvento.objects.get_or_create(
            alcance=c.alcance,mensaje=c.mensaje(e["id"]),estado=e["estado"],
            defaults=dict(destinatario=c.destinatario(e["numero"]),ocurrido_en=instante))
        nuevos+=int(creado)
    return nuevos


def _generar_evento(c,numero,mid,estado):
    timestamp=str(int(timezone.now().timestamp()))
    value={"metadata":{"phone_number_id":c.config.phone_number_id}}
    if estado=="recibido":
        value["messages"]=[{"id":mid,"from":numero,"timestamp":timestamp,"type":"text","text":{"body":"mensaje ficticio"}}]
    else:
        value["statuses"]=[{"id":mid,"recipient_id":numero,"timestamp":timestamp,"status":estado}]
    raw=json.dumps({"object":"whatsapp_business_account","entry":[{"id":c.config.waba_id,
        "changes":[{"field":"messages","value":value}]}]}).encode()
    firma="sha256="+hmac.new(c.app_secret.encode(),raw,hashlib.sha256).hexdigest()
    return registrar_webhook(c,raw,firma)


def contacto(c,identificador):
    if not c.config:
        raise Conflicto("El laboratorio no está habilitado.")
    for numero in c.config.destinatarios:
        if hmac.compare_digest(c.destinatario(numero),identificador):
            return numero
    raise ValidationError("Destinatario de ensayo no autorizado.")


def ultimo_recibido(c,destino):
    return (MetaEnsayoEvento.objects.filter(alcance=c.alcance,destinatario=destino,estado="recibido")
        .order_by("-ocurrido_en").values_list("ocurrido_en",flat=True).first())


def ventana_abierta(ultimo,ahora=None):
    ahora=ahora or timezone.now()
    return bool(ultimo and ultimo<=ahora<ultimo+VENTANA-MARGEN)


def simular_recepcion():
    c=canal()
    if c.modo!="simulado":
        raise Conflicto("Los mensajes simulados no abren la ventana de Meta.")
    _generar_evento(c,SIM_NUMERO,"wamid.sim-in-"+uuid4().hex,"recibido")


def vista_envio(e):
    estados=set()
    if e.mensaje:
        estados=set(MetaEnsayoEvento.objects.filter(
            alcance=e.alcance,destinatario=e.destinatario,mensaje=e.mensaje).values_list("estado",flat=True))
    # Entregas fuera de orden nunca degradan una lectura ya acreditada.
    estado=next((x for x in ("read","delivered","failed","sent") if x in estados),e.estado)
    return dict(intento=e.intento,destinatario=e.destinatario,tipo=e.tipo,estado=estado,estado_transporte=e.estado,
                creado_en=e.creado_en,resuelto_en=e.resuelto_en)


def estado():
    c=canal()
    if not c.config:
        return dict(modo=c.modo,destinatarios=[],envios=[],webhook=False,restantes=0)
    ds=[]
    ahora=timezone.now()
    for numero in sorted(c.config.destinatarios):
        destino=c.destinatario(numero)
        ultimo=ultimo_recibido(c,destino)
        ds.append(dict(id=destino,etiqueta="Contacto ficticio" if c.modo=="simulado" else "Destino de prueba ····"+numero[-4:],
            ultimo_recibido=ultimo,ventana_abierta=ventana_abierta(ultimo,ahora),
            cierre=ultimo+VENTANA-MARGEN if ultimo else None))
    envios=MetaEnsayoEnvio.objects.filter(alcance=c.alcance)
    used=envios.filter(creado_en__gte=ahora-timedelta(hours=24)).count()
    return dict(modo=c.modo,destinatarios=ds,envios=[vista_envio(e) for e in envios.order_by("-creado_en")[:20]],
                webhook=c.modo=="sandbox",restantes=max(0,LIMITE_DIARIO-used))


def _simulado(url,headers,body):
    if url.endswith("/media"):
        return {"id":str(uuid4().int)}
    return {"messages":[{"id":"wamid.sim-out-"+uuid4().hex}]}


def _imagen_demo():
    # Sin FK ni reserva real; el código no existe en recepción.
    demo=SimpleNamespace(grupo="Grupo de ensayo Coral",fecha=timezone.localdate()+timedelta(days=1),
        hora=datetime.strptime("19:30","%H:%M").time(),personas=37,version=1,
        codigo="DEMOABCDEFGH",edicion="Navideña")
    return pases.renderizar_png(demo)


def enviar(intento,destino,tipo,user):
    c=canal()
    numero=contacto(c,destino)
    if tipo not in TIPOS:
        raise ValidationError("Tipo de prueba inválido.")
    # Reclamar la acción antes de contactar a Meta. Nunca se mantiene una
    # transacción abierta durante I/O, ni se repite una llamada incierta.
    with transaction.atomic():
        bloquear(c)
        previo=MetaEnsayoEnvio.objects.filter(pk=intento).first()
        if previo:
            if (previo.alcance,previo.destinatario,previo.tipo)!=(c.alcance,destino,tipo):
                raise Conflicto("El intento corresponde a otra prueba.")
            return vista_envio(previo)
        hoy=timezone.now()
        if not ventana_abierta(ultimo_recibido(c,destino),hoy):
            raise Conflicto("Espera un mensaje entrante verificado del destinatario de prueba.")
        envios=MetaEnsayoEnvio.objects.filter(alcance=c.alcance)
        if envios.filter(creado_en__gte=hoy-timedelta(hours=24)).count()>=LIMITE_DIARIO:
            raise Conflicto("Límite del laboratorio: diez intentos en 24 horas.")
        if envios.filter(destinatario=destino,tipo=tipo,estado__in=["procesando","incierto"]).exists():
            raise Conflicto("Existe un intento sin resultado concluyente. Revisa antes de volver a enviar.")
        e=MetaEnsayoEnvio.objects.create(intento=intento,alcance=c.alcance,destinatario=destino,
            tipo=tipo,operador=user)
    # Revalidar justo antes de enviar: la ventana puede haber expirado.
    resultado="incierto";mid=""
    try:
        if not ventana_abierta(ultimo_recibido(c,destino)):
            raise meta.CanalBloqueado("Ventana vencida.")
        cliente=meta.MetaPrueba(c.config,_simulado if c.modo=="simulado" else meta.transporte_https)
        if tipo=="pase":
            r=cliente.enviar_pase(numero,_imagen_demo(),MENSAJES[tipo])
        else:
            r=cliente.enviar_texto(numero,MENSAJES[tipo])
        mid=r["id"];resultado="aceptado"
    except (meta.CanalBloqueado,meta.MetaRechazo,ValueError):
        resultado="rechazado"
    except Exception:
        # Sin cuerpo, secreto, identificador ni destinatario en logs.
        resultado="incierto"
    e.estado=resultado;e.mensaje=c.mensaje(mid) if mid else "";e.resuelto_en=timezone.now()
    e.save(update_fields=["estado","mensaje","resuelto_en"])
    if c.modo=="simulado" and mid:
        for fase in ("sent","delivered","read"):
            _generar_evento(c,numero,mid,fase)
    return vista_envio(e)
