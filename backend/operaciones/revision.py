"""Conciliación financiera vinculada a los registros realmente revisados."""
import hashlib
import json

from financiero.models import Contrato, CostoDirecto, GastoAdicional
from .banco import anotar_discrepancias
from .models import Movimiento
from django.db.models import Prefetch


def prefetch_abonos():
    return Prefetch("abonos__movimiento", queryset=anotar_discrepancias(Movimiento.objects.all()))


def core_por_fechas(fechas):
    data = {f: dict(contratos=[], costos=[], adicionales=[]) for f in fechas}
    if not data:
        return data
    for c in Contrato.objects.filter(fecha_evento__in=data).order_by("pk").values(
        "id","persona_id","persona__nombre","fecha_evento","numero_invitados",
        "valor_final","monto_abonado","estado_contrato","tipo_servicio","paquete_id"
    ):
        data[c["fecha_evento"]]["contratos"].append(c)
    for c in CostoDirecto.objects.filter(contrato__fecha_evento__in=data, eliminado=False).order_by("pk").values(
        "id","contrato_id","contrato__fecha_evento","concepto","valor","fecha"
    ):
        data[c["contrato__fecha_evento"]]["costos"].append(c)
    for g in GastoAdicional.objects.filter(fecha__in=data, eliminado=False).order_by("pk").values(
        "id","fecha","concepto","valor"
    ):
        data[g["fecha"]]["adicionales"].append(g)
    return data


def estado_revision(j, reservas=None, gastos=None, core=None):
    """Derivar vigencia incluso si otro módulo modifica CORE o un extracto."""
    if reservas is None:
        reservas = list(j.reservas.prefetch_related(prefetch_abonos()))
    if gastos is None:
        gastos = list(j.gastos.all())
    if core is None:
        core = core_por_fechas([j.fecha])[j.fecha]
    registro, conflictos = [], []
    for r in sorted(reservas, key=lambda r: r.id):
        pagos = []
        for a in sorted(r.abonos.all(), key=lambda a: a.id):
            m = a.movimiento
            conflicto = bool(m.discrepancia)
            pagos.append([a.id,m.id,m.cuenta,m.referencia,m.fecha,m.valor,m.verificado,conflicto])
            if conflicto:
                conflictos.append(dict(reserva_id=r.id, grupo=r.nombre, movimiento_id=m.id,
                                       cuenta=m.cuenta, referencia=m.referencia, valor=m.valor))
        registro.append([r.id,r.activa,r.cobrables,r.tarifa,pagos])
    # La fecha, relación con CORE, cantidades e importes se firman en conjunto.
    # No se incluyen datos fiscales, hora, mesa o nombres de responsables.
    snapshot = [j.fecha,registro,sorted([g.clave,g.concepto,g.valor] for g in gastos),
                [[{k:v for k,v in c.items() if k!="persona__nombre"} for c in core["contratos"]],
                 core["costos"],core["adicionales"]]]
    huella = hashlib.sha256(json.dumps(snapshot, sort_keys=True, default=str,
                                          separators=(",",":")).encode()).hexdigest()
    vigente = bool(j.conciliada and j.huella_conciliacion == huella and not conflictos)
    if conflictos:
        motivo = "discrepancia_bancaria"
    elif j.conciliada and not j.huella_conciliacion:
        motivo = "revision_anterior_sin_huella"
    elif j.conciliada and not vigente:
        motivo = "datos_cambiaron"
    elif not vigente:
        motivo = "pendiente_revision"
    else:
        motivo = ""
    return dict(huella_revision=huella, conciliada=vigente, motivo_revision=motivo,
                conflictos_aplicados=conflictos)
