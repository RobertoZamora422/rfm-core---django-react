from datetime import timedelta
from django.db.models import Prefetch, Q
from django.utils import timezone
from .models import Aplicacion, Aviso, Jornada, Movimiento, Reserva
from .ocupacion import evaluar, evaluar_jornada
from .banco import anotar_discrepancias, credito_discrepante
from .revision import core_por_fechas, estado_revision, prefetch_abonos

FINANZAS = {"administracion", "caja"}
OPERACION = FINANZAS | {"atencion"}
FICHAS = ("identificacion", "nombres_factura", "direccion_factura", "telefono_factura", "correo_factura")


def base_reservas():
    return Reserva.objects.select_related("jornada", "contacto").prefetch_related(
        "ingresos", "avisos", prefetch_abonos(), "pases")


def fila_movimiento(m):
    conflicto = m.discrepancia if hasattr(m, "discrepancia") else bool(credito_discrepante(m))
    return dict(id=m.id, cuenta=m.cuenta, referencia=m.referencia, fecha=m.fecha.isoformat(),
                pagador=m.pagador, valor=m.valor, verificado=m.verificado,
                observacion=m.observacion, jornada_sugerida=m.jornada_sugerida, discrepancia=conflicto,
                aplicable=m.verificado and not conflicto,
                verificacion="conflicto" if conflicto else "extracto" if m.evidencia_banco_id else "manual" if m.verificado else "pendiente")


def fila_reserva(r, rol):
    ingresos = list(r.ingresos.all())
    entradas = sum(x.cantidad for x in ingresos if not x.corregido)
    item = dict(id=r.id, codigo=str(r.codigo), grupo=r.nombre, personas=r.personas,
                hora=r.hora, hora_fin=r.hora_fin, mesa=r.mesa, activa=r.activa, version=r.version, ingresados=entradas)
    if rol in {"puerta", "administracion"}:
        from .pases import actual, formato
        p = actual(r)
        item["codigo_pase"] = formato(p.codigo) if p else None
        item["tandas"] = [dict(id=x.id, cantidad=x.cantidad, instante=x.instante)
                          for x in ingresos if not x.corregido]
    if rol == "puerta":
        return item
    item.update(menu=r.menu, cobrables=r.cobrables, puestos=r.puestos)
    if rol in OPERACION:
        from .pases import actual, ficha
        pase = actual(r)
        item["pase"] = ficha(pase) if pase else None
        hoy = timezone.localdate()
        pago = sum(x.movimiento.valor for x in r.abonos.all()) if rol in FINANZAS else None
        disputa = any(a.movimiento.discrepancia for a in r.abonos.all()) if rol in FINANZAS else False
        def vigente(a):
            return (a.estado == "pendiente" and r.activa and r.jornada.fecha >= hoy
                    and (rol in FINANZAS or a.tipo in {"datos", "pase"})
                    and (not disputa or a.tipo in {"datos", "pase"})
                    and (a.tipo != "recordatorio" or (r.jornada.fecha == hoy+timedelta(days=1)
                                                      and pago is not None and r.total > pago)))
        item.update(nombre_grupo=r.grupo, responsable=r.responsable, contacto=r.contacto_id,
                    faltantes=r.faltantes, revision=r.revision,
                    avisos=[dict(id=a.id, tipo=a.tipo, texto=a.texto) for a in r.avisos.all()
                            if vigente(a)])
        # Atención ve qué falta, caja y administración pueden recuperar los datos fiscales.
        if rol in FINANZAS:
            item.update(discrepancia_bancaria=disputa, telefono_contacto=r.contacto.telefono if r.contacto else "", tarifa=r.tarifa, total=r.total, pagado=pago, saldo=max(r.total-pago, 0),
                        a_favor=max(pago-r.total, 0), vencido=r.jornada.fecha <= timezone.localdate()
                        and r.total > pago, pagos=[fila_movimiento(x.movimiento) for x in r.abonos.all()],
                        **{k: getattr(r, k) for k in FICHAS})
    return item


def semana(fecha, rol):
    inicio = fecha-timedelta(days=fecha.weekday())
    js = {j.fecha: j for j in Jornada.objects.filter(
        fecha__range=[inicio-timedelta(days=1), inicio+timedelta(days=7)]).prefetch_related(
            Prefetch("reservas", queryset=base_reservas()))}
    pendientes = {}
    if rol in FINANZAS:
        for m in Movimiento.objects.filter(aplicacion__isnull=True,
            jornada_sugerida__range=[inicio, inicio+timedelta(days=6)]).only("jornada_sugerida"):
            pendientes[m.jornada_sugerida] = pendientes.get(m.jornada_sugerida, 0)+1
    todas = [r for j in js.values() for r in j.reservas.all() if r.activa]
    out = []
    for i in range(7):
        dia = inicio+timedelta(days=i)
        j = js.get(dia)
        row = dict(fecha=dia.isoformat(), configurada=bool(j), grupos=0, personas=0)
        if j:
            rs = [r for r in j.reservas.all() if r.activa]
            row.update(grupos=len(rs), personas=sum(r.personas for r in rs),
                       ocupacion=evaluar(dia, j.umbral_alerta, todas))
            if rol in FINANZAS:
                row["pagos_disputados"] = sum(1 for r in j.reservas.all() for a in r.abonos.all()
                                             if a.movimiento.discrepancia)
                row["saldo"] = sum(max(r.total-sum(a.movimiento.valor for a in r.abonos.all()), 0)
                                   for r in rs)
        if rol in FINANZAS:
            row["por_revisar"] = pendientes.get(dia, 0)
        out.append(row)
    return out


