"""Conciliación por créditos importados. Un comprobante OCR nunca prueba el ingreso."""
import hashlib
import json

from django.db import transaction
from django.db.models import Exists, OuterRef
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from .models import CuentaConciliacion, CreditoBancario, LoteBancario, Movimiento, Aplicacion


def normalizar_referencia(valor):
    clave = "".join(valor.split()).upper()
    if not clave or len(clave) > 100:
        raise ValidationError("Referencia bancaria inválida.")
    return clave


def bloquear_cuenta(cuenta):
    """Mantener el orden cuenta -> movimiento -> evidencia durante las escrituras."""
    CuentaConciliacion.objects.get_or_create(alias=cuenta)
    return CuentaConciliacion.objects.select_for_update().get(alias=cuenta)


def coincide(mov, credito):
    return (mov.cuenta == credito.cuenta and mov.referencia == credito.referencia
            and mov.fecha == credito.fecha and mov.valor == credito.valor)


def anotar_discrepancias(qs):
    creditos = CreditoBancario.objects.filter(cuenta=OuterRef("cuenta"), referencia=OuterRef("referencia"))
    return qs.annotate(discrepancia=Exists(creditos.exclude(fecha=OuterRef("fecha"), valor=OuterRef("valor"))))


def credito_discrepante(mov):
    return CreditoBancario.objects.filter(cuenta=mov.cuenta, referencia=mov.referencia).exclude(
        fecha=mov.fecha, valor=mov.valor).first()


def vincular(mov, credito, usuario):
    """Requiere el bloqueo de la cuenta y el movimiento. No aplica ningún abono."""
    if not coincide(mov, credito):
        return False
    if mov.evidencia_banco_id == credito.id:
        return False
    if mov.evidencia_banco_id:
        from .services import Conflicto
        raise Conflicto("El movimiento ya tiene otra evidencia bancaria.")
    mov.evidencia_banco = credito
    campos = ["evidencia_banco"]
    if not mov.verificado:
        mov.verificado = True
        mov.verificado_por = usuario
        mov.verificado_en = timezone.now()
        campos += ["verificado", "verificado_por", "verificado_en"]
    mov.save(update_fields=campos)
    return True


def conciliar_movimiento(mov, usuario):
    credito = CreditoBancario.objects.filter(cuenta=mov.cuenta, referencia=mov.referencia).first()
    return vincular(mov, credito, usuario) if credito else False


@transaction.atomic
def importar(cuenta, creditos, usuario):
    """El mismo crédito no puede duplicarse aunque aparezca en varios extractos."""
    from .services import Conflicto
    bloquear_cuenta(cuenta)
    unicos = {}
    for fila in creditos:
        clave = normalizar_referencia(fila["referencia"])
        item = {**fila, "referencia": clave}
        previa = unicos.get(clave)
        if previa and (previa["valor"], previa["fecha"]) != (item["valor"], item["fecha"]):
            raise Conflicto(f"Referencia {clave} repetida con fechas o valores distintos en el archivo.")
        unicos.setdefault(clave, item)
    orden = sorted(unicos.values(), key=lambda x: x["referencia"])
    canon = json.dumps([cuenta, orden], sort_keys=True, default=str, ensure_ascii=False)
    huella = hashlib.sha256(canon.encode("utf-8")).hexdigest()
    lote, creado = LoteBancario.objects.get_or_create(huella=huella, defaults={
        "cuenta": cuenta, "filas": len(orden), "operador": usuario})
    nuevos = vinculados = conflictos = sin_comprobante = 0
    for fila in orden:
        c, nuevo = CreditoBancario.objects.get_or_create(
            cuenta=cuenta, referencia=fila["referencia"], defaults={
                "fecha": fila["fecha"], "valor": fila["valor"],
                "pagador": fila.get("pagador", ""), "lote": lote})
        if c.valor != fila["valor"] or c.fecha != fila["fecha"]:
            raise Conflicto(f"La referencia {c.referencia} ya consta en otro extracto con datos diferentes. No se importó ninguna fila.")
        nuevos += int(nuevo)
        m = Movimiento.objects.select_for_update().filter(cuenta=cuenta, referencia=c.referencia).first()
        if not m:
            sin_comprobante += 1
        elif coincide(m, c):
            vinculados += int(vincular(m, c, usuario))
        else:
            conflictos += 1
    return {"lote": lote.id, "repetido": not creado, "nuevos": nuevos,
            "repetidos": len(creditos)-nuevos, "vinculados": vinculados,
            "conflictos": conflictos, "sin_comprobante": sin_comprobante}


