"""Cada operación sobre reservas toma primero el bloqueo de jornada."""
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from django.core.exceptions import ValidationError as ModeloError
from negocio.models import Persona
from negocio.persona_services import crear_persona, PersonaDuplicadaError, buscar_persona_existente
from negocio.validators import normalizar_nombre_persona
from rest_framework.exceptions import APIException, ValidationError, NotFound
from .models import Aplicacion, Aviso, Gasto, Ingreso, Jornada, Movimiento, Registro, Reserva, CreditoBancario
from .banco import normalizar_referencia, bloquear_cuenta, conciliar_movimiento, coincide, credito_discrepante


class Conflicto(APIException):
    status_code = 409
    default_detail = "La información cambió. Actualiza la jornada."


def pagado(r):
    return r.abonos.aggregate(total=Sum("movimiento__valor", default=0))["total"]


def ingresados(r):
    return r.ingresos.filter(corregido=False).aggregate(total=Sum("cantidad", default=0))["total"]


def validar_horario(hora, hora_fin):
    if hora_fin is not None and (hora is None or hora_fin == hora):
        raise ValidationError({"hora_fin": "Indica una hora de llegada y una salida distinta; una salida anterior corresponde al día siguiente."})


def enlazar_contacto(datos, responsable):
    telefono = datos.pop("telefono_contacto", "")
    if not telefono:
        return
    p = buscar_persona_existente(telefono)
    if not p:
        try:
            nombre = normalizar_nombre_persona(responsable)
            p = crear_persona(nombre=nombre, telefono=telefono, origen=Persona.Origen.REGISTRO_MANUAL)
        except PersonaDuplicadaError as exc:
            p = exc.persona
        except ModeloError as exc:
            raise ValidationError(exc.messages) from exc
    datos["contacto"] = p


def marcar_revision(j):
    if j.conciliada:
        j.conciliada = False
        j.save(update_fields=["conciliada"])


def bitacora(j, user, accion, r=None, **detalle):
    Registro.objects.create(jornada=j, operador=user, reserva=r, accion=accion, detalle=detalle)


def obtener_jornada(fecha):
    try:
        return Jornada.objects.select_for_update().get(fecha=fecha)
    except Jornada.DoesNotExist:
        raise NotFound("Configura primero la jornada.") from None


def obtener_reserva(j, rid):
    try:
        return Reserva.objects.select_for_update().get(pk=rid, jornada=j, activa=True)
    except Reserva.DoesNotExist:
        raise NotFound("El grupo no está confirmado en esta jornada.") from None


def dinero(c):
    return f"${c//100:,}.{c%100:02d}"


def aviso(r, clave, tipo, texto):
    Aviso.objects.get_or_create(clave=f"{r.codigo}:{clave}", defaults=dict(
        reserva=r, tipo=tipo, texto=texto))


def datos_pase(r):
    faltan = r.faltantes
    if faltan:
        facturacion = [("cédula o RUC", "Cédula o RUC:"), ("nombres o razón social", "Nombres:"),
                       ("dirección", "Dirección:"), ("teléfono", "Teléfono:"),
                       ("correo electrónico", "Correo electrónico:")]
        campos = [etiqueta for campo, etiqueta in facturacion if campo in faltan]
        otros = []
        if "nombre del grupo" in faltan:
            otros.append("Nombre del grupo:")
        if "hora de llegada" in faltan:
            otros.append("Hora aproximada de llegada:")
        partes = []
        if campos:
            partes.append("Para emitir su factura, por favor ayúdenos con los siguientes datos:\n" + "\n".join(campos))
        if otros:
            partes.append("También necesitamos confirmar:\n" + "\n".join(otros))
        texto = "\n\n".join(partes) + "\nMuchas gracias."
        tipo = "datos"
    else:
        from .pases import emitir
        pase = emitir(r)
        if not pase:
            return
        tipo = "pase"
        texto = (f"Pase de {r.nombre} · {r.jornada.fecha:%d/%m/%Y} · {r.personas} personas · "
                 f"{r.hora:%H:%M} · versión {r.version}. ¡Los esperamos en el Rancho!")
    ultimo = Aviso.objects.filter(reserva=r,tipo__in=["datos","pase"]).order_by("-id").first()
    # Una edición no relacionada no vuelve a pedir los mismos datos.
    if ultimo and ultimo.tipo == tipo and ultimo.texto == texto and ultimo.estado != "sustituido":
        return
    Aviso.objects.filter(reserva=r,estado="pendiente",tipo__in=["datos","pase"]).update(estado="sustituido")
    aviso(r, f"{tipo}:{r.revision}", tipo, texto)