def jornada(fecha, rol):
    j = Jornada.objects.filter(fecha=fecha).prefetch_related(
        Prefetch("reservas", queryset=base_reservas().order_by("hora", "id")), "gastos").first()
    if not j:
        return {"fecha": fecha, "configurada": False, "grupos": []}
    rs = list(j.reservas.all())
    activos = [r for r in rs if r.activa]
    data = dict(fecha=fecha, generado_en=timezone.now(), configurada=True, umbral_alerta=j.umbral_alerta, edicion=j.edicion,
                cierre=j.cierre if rol in FINANZAS | {"servicio"} else bool(j.cierre),
                ocupacion=evaluar_jornada(j, activos),
                personas=sum(r.personas for r in activos),
                grupos=[fila_reserva(r, rol) for r in (rs if rol in FINANZAS else activos)])
    if rol in FINANZAS:
        core = core_por_fechas([fecha])[fecha]
        gastos = list(j.gastos.all())
        data["contratos_core"] = [dict(id=c["id"], nombre=c["persona__nombre"],
            valor=str(c["valor_final"]), abonado=str(c["monto_abonado"]), estado=c["estado_contrato"])
            for c in core["contratos"]]
        data["costos_core"] = [dict(id=c["id"], contrato=c["contrato_id"], concepto=c["concepto"],
            valor=str(c["valor"])) for c in core["costos"]]
        data["gastos_core"] = [dict(id=g["id"], concepto=g["concepto"], valor=str(g["valor"]))
            for g in core["adicionales"]]
        data.update(**estado_revision(j, rs, gastos, core), nota_conciliacion=j.nota_conciliacion,
                    gastos=[dict(clave=g.clave,concepto=g.concepto,valor=g.valor) for g in gastos],
                    movimientos=[fila_movimiento(m) for m in anotar_discrepancias(Movimiento.objects.filter(
                        aplicacion__isnull=True).filter(Q(jornada_sugerida=fecha) |
                                                       Q(jornada_sugerida__isnull=True))).order_by("fecha", "id")])
    return data


def periodo(inicio, fin):
    """Separar jornadas ya revisadas de aquellas que podrían duplicar ventas históricas."""
    js = Jornada.objects.filter(fecha__range=[inicio, fin]).prefetch_related(
        Prefetch("reservas", queryset=base_reservas()), "gastos")
    def totales():
        return dict(jornadas=0, grupos=0, vendido=0, cobrado=0, saldo=0, credito=0,
                    retenido=0, gastos=0)
    total, incluido = totales(), totales()
    jornadas_en_disputa, cobros_en_disputa = 0, 0
    js = list(js)
    core = core_por_fechas([j.fecha for j in js])
    for j in js:
        d = totales()
        d["jornadas"] = 1
        for r in j.reservas.all():
            recibido = sum(x.movimiento.valor for x in r.abonos.all())
            if r.activa:
                d["grupos"] += 1
                d["vendido"] += r.total
                d["cobrado"] += recibido
                d["saldo"] += max(0, r.total-recibido)
                d["credito"] += max(0, recibido-r.total)
            else:
                d["retenido"] += recibido
        gastos = list(j.gastos.all())
        d["gastos"] = sum(x.valor for x in gastos)
        revision = estado_revision(j, list(j.reservas.all()), gastos, core[j.fecha])
        vigente = revision["conciliada"]
        conflictos = revision["conflictos_aplicados"]
        jornadas_en_disputa += bool(conflictos)
        cobros_en_disputa += sum(c["valor"] for c in conflictos)
        for k, v in d.items():
            total[k] += v
            if vigente:
                incluido[k] += v
    cobros = Aplicacion.objects.filter(movimiento__fecha__range=[inicio, fin]).select_related("movimiento")
    return dict(total=total, incluido=incluido,
                jornadas_en_disputa=jornadas_en_disputa, cobros_en_disputa=cobros_en_disputa,
                jornadas_por_conciliar=total["jornadas"]-incluido["jornadas"],
                cobros_por_fecha_movimiento=sum(a.movimiento.valor for a in cobros))