def listado(cuenta=None):
    qs = CreditoBancario.objects.order_by("-fecha", "-id")
    if cuenta:
        qs = qs.filter(cuenta=cuenta)
    creditos = list(qs[:200])
    claves = {(c.cuenta, c.referencia) for c in creditos}
    movimientos = {(m.cuenta, m.referencia): m for m in Movimiento.objects.filter(
        cuenta__in={c for c, _ in claves}, referencia__in={r for _, r in claves})}
    filas = []
    for c in creditos:
        m = movimientos.get((c.cuenta, c.referencia))
        estado = ("sin_comprobante" if not m else "conciliado" if m.evidencia_banco_id == c.id
                  else "conflicto" if not coincide(m, c) else "pendiente")
        filas.append(dict(id=c.id, cuenta=c.cuenta, referencia=c.referencia,
                          valor=c.valor, fecha=c.fecha, pagador=c.pagador, estado=estado,
                          movimiento=m.id if m else None))
    return filas


@transaction.atomic
def capturar_credito(cid, datos, usuario):
    from .services import capturar
    credito = CreditoBancario.objects.get(pk=cid)
    bloquear_cuenta(credito.cuenta)
    return capturar({"cuenta": credito.cuenta, "referencia": credito.referencia,
        "fecha": credito.fecha, "valor": credito.valor, **datos}, usuario)


@transaction.atomic
def corregir_comprobante(mid, datos, usuario):
    from .models import CorreccionComprobante
    from .services import Conflicto
    m = Movimiento.objects.get(pk=mid)
    anterior_cuenta = m.cuenta
    nueva_cuenta = datos["cuenta"]
    for cuenta in sorted({anterior_cuenta, nueva_cuenta}):
        bloquear_cuenta(cuenta)
    m = Movimiento.objects.select_for_update().get(pk=mid)
    if m.cuenta != anterior_cuenta:
        raise Conflicto("El comprobante cambió. Actualiza la lista.")
    if Aplicacion.objects.filter(movimiento=m).exists():
        raise Conflicto("Un pago aplicado no se modifica por esta vía. Requiere revisión administrativa.")
    clave = normalizar_referencia(datos["referencia"])
    disputado = credito_discrepante(m) if m.verificado else None
    if m.verificado and not (usuario.is_staff and disputado
            and nueva_cuenta == m.cuenta and clave == m.referencia
            and datos["fecha"] == disputado.fecha and datos["valor"] == disputado.valor):
        raise Conflicto("Un pago verificado solo se corrige por administración contra el extracto contradictorio exacto, antes de aplicarlo.")
    if Movimiento.objects.exclude(pk=m.pk).filter(cuenta=nueva_cuenta, referencia=clave).exists():
        raise Conflicto("Ya existe otro comprobante con esa cuenta y referencia.")
    columnas = ("cuenta", "referencia", "fecha", "valor", "pagador", "jornada_sugerida")
    def estado():
        return {k: getattr(m, k).isoformat() if hasattr(getattr(m, k), "isoformat")
                else getattr(m, k) for k in columnas}
    anterior = estado()
    if disputado:
        anterior.update(verificado=m.verificado, verificado_por=m.verificado_por_id,
                        verificado_en=m.verificado_en.isoformat() if m.verificado_en else None)
        m.verificado, m.verificado_por, m.verificado_en = False, None, None
        m.evidencia_banco = None
        m.observacion = ""
    for k in columnas:
        if k in datos:
            setattr(m, k, clave if k == "referencia" else datos[k])
    campos = list(columnas)
    if disputado:
        campos += ["verificado","verificado_por","verificado_en","evidencia_banco","observacion"]
    m.save(update_fields=campos)
    conciliar_movimiento(m, usuario)
    nuevo = estado()
    if disputado:
        nuevo.update(verificado=m.verificado, verificado_por=m.verificado_por_id,
                     verificado_en=m.verificado_en.isoformat() if m.verificado_en else None)
    if anterior != nuevo:
        CorreccionComprobante.objects.create(movimiento=m, anterior=anterior,
            nuevo=nuevo, motivo=datos["motivo"], operador=usuario)
    return m