def resumen_cliente(r):
    saldo = max(0, r.total-pagado(r))
    texto = (f"{r.nombre} · {r.jornada.fecha:%d/%m/%Y} · {r.personas} personas. "
             f"Total {dinero(r.total)}. ")
    if saldo:
        texto += f"Saldo pendiente {dinero(saldo)}. "
        if r.jornada.fecha > timezone.localdate():
            texto += "El saldo se completa antes del día de la cena."
    else:
        texto += "Su reserva está pagada."
    return texto


@transaction.atomic
def configurar(fecha, user, umbral_alerta, edicion):
    j, nuevo = Jornada.objects.get_or_create(fecha=fecha, defaults={"umbral_alerta": umbral_alerta, "edicion": edicion})
    j = obtener_jornada(fecha)
    cambio = j.edicion != edicion
    anterior = j.umbral_alerta
    j.umbral_alerta, j.edicion = umbral_alerta, edicion
    j.save(update_fields=["umbral_alerta", "edicion"])
    if cambio:
        for r in Reserva.objects.select_for_update().filter(jornada=j, activa=True):
            r.version += 1
            r.revision += 1
            r.save(update_fields=["version", "revision"])
            datos_pase(r)
    bitacora(j, user, "crear_jornada" if nuevo else "configurar_jornada", umbral_anterior=anterior, umbral_alerta=umbral_alerta)
    return j


@transaction.atomic
def capturar(data, user):
    clave = normalizar_referencia(data["referencia"])
    bloquear_cuenta(data["cuenta"])
    valores = {**data, "referencia": clave}
    cuenta, ref = valores.pop("cuenta"), valores.pop("referencia")
    m, nuevo = Movimiento.objects.get_or_create(cuenta=cuenta, referencia=ref, defaults={**valores, "registrado_por": user})
    if not nuevo and (m.valor != data["valor"] or m.fecha != data["fecha"]):
        raise Conflicto("La referencia existe con otros datos. Revisión de caja requerida.")
    conciliar_movimiento(m, user)
    return m, nuevo


@transaction.atomic
def verificar(mid, user):
    cuenta = Movimiento.objects.only("cuenta").get(pk=mid).cuenta
    bloquear_cuenta(cuenta)
    m = Movimiento.objects.select_for_update().get(pk=mid)
    if m.cuenta != cuenta:
        raise Conflicto("El comprobante cambió de cuenta. Actualiza antes de verificar.")
    credito = CreditoBancario.objects.filter(cuenta=m.cuenta, referencia=m.referencia).first()
    if credito and not coincide(m, credito):
        raise Conflicto("El extracto contiene esa referencia con otra fecha o importe. Revisa ambos registros.")
    conciliar_movimiento(m, user)
    if not m.verificado:
        m.verificado, m.verificado_por, m.verificado_en = True, user, timezone.now()
        m.save(update_fields=["verificado", "verificado_por", "verificado_en"])
    return m


@transaction.atomic
def aplicar(fecha, mid, user, *, rid=None, grupo=None, autorizacion=False, cocina=False):
    j = obtener_jornada(fecha)
    cuenta = Movimiento.objects.only("cuenta").get(pk=mid).cuenta
    bloquear_cuenta(cuenta)
    m = Movimiento.objects.select_for_update().get(pk=mid)
    if m.cuenta != cuenta:
        raise Conflicto("El comprobante cambió de cuenta. Actualiza antes de aplicarlo.")
    previa = Aplicacion.objects.filter(movimiento=m).first()
    if previa:
        return {"resultado": "ya_aplicado", "reserva_id": previa.reserva_id}
    if not m.verificado:
        raise Conflicto("El movimiento todavía no está verificado en el banco.")

    def pendiente(motivo):
        m.jornada_sugerida, m.observacion = fecha, motivo
        m.save(update_fields=["jornada_sugerida", "observacion"])
        return {"resultado": motivo}

    if credito_discrepante(m):
        return pendiente("requiere_revision_bancaria")
    if rid is not None:
        r = obtener_reserva(j, rid)
        tipo = "abono"
    else:
        hoy = timezone.localdate()
        n = grupo["personas"]
        if fecha < hoy:
            return pendiente("fecha_pasada")
        if fecha == hoy and not (user.is_staff and autorizacion and cocina
                                 and m.valor >= n * grupo["tarifa"]):
            return pendiente("requiere_autorizacion_pago_total_y_cocina")
        if j.cierre is not None and not cocina:
            return pendiente("requiere_cocina")
        validar_horario(grupo.get("hora"), grupo.get("hora_fin"))
        enlazar_contacto(grupo, grupo["responsable"])
        r = Reserva.objects.create(jornada=j, puestos=n, cobrables=n, **grupo)
        tipo = "confirmacion"
    app = Aplicacion.objects.create(movimiento=m, reserva=r)
    marcar_revision(j)
    m.observacion = ""
    m.save(update_fields=["observacion"])
    bitacora(j, user, tipo, r, aplicacion=app.id, monto=m.valor)
    aviso(r, f"pago:{app.id}", tipo, f"Recibimos {dinero(m.valor)}. " + resumen_cliente(r))
    if tipo == "confirmacion":
        datos_pase(r)
    result = {"resultado": tipo, "reserva_id": r.id}
    if tipo == "confirmacion":
        from .ocupacion import evaluar_jornada
        result["ocupacion"] = evaluar_jornada(j)
    return result


