"""Emisión, renderizado y verificación privada de un pase compartido."""
import io
import re
from pathlib import Path
from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError
from .models import PaseDigital

ALFABETO = r"[2-9A-HJ-NP-Z]{12}"


def formato(codigo):
    return f"RF-{codigo[:4]}-{codigo[4:8]}-{codigo[8:]}"


def normalizar(valor):
    codigo = re.sub(r"[\s-]", "", valor.upper())
    if codigo.startswith("RF") and len(codigo) == 14:
        codigo = codigo[2:]
    if not re.fullmatch(ALFABETO, codigo):
        raise ValidationError("Introduce el código de 12 caracteres del pase.")
    return codigo


def vigente(p, r=None):
    r = r or p.reserva
    # Comprobar formato material además de versión: incluso una corrección
    # externa de datos no puede validar una tarjeta con datos obsoletos.
    return (r.activa and not r.faltantes and p.version == r.version
            and p.grupo == r.grupo and p.fecha == r.jornada.fecha and p.hora == r.hora
            and p.personas == r.personas and p.edicion == r.jornada.edicion)


def emitir(r):
    """Llamar dentro de la transacción de la jornada, tras comprobar el abono."""
    if not r.activa or r.faltantes or not r.abonos.exists():
        return None
    existentes = PaseDigital.objects.filter(reserva=r, version=r.version)
    anterior = existentes.first()
    if anterior:
        if vigente(anterior, r):
            return anterior
        # Fallar cerrado si se modificó la reserva fuera de sus servicios.
        from .services import Conflicto
        raise Conflicto("La versión del pase no coincide con la reserva.")
    for _ in range(4):
        try:
            with transaction.atomic():
                return PaseDigital.objects.create(reserva=r, version=r.version, grupo=r.grupo,
                    fecha=r.jornada.fecha, hora=r.hora, personas=r.personas, edicion=r.jornada.edicion)
        except IntegrityError:
            anterior = existentes.first()
            if anterior and vigente(anterior,r):
                return anterior
    from .services import Conflicto
    raise Conflicto("No se pudo emitir un código único de pase.")


def actual(r):
    if not r.activa or r.faltantes:
        return None
    p = next((p for p in r.pases.all() if p.version == r.version), None)
    return p if p and vigente(p,r) else None


def ficha(p):
    return dict(id=p.id, codigo=formato(p.codigo), version=p.version, grupo=p.grupo,
        fecha=p.fecha, hora=p.hora, personas=p.personas, edicion=p.edicion)


def consultar(codigo):
    p = PaseDigital.objects.select_related("reserva__jornada").filter(codigo=normalizar(codigo)).first()
    if not p:
        return {"estado": "no_encontrado"}
    r = p.reserva
    from .services import ingresados
    entradas = ingresados(r)
    hoy = timezone.localdate()
    if not r.activa:
        estado = "cancelado"
    elif not vigente(p,r):
        estado = "desactualizado"
    elif p.fecha != hoy:
        estado = "otra_fecha"
    elif entradas >= r.personas:
        estado = "completo"
    else:
        estado = "vigente"
    return dict(estado=estado, grupo=r.nombre, fecha=r.jornada.fecha, hora=r.hora,
        personas=r.personas, ingresados=entradas, restantes=max(0,r.personas-entradas),
        mesa=r.mesa, version=r.version, version_presentada=p.version,
        codigo=formato(p.codigo), reserva_id=r.id)


def obtener_imagen(pid):
    p = PaseDigital.objects.select_related("reserva__jornada").filter(pk=pid).first()
    if not p or not vigente(p) or p.fecha < timezone.localdate():
        raise NotFound("Pase no disponible o sustituido.")
    return p


def renderizar_png(p):
    """Prototipo funcional uniforme; el diseño y las ediciones se harán después.

    No usa fotos, tipografías externas, servicios externos ni datos fiscales.
    El QR contiene solo el código, no una URL pública ni información privada.
    """
    from PIL import Image, ImageDraw, ImageFont
    import qrcode

    W,H=1080,1360
    fondo,verde,tinta,gris="#fcfaf6","#173b2b","#1e2f25","#527063"
    im=Image.new("RGB",(W,H),fondo)
    d=ImageDraw.Draw(im)
    def font(size):
        return ImageFont.truetype(str(Path(__file__).with_name("fonts") / "DejaVuSans-Latin.ttf"),size=size)
    def texto(y,s,size,color=tinta,weight=False):
        f=font(size)
        d.text((W//2,y),s,font=f,anchor="mt",fill=color,stroke_width=1 if weight else 0)
    def partir(value,f,ancho):
        lineas=[];linea=""
        for palabra in value.split():
            for token in [palabra]:
                while d.textlength(token,font=f)>ancho:
                    k=1
                    while k<len(token) and d.textlength(token[:k+1],font=f)<=ancho:
                        k+=1
                    if linea: lineas.append(linea);linea=""
                    lineas.append(token[:k]);token=token[k:]
                propuesta=(linea+" "+token).strip()
                if d.textlength(propuesta,font=f)>ancho and linea:
                    lineas.append(linea);linea=token
                else:
                    linea=propuesta
        if linea:lineas.append(linea)
        return lineas or [value]

    d.rectangle((0,0,W,250),fill=verde)
    texto(58,"RANCHO FLOR MARÍA",48,"#ffffff",True)
    texto(130,"Pase de grupo",36,"#e7ede7")
    if getattr(settings,"RFM_PASE_ENSAYO",True):
        texto(198,"ENSAYO · NO VÁLIDO PARA EVENTOS REALES",24,"#f5db9b",True)
    else:
        texto(198,"Presente este pase en recepción",25,"#e7ede7")
    # Ajustar hasta 100 caracteres, incluso nombres largos sin espacios.
    size=58
    lines=partir(p.grupo,font(size),900)
    while len(lines)>3 and size>30:
        size-=2
        lines=partir(p.grupo,font(size),900)
    for i,line in enumerate(lines):
        texto(300+i*int(size*1.2),line,size,tinta,True)
    texto(535,"FECHA",26,gris)
    texto(574,p.fecha.strftime("%d/%m/%Y"),54,tinta,True)
    # Hora y cantidad son campos separados e inequívocos.
    for x,lab,val in [(305,"PERSONAS",str(p.personas)),(775,"HORA",p.hora.strftime("%H:%M"))]:
        d.text((x,670),lab,font=font(25),anchor="mt",fill=gris)
        d.text((x,711),val,font=font(60),anchor="mt",fill=tinta,stroke_width=1)
    d.line((85,807,995,807),fill="#c6d0c7",width=3)
    code=formato(p.codigo)
    qr=qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M,box_size=8,border=4)
    qr.add_data(code);qr.make(fit=True)
    img=qr.make_image(fill_color="#142c20",back_color="#ffffff").convert("RGB")
    # Mantener módulos cuadrados e íntegros (sin interpolación).
    im.paste(img,((W-img.width)//2,842))
    texto(1125,code,38,tinta,True)
    texto(1191,f"Versión {p.version} · {p.edicion}",27,gris)
    texto(1250,"Guarde o comparta este pase con su grupo.",27,tinta)
    b=io.BytesIO()
    im.save(b,format="PNG",optimize=True)
    return b.getvalue()
