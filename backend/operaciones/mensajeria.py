"""Bandeja de comunicación posterior al pago, sin transporte externo.

El mensaje se deriva del estado vigente de la reserva. La bandeja distingue la
preparación de la declaración de envío por el operador, nunca infiere entrega.
"""
from datetime import timedelta
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac, constant_time_compare
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from .models import Aviso, Jornada, Reserva
from .selectors import FINANZAS, OPERACION, base_reservas
from . import services as svc, pases
from .banco import credito_discrepante

TIPOS_CAJA = {"confirmacion", "abono", "cambio", "recordatorio"}
TIPOS_ATENCION = {"datos", "pase"}


def modo():
    # El ensayo nunca puede generar enlaces a números reales.
    return "asistido" if getattr(settings, "RFM_MENSAJERIA_ASISTIDA", False) else "ensayo"


def tipos(rol):
    return TIPOS_ATENCION | (TIPOS_CAJA if rol in FINANZAS else set()) if rol in OPERACION else set()


def celular(r):
    numero = r.contacto.telefono if r.contacto_id else ""
    return "593"+numero[1:] if len(numero) == 10 and numero.startswith("09") and numero.isascii() and numero.isdigit() else ""


def saldo(r):
    return max(0, r.total-sum(a.movimiento.valor for a in r.abonos.all()))


def en_disputa(r):
    return any(a.movimiento.discrepancia if hasattr(a.movimiento, "discrepancia")
               else bool(credito_discrepante(a.movimiento)) for a in r.abonos.all())


def habilitado(a, r, hoy):
    if a.estado != "pendiente" or not r.activa or r.jornada.fecha < hoy:
        return False
    if a.tipo in TIPOS_CAJA and en_disputa(r):
        return False
    if a.tipo == "recordatorio":
        return r.jornada.fecha == hoy+timedelta(days=1) and saldo(r) > 0
    if a.tipo == "datos":
        return bool(r.faltantes)
    if a.tipo == "pase":
        return pases.actual(r) is not None
    return True


def recordatorio(r):
    return (f"Hola, {r.responsable}. Le recordamos que su reserva de {r.nombre} "
            f"para el {r.jornada.fecha:%d/%m/%Y} tiene un saldo pendiente de "
            f"{svc.dinero(saldo(r))}. Le agradecemos completar el pago antes "
            "del día de la cena. Si ya realizó la transferencia, puede enviarnos "
            "el comprobante por este chat. Gracias, Rancho Flor María.")


def texto_actual(a, r):
    # Una confirmación que aún no salió debe mostrar el saldo vigente, incluso
    # si entre tanto el grupo cambió de cantidad o realizó otro abono.
    if a.tipo in {"confirmacion", "abono"}:
        try:
            mid = int(a.clave.rsplit(":", 1)[-1])
        except ValueError:
            return None
        aplicacion = next((p for p in r.abonos.all() if p.id == mid), None)
        if not aplicacion:
            return None
        if a.tipo == "confirmacion":
            intro = f"Hola, {r.responsable}. Confirmamos su reserva en Rancho Flor María. Recibimos {svc.dinero(aplicacion.movimiento.valor)}."
        else:
            intro = f"Hola, {r.responsable}. Recibimos un abono de {svc.dinero(aplicacion.movimiento.valor)}."
        return intro+"\n\n"+svc.resumen_cliente(r)+"\n\n¡Gracias por elegirnos!"
    if a.tipo == "cambio":
        return f"Hola, {r.responsable}. Actualizamos su reserva en Rancho Flor María.\n\n"+svc.resumen_cliente(r)
    if a.tipo == "recordatorio":
        return recordatorio(r)
    return a.texto


def firma(r, identidad, texto):
    # Si cualquier dato comunicado cambia, no se permite confirmar un envío
    # usando una pantalla anterior. No se envía PII en el identificador.
    return salted_hmac("rfm-mensaje-v1", repr((str(r.codigo), identidad, r.revision,
        celular(r), texto)), algorithm="sha256").hexdigest()


def fila(a, r, hoy):
    texto = texto_actual(a, r) if a.estado == "pendiente" else a.texto
    if texto is None:
        return None
    numero = celular(r) if a.estado == "pendiente" else ""
    pase = pases.actual(r) if a.tipo == "pase" and a.estado == "pendiente" else None
    orden = a.tipo in {"datos","pase"} and a.estado == "pendiente" and any(
        x.tipo == "confirmacion" and x.estado == "pendiente" for x in r.avisos.all())
    bloqueo = ("Primero registra la confirmación de reserva." if orden else
               "El pase no está vigente." if a.tipo == "pase" and not pase else
               "Falta vincular un celular válido del responsable." if not numero else "")
    return dict(id=a.id, reserva_id=r.id, grupo=r.nombre, responsable=r.responsable,
                fecha=r.jornada.fecha, tipo=a.tipo, estado=a.estado, texto=texto,
                telefono=numero, firma=firma(r, a.id, texto) if a.estado == "pendiente" else "",
                listo=bool(not bloqueo and habilitado(a,r,hoy)), bloqueo=bloqueo if a.estado == "pendiente" else "",
                creado_en=a.creado_en, resuelto_en=a.resuelto_en,
                pase=pases.ficha(pase) if pase else None)


def clave_recordatorio(r):
    return f"{r.codigo}:saldo:{r.jornada.fecha.isoformat()}"