@transaction.atomic
def editar(fecha, rid, user, revision, datos, cocina=False):
    j = obtener_jornada(fecha)
    r = obtener_reserva(j, rid)
    if r.revision != revision:
        raise Conflicto("Otro usuario actualizó el grupo; vuelve a abrirlo.")
    n = datos.get("personas", r.personas)
    if n < ingresados(r):
        raise Conflicto("La cantidad no puede ser menor al ingreso registrado.")
    validar_horario(datos.get("hora", r.hora), datos.get("hora_fin", r.hora_fin))
    if j.cierre is not None and n > r.personas and not cocina:
        raise Conflicto("Consulta a cocina y montaje antes de aumentar.")
    cambio = any(datos.get(k, getattr(r, k)) != getattr(r, k)
                 for k in ("personas", "hora", "grupo"))
    anterior = r.personas
    total_anterior = r.total
    ficha_completa = not r.faltantes
    enlazar_contacto(datos, datos.get("responsable", r.responsable))
    for k, v in datos.items():
        setattr(r, k, v)
    r.cobrables = max(r.cobrables, n) if j.cierre is not None else n
    r.puestos = max(r.puestos, n) if j.cierre is not None else n
    r.revision += 1
    # Si se vuelve a abrir una ficha completa se revoca el pase anterior,
    # aun cuando sus datos visibles no hayan variado.
    if cambio or (ficha_completa and r.faltantes):
        r.version += 1
    r.save()
    if r.total != total_anterior:
        marcar_revision(j)
    bitacora(j, user, "editar", r, anterior=anterior, personas=n, total_anterior=total_anterior, total=r.total)
    if cambio:
        Aviso.objects.filter(reserva=r, estado="pendiente", tipo="cambio").update(estado="sustituido")
        aviso(r, f"cambio:{r.revision}", "cambio", "Actualizamos su reserva. " + resumen_cliente(r))
    datos_pase(r)
    return r


@transaction.atomic
def cerrar(fecha, user):
    j = obtener_jornada(fecha)
    if j.cierre is not None:
        return j
    j.cierre = dict(operador=user.username, instante=timezone.now().isoformat(),
                   grupos=list(j.reservas.filter(activa=True).values("id", "grupo", "menu", "cobrables")))
    j.save(update_fields=["cierre"])
    bitacora(j, user, "cierre_cocina")
    return j


@transaction.atomic
def mesas(fecha, rid, user, mesa):
    j = obtener_jornada(fecha)
    r = obtener_reserva(j, rid)
    if r.mesa != mesa:
        r.mesa = mesa
        r.revision += 1
        r.save(update_fields=["mesa", "revision"])
        bitacora(j, user, "mesas", r, mesa=mesa)


@transaction.atomic
def entrada(fecha, rid, user, intento, cantidad, pase_id=None):
    j = obtener_jornada(fecha)
    r = obtener_reserva(j, rid)
    if j.fecha != timezone.localdate():
        raise Conflicto("La recepción está disponible el día de la cena.")
    anterior = Ingreso.objects.filter(intento=intento).first()
    if anterior:
        if anterior.reserva_id != rid or anterior.cantidad != cantidad:
            raise Conflicto("El intento ya fue registrado con otros datos.")
        return "repetida"
    if pase_id is not None:
        from .models import PaseDigital
        from .pases import vigente
        p = PaseDigital.objects.filter(pk=pase_id,reserva=r).first()
        if not p or not vigente(p,r):
            raise Conflicto("Este pase fue sustituido o ya no es válido.")
    if cantidad > r.personas-ingresados(r):
        raise Conflicto("La tanda supera los ingresos restantes.")
    Ingreso.objects.create(reserva=r, intento=intento, cantidad=cantidad, operador=user)
    bitacora(j, user, "ingreso", r, cantidad=cantidad, via="pase" if pase_id is not None else "lista_manual", pase_id=pase_id)
    return "ingreso"


