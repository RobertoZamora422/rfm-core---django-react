"""Adaptador Cloud API de Meta para una futura prueba con número de sandbox.

No se llama desde la aplicación ni se carga configuración de producción. Solo
emite solicitudes si un operador ha verificado un número de prueba, habilitado
explícitamente el adaptador y delimitado los destinatarios de prueba. Los tests
inyectan un transporte sin red. No se reintenta una entrega incierta.
"""
from dataclasses import dataclass, field
from hashlib import sha256
import hmac
import json
import re
import secrets
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, HTTPRedirectHandler

GRAPH = "https://graph.facebook.com"
MAX_RESPONSE = 1024*1024


class CanalBloqueado(Exception):
    pass


class EntregaIncierta(Exception):
    pass


class MetaRechazo(Exception):
    pass


def _numero(value):
    return isinstance(value,str) and re.fullmatch(r"[1-9][0-9]{6,14}",value) is not None


@dataclass(frozen=True)
class ConfigPrueba:
    version_api: str
    phone_number_id: str
    waba_id: str
    destinatarios: frozenset
    token: str = field(repr=False)
    habilitado: bool = False
    numero_prueba_verificado: bool = False
    # No se acepta el número comercial por defecto ni se infiere gratuidad
    # por un webhook recibido. La evidencia se comprueba en Meta antes de activar.

    def comprobar(self,destino):
        if not self.habilitado or not self.numero_prueba_verificado:
            raise CanalBloqueado("Canal real no habilitado; usa el ensayo.")
        if (not re.fullmatch(r"v[0-9]{1,3}\.0",self.version_api)
            or not re.fullmatch(r"[0-9]{5,30}",self.phone_number_id)
            or not re.fullmatch(r"[0-9]{5,30}",self.waba_id)
            or not self.token or not self.destinatarios
            or len(self.destinatarios)>5 or any(not _numero(n) for n in self.destinatarios)):
            raise CanalBloqueado("Configuración de prueba inválida.")
        if not _numero(destino) or destino not in self.destinatarios:
            raise CanalBloqueado("Destinatario no autorizado para el ensayo de Meta.")


def texto_payload(destino,texto):
    if not _numero(destino) or not isinstance(texto,str) or not 0<len(texto)<=4096:
        raise ValueError("Texto o destinatario inválido.")
    return dict(messaging_product="whatsapp",recipient_type="individual",to=destino,
        type="text",text=dict(body=texto,preview_url=False))


def imagen_payload(destino,media_id,caption):
    if (not _numero(destino) or not re.fullmatch(r"[0-9]{1,40}",str(media_id))
        or not isinstance(caption,str) or len(caption)>1024):
        raise ValueError("Imagen o destinatario inválido.")
    return dict(messaging_product="whatsapp",recipient_type="individual",to=destino,
        type="image",image=dict(id=str(media_id),caption=caption))


