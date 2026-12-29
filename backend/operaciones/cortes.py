"""Cortes financieros históricos del evento, separados del cierre y del extracto diario."""
import hashlib
import json

from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied

from .banco import anotar_discrepancias, bloquear_cuenta
from .models import CorteJornada, CreditoBancario, Jornada, Movimiento
from .permisos import rol
from .revision import prefetch_abonos
from .serializers import BANCOS
from .services import Conflicto, bitacora, obtener_jornada


def pago(m):
    return dict(id=m.id, fecha=m.fecha.isoformat(), cuenta=m.cuenta, referencia=m.referencia,
                valor=m.valor, estado=("discrepancia" if m.discrepancia else
                    "extracto" if m.evidencia_banco_id else "manual" if m.verificado else "sin_verificar"))


def instantanea(j):
    """Solo importes registrados y trazabilidad; excluye nombres fiscales y teléfonos."""
    reservas = list(j.reservas.order_by("id").prefetch_related(prefetch_abonos()))
    gastos = list(j.gastos.order_by("id").values("id","clave","concepto","valor"))
    t = dict(venta=0, aplicado_activos=0, saldo_registrado=0, excedente_registrado=0,
             aplicado_cancelados=0, aplicado_en_disputa=0, aplicado_extracto=0,
             aplicado_manual=0, aplicado_no_verificado=0,
             gastos=sum(g["valor"] for g in gastos), pendientes_jornada=0,
             pendientes_sin_jornada=0, creditos_sin_comprobante=0)
    grupos = []
    for r in reservas:
        pagos = [dict(pago(a.movimiento), aplicacion=a.id) for a in sorted(r.abonos.all(), key=lambda a:a.id)]
        recibido = sum(a["valor"] for a in pagos)
        for a in pagos:
            estado = a["estado"]
            t[{"discrepancia":"aplicado_en_disputa","extracto":"aplicado_extracto",
               "manual":"aplicado_manual","sin_verificar":"aplicado_no_verificado"}[estado]] += a["valor"]
        if r.activa:
            t["venta"] += r.total
            t["aplicado_activos"] += recibido
            t["saldo_registrado"] += max(r.total-recibido,0)
            t["excedente_registrado"] += max(recibido-r.total,0)
        else:
            t["aplicado_cancelados"] += recibido
        grupos.append(dict(id=r.id, grupo=r.grupo or f"Grupo #{r.pk}", activa=r.activa,
            cobrables=r.cobrables, tarifa=r.tarifa, total=r.total, aplicado=recibido, pagos=pagos))
    # Los movimientos no aplicados asociados a otra jornada nunca forman parte de ésta.
    qs = anotar_discrepancias(Movimiento.objects.filter(aplicacion__isnull=True).filter(
        Q(jornada_sugerida=j.fecha) | Q(jornada_sugerida__isnull=True,fecha=j.fecha))).order_by("id")
    pendientes, sin_jornada = [], []
    for m in qs:
        (pendientes if m.jornada_sugerida == j.fecha else sin_jornada).append(pago(m))
    t["pendientes_jornada"] = sum(m["valor"] for m in pendientes)
    t["pendientes_sin_jornada"] = sum(m["valor"] for m in sin_jornada)
    # Vista del día bancario, no ingresos de la jornada; si existe comprobante
    # contradictorio se presenta allí y no también como crédito sin comprobante.
    coincidencias = Movimiento.objects.filter(cuenta=OuterRef("cuenta"),referencia=OuterRef("referencia"))
    creditos = [dict(id=c.id,cuenta=c.cuenta,referencia=c.referencia,fecha=c.fecha.isoformat(),valor=c.valor)
                for c in CreditoBancario.objects.filter(fecha=j.fecha).annotate(
                    con_comprobante=Exists(coincidencias)).filter(con_comprobante=False).order_by("id")]
    t["creditos_sin_comprobante"] = sum(c["valor"] for c in creditos)
    t["resultado_directo_estimado"] = t["venta"]-t["gastos"]
    datos = dict(version_esquema=1,fecha=j.fecha.isoformat(),totales=t,grupos=grupos,gastos=gastos,
                 pendientes_jornada=pendientes,pendientes_sin_jornada=sin_jornada,creditos_sin_comprobante=creditos)
    huella = hashlib.sha256(json.dumps(datos,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
    return dict(huella=huella,datos=datos)


def ficha(c, detalle=False):
    result = dict(numero=c.numero,huella=c.huella,creado_en=c.creado_en,
                  operador=c.operador.get_username(),nota=c.nota,totales=c.datos["totales"])
    if detalle:
        result["datos"] = c.datos
    return result


def consultar(fecha, numero=None):
    j=Jornada.objects.filter(fecha=fecha).first()
    if not j:
        raise NotFound("Configura primero la jornada.")
    cortes=j.cortes_financieros.select_related("operador").order_by("-numero")
    if numero is not None:
        c=cortes.filter(numero=numero).first()
        if not c:
            raise NotFound("No existe ese corte en la jornada.")
        return ficha(c,detalle=True)
    actual=instantanea(j)
    historial=list(cortes[:30])
    ultimo=historial[0] if historial else None
    return dict(actual=actual, generado_en=timezone.now(),
        estado="sin_corte" if not ultimo else "vigente" if ultimo.huella==actual["huella"] else "cambios",
        ultimo=ficha(ultimo,detalle=True) if ultimo else None,
        historial=[ficha(c) for c in historial],cantidad_cortes=ultimo.numero if ultimo else 0)


@transaction.atomic
def registrar(fecha,user,huella,nota,confirmado):
    if rol(user)!="administracion":
        raise PermissionDenied("Solo Administración registra cortes.")
    if not confirmado:
        raise Conflicto("Confirma que revisaste los importes e incidencias antes de registrar.")
    j=obtener_jornada(fecha)
    # Todas las escrituras bancarias usan cuenta -> movimiento; las de reservas,
    # jornada -> cuenta. Tomar ambas clases de bloqueo evita capturas parciales.
    for cuenta in sorted(BANCOS):
        bloquear_cuenta(cuenta)
    actual=instantanea(j)
    if actual["huella"]!=huella:
        raise Conflicto("Los importes o incidencias cambiaron. Actualiza y revisa antes de guardar el corte.")
    previo=j.cortes_financieros.order_by("-numero").first()
    if previo and previo.huella==huella:
        return previo,False
    c=CorteJornada.objects.create(jornada=j,numero=previo.numero+1 if previo else 1,
        huella=huella,datos=actual["datos"],nota=nota,operador=user)
    bitacora(j,user,"corte_financiero",numero=c.numero,huella=c.huella,nota=nota)
    return c,True