@transaction.atomic
def corregir(fecha, rid, iid, user, motivo):
    j = obtener_jornada(fecha)
    r = obtener_reserva(j, rid)
    item = Ingreso.objects.filter(reserva=r, pk=iid, corregido=False).first()
    if not item:
        raise Conflicto("La tanda ya fue corregida o no corresponde.")
    item.corregido = True
    item.save(update_fields=["corregido"])
    bitacora(j, user, "correccion_ingreso", r, tanda=iid, motivo=motivo)


@transaction.atomic
def cancelar(fecha, rid, user, motivo):
    j = obtener_jornada(fecha)
    r = obtener_reserva(j, rid)
    if ingresados(r):
        raise Conflicto("Ya existen ingresos en puerta. Requiere revisión.")
    r.activa = False
    r.version += 1
    r.revision += 1
    r.save()
    Aviso.objects.filter(reserva=r, estado="pendiente").update(estado="sustituido")
    marcar_revision(j)
    bitacora(j, user, "cancelar", r, motivo=motivo)


@transaction.atomic
def trasladar(fecha, rid, user, nueva, motivo):
    if nueva <= timezone.localdate() or nueva == fecha:
        raise ValidationError("Elige otra jornada futura.")
    # Bloqueo de ambas jornadas en el mismo orden para evitar interbloqueos.
    js = {j.fecha: j for j in Jornada.objects.select_for_update().filter(
        fecha__in=[fecha, nueva]).order_by("id")}
    if len(js) != 2:
        raise NotFound("Configura ambas jornadas.")
    origen, destino = js[fecha], js[nueva]
    r = obtener_reserva(origen, rid)
    if ingresados(r) or destino.cierre is not None:
        raise Conflicto("El traslado requiere cocina abierta y ningún ingreso.")
    bitacora(origen, user, "traslado_salida", r, destino=nueva.isoformat(), motivo=motivo)
    r.jornada, r.mesa = destino, ""
    r.puestos = r.cobrables = r.personas
    r.version += 1
    r.revision += 1
    r.save()
    Aviso.objects.filter(reserva=r, estado="pendiente").update(estado="sustituido")
    marcar_revision(origen)
    marcar_revision(destino)
    bitacora(destino, user, "traslado_entrada", r, motivo=motivo)
    aviso(r, f"traslado:{r.revision}", "cambio", "Confirmamos el cambio de fecha. " + resumen_cliente(r))
    datos_pase(r)
    return destino


@transaction.atomic
def gasto(fecha, user, clave, concepto, valor):
    j = obtener_jornada(fecha)
    g, creado = Gasto.objects.get_or_create(jornada=j, clave=clave, defaults={
        "concepto": concepto, "valor": valor})
    if not creado and (g.valor != valor or g.concepto != concepto):
        raise Conflicto("El gasto ya existe con un dato diferente.")
    if creado:
        marcar_revision(j)
        bitacora(j, user, "gasto", clave=clave, valor=valor)
    return g


@transaction.atomic
def conciliar(fecha, user, incluir, nota, huella_revision=""):
    from .revision import estado_revision
    j = obtener_jornada(fecha)
    estado = estado_revision(j)
    if incluir:
        if estado["conflictos_aplicados"]:
            raise Conflicto("Hay pagos aplicados con discrepancia bancaria; conserva la jornada separada hasta resolverlos.")
        if huella_revision != estado["huella_revision"]:
            raise Conflicto("Los datos revisados cambiaron o falta su huella. Actualiza y revisa nuevamente la jornada.")
    j.conciliada, j.nota_conciliacion = incluir, nota
    j.huella_conciliacion = estado["huella_revision"] if incluir else ""
    j.save(update_fields=["conciliada", "nota_conciliacion", "huella_conciliacion"])
    bitacora(j, user, "conciliar_core", incluir=incluir, nota=nota, huella=j.huella_conciliacion)