def pendiente_recordatorio(r, hoy):
    return r.jornada.fecha == hoy+timedelta(days=1) and r.activa and not en_disputa(r) and saldo(r)>0 and not any(
        a.clave == clave_recordatorio(r) for a in r.avisos.all())


def bandeja(rol):
    hoy = timezone.localdate()
    # Incluye todo evento futuro y los últimos 30 días de historial/atención.
    # El listado no crea avisos ni modifica reservas.
    rs = base_reservas().filter(jornada__fecha__gte=hoy-timedelta(days=30)).order_by("jornada__fecha", "id")
    pendientes, historial, recordatorios, alertas = [], [], [], []
    permitidos = tipos(rol)
    for r in rs:
        if r.activa and rol in FINANZAS:
            importe = saldo(r)
            if rol == "administracion" and importe and r.jornada.fecha <= hoy and not en_disputa(r):
                alertas.append(dict(reserva_id=r.id, grupo=r.nombre, fecha=r.jornada.fecha, saldo=importe))
            if pendiente_recordatorio(r, hoy):
                texto = recordatorio(r)
                recordatorios.append(dict(reserva_id=r.id, grupo=r.nombre, responsable=r.responsable, fecha=r.jornada.fecha,
                    tipo="recordatorio", texto=texto, telefono=celular(r),
                    firma=firma(r, clave_recordatorio(r), texto)))
        for a in r.avisos.all():
            if a.tipo not in permitidos:
                continue
            if habilitado(a,r,hoy):
                item = fila(a, r, hoy)
                if item:
                    pendientes.append(item)
            elif a.estado in {"atendido","simulado"}:
                historial.append(fila(a,r,hoy))
    pendientes.sort(key=lambda p:(p["fecha"], p["reserva_id"], p["id"]))
    historial.sort(key=lambda p: (p["resuelto_en"] or p["creado_en"], p["id"]), reverse=True)
    return dict(modo=modo(), finanzas=rol in FINANZAS, administracion=rol=="administracion", hoy=hoy, pendientes=pendientes[:200], historial=historial[:100],
                recordatorios=recordatorios, alertas=alertas,
                total_pendientes=len(pendientes), total_historial=len(historial))


def bloquear_reserva(rid):
    # Mismo orden de locks que cambios de cupo y pago. Revalidar jornada tras
    # bloquear: un traslado concurrente no permite usar la anterior.
    jid = Reserva.objects.filter(pk=rid).values_list("jornada_id", flat=True).first()
    if jid is None:
        raise NotFound()
    j = Jornada.objects.select_for_update().get(pk=jid)
    try:
        return Reserva.objects.select_for_update().get(pk=rid,jornada=j)
    except Reserva.DoesNotExist:
        raise svc.Conflicto("La reserva cambió de jornada; actualiza la bandeja.") from None


@transaction.atomic
def preparar_recordatorio(rid, user, rol, token):
    if rol not in FINANZAS:
        raise PermissionDenied()
    r = bloquear_reserva(rid)
    hoy = timezone.localdate()
    texto = recordatorio(r)
    identidad = clave_recordatorio(r)
    if not pendiente_recordatorio(r,hoy) or not constant_time_compare(token,firma(r,identidad,texto)):
        raise svc.Conflicto("El saldo, fecha o destinatario cambió; actualiza la bandeja.")
    a = Aviso.objects.create(reserva=r, clave=identidad, tipo="recordatorio", texto=texto)
    svc.bitacora(r.jornada,user,"preparar_recordatorio",r,aviso=a.id)
    return fila(a,r,hoy)


@transaction.atomic
def registrar_envio(aid, user, rol, token, confirmado):
    rid = Aviso.objects.filter(pk=aid).values_list("reserva_id",flat=True).first()
    if rid is None:
        raise NotFound()
    r = bloquear_reserva(rid)
    a = Aviso.objects.select_for_update().get(pk=aid,reserva=r)
    if a.tipo not in tipos(rol):
        raise PermissionDenied()
    if a.estado in {"atendido","simulado"}:
        return {"resultado":"ya_registrado"}
    texto = texto_actual(a,r)
    hoy = timezone.localdate()
    if not habilitado(a,r,hoy) or not texto or not celular(r) or not constant_time_compare(token,firma(r,a.id,texto)):
        raise svc.Conflicto("El aviso, saldo o destinatario cambió; actualiza la bandeja.")
    # Separar confirmación de pago y petición de datos: no anticipar la
    # petición cuando la confirmación se encuentra todavía en la cola.
    if a.tipo in {"datos","pase"} and Aviso.objects.filter(reserva=r,tipo="confirmacion",estado="pendiente").exists():
        raise svc.Conflicto("Registra primero la confirmación de reserva.")
    if not confirmado:
        raise ValidationError("Confirma expresamente el registro del mensaje.")
    a.estado = "simulado" if modo()=="ensayo" else "atendido"
    a.texto, a.resuelto_por, a.resuelto_en = texto, user, timezone.now()
    a.save(update_fields=["estado","texto","resuelto_por","resuelto_en"])
    svc.bitacora(r.jornada,user,"mensaje_simulado" if a.estado=="simulado" else "mensaje_registrado",r,aviso=a.id,tipo=a.tipo,fecha=r.jornada.fecha.isoformat(),destino_ultimos4=celular(r)[-4:],
        pase_version=r.version if a.tipo=="pase" else None)
    return {"resultado":a.estado}