class _SinRedireccion(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        # El token jamás se reenvía a otro dominio.
        return None


def transporte_https(url,headers,body):
    # Host fijo, TLS del sistema y sin redirecciones. Este transporte no se
    # invoca en el ensayo desplegado; existe para la prueba supervisada futura.
    if not re.fullmatch(r"https://graph\.facebook\.com/v[0-9]{1,3}\.0/[0-9]{5,30}/(?:messages|media)",url):
        raise CanalBloqueado("Endpoint no permitido.")
    req=Request(url,data=body,headers=headers,method="POST")
    try:
        with build_opener(_SinRedireccion()).open(req,timeout=15) as response:
            data=response.read(MAX_RESPONSE+1)
        if len(data)>MAX_RESPONSE:
            raise EntregaIncierta("Respuesta demasiado grande; no reintentar automáticamente.")
        parsed=json.loads(data)
        if not isinstance(parsed,dict):
            raise EntregaIncierta("Respuesta desconocida; no reintentar automáticamente.")
        return parsed
    except HTTPError as exc:
        # No retornar el cuerpo: puede contener datos o identificadores privados.
        if 400<=exc.code<500 and exc.code not in {408,429}:
            raise MetaRechazo(f"Meta rechazó la solicitud (HTTP {exc.code}).") from None
        raise EntregaIncierta("Respuesta de Meta no concluyente. Revisión necesaria.") from None
    except (URLError,TimeoutError,OSError,ValueError):
        raise EntregaIncierta("Resultado incierto. No volver a enviar sin revisar.") from None


class MetaPrueba:
    """La activación y los secretos solo se introducen fuera del repositorio."""
    def __init__(self,config,transporte=None):
        self.config=config
        # Un llamador futuro debe seleccionar el transporte HTTPS deliberadamente.
        # Los tests inyectan un transporte local; no hay conexión por defecto.
        self.transporte=transporte

    def _post(self,destino,edge,body,content_type):
        self.config.comprobar(destino)
        if self.transporte is None:
            raise CanalBloqueado("No se seleccionó un transporte de prueba autorizado.")
        url=f"{GRAPH}/{self.config.version_api}/{self.config.phone_number_id}/{edge}"
        return self.transporte(url,{"Authorization":"Bearer "+self.config.token,
                  "Content-Type":content_type},body)

    def _mensaje(self,destino,payload):
        respuesta=self._post(destino,"messages",json.dumps(payload,ensure_ascii=False).encode(),"application/json")
        items=respuesta.get("messages",[]) if isinstance(respuesta,dict) else []
        mid=items[0].get("id") if isinstance(items,list) and items and isinstance(items[0],dict) else None
        if not isinstance(mid,str) or not mid.startswith("wamid.") or len(mid)>256:
            raise EntregaIncierta("Meta no devolvió un identificador de mensaje utilizable.")
        # Aceptación != entrega. La confirmación llega mediante webhook.
        return dict(estado="aceptado",id=mid)

    def enviar_texto(self,destino,texto):
        return self._mensaje(destino,texto_payload(destino,texto))

    def enviar_pase(self,destino,png,caption):
        self.config.comprobar(destino)
        if (not isinstance(png,bytes) or not png.startswith(b"\x89PNG\r\n\x1a\n")
            or len(png)>5*1024*1024 or not isinstance(caption,str) or len(caption)>1024):
            raise ValueError("PNG de pase o texto inválido.")
        boundary="rfm-"+secrets.token_hex(16)
        field1=(f"--{boundary}\r\nContent-Disposition: form-data; name=\"messaging_product\"\r\n\r\nwhatsapp\r\n").encode()
        field2=(f"--{boundary}\r\nContent-Disposition: form-data; name=\"type\"\r\n\r\nimage/png\r\n").encode()
        file=(f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"pase.png\"\r\nContent-Type: image/png\r\n\r\n").encode()
        body=field1+field2+file+png+f"\r\n--{boundary}--\r\n".encode()
        media=self._post(destino,"media",body,"multipart/form-data; boundary="+boundary)
        mid=media.get("id") if isinstance(media,dict) else None
        if not mid or not re.fullmatch(r"[0-9]{1,40}",str(mid)):
            raise EntregaIncierta("No se recibió identificador válido del medio. No se envió el mensaje.")
        return self._mensaje(destino,imagen_payload(destino,mid,caption))


def verificar_desafio(mode,token,challenge,token_esperado):
    if (not isinstance(token_esperado,str) or not token_esperado
        or mode!="subscribe" or not isinstance(token,str)
        or not hmac.compare_digest(token.encode(),token_esperado.encode())
        or not isinstance(challenge,str) or not re.fullmatch(r"[0-9]{1,100}",challenge)):
        raise CanalBloqueado("Desafío de webhook rechazado.")
    return challenge


def eventos_verificados(raw,signature,app_secret,config):
    """Valida bytes antes de parsear y devuelve solo eventos mínimos de prueba.

    No conserva texto de consultas, fotos ni datos fiscales. No es una bandeja
    de prospectos. Las claves devueltas permiten deduplicación persistente en
    la futura integración. Aquí se deduplica dentro de cada lote.
    """
    if not config.habilitado or not config.numero_prueba_verificado:
        raise CanalBloqueado("Webhook de prueba deshabilitado.")
    if not isinstance(raw,bytes) or len(raw)>MAX_RESPONSE or not isinstance(app_secret,str) or not app_secret:
        raise CanalBloqueado("Webhook inválido.")
    esperado="sha256="+hmac.new(app_secret.encode(),raw,sha256).hexdigest()
    if not isinstance(signature,str) or not hmac.compare_digest(signature.encode(),esperado.encode()):
        raise CanalBloqueado("Firma de webhook inválida.")
    try:
        payload=json.loads(raw)
    except (ValueError,UnicodeError):
        raise CanalBloqueado("JSON de webhook inválido.") from None
    if not isinstance(payload,dict) or payload.get("object")!="whatsapp_business_account":
        return []
    out={}
    def dicts(value):
        return [x for x in value if isinstance(x,dict)] if isinstance(value,list) else []
    for entry in dicts(payload.get("entry")):
        if str(entry.get("id"))!=config.waba_id:continue
        for cambio in dicts(entry.get("changes")):
            if cambio.get("field")!="messages":continue
            value=cambio.get("value")
            if not isinstance(value,dict):continue
            meta=value.get("metadata")
            if not isinstance(meta,dict) or str(meta.get("phone_number_id"))!=config.phone_number_id:continue
            for status in dicts(value.get("statuses")):
                mid= status.get("id");estado=status.get("status");numero=status.get("recipient_id")
                if (not _numero(numero) or numero not in config.destinatarios or not isinstance(mid,str)
                    or not mid.startswith("wamid.") or len(mid)>256 or not isinstance(estado,str) or estado not in {"sent","delivered","read","failed"}):continue
                key=f"{mid}:{estado}"
                out[key]=dict(clave=key,id=mid,estado=estado,numero=numero,timestamp=status.get("timestamp"))
            for msg in dicts(value.get("messages")):
                mid=msg.get("id");numero=msg.get("from")
                if (not _numero(numero) or numero not in config.destinatarios or not isinstance(mid,str)
                    or not mid.startswith("wamid.") or len(mid)>256):continue
                key=f"{mid}:recibido"
                out[key]=dict(clave=key,id=mid,estado="recibido",numero=numero,timestamp=msg.get("timestamp"),tipo=msg.get("type"))  # Sin contenido.
    return list(out.values())
