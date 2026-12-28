"""Estimación no bloqueante de concurrencia. No representa el aforo físico."""
from collections import defaultdict
from datetime import datetime, time, timedelta

from .models import Reserva


def _intervalos(r):
    fecha = r.jornada.fecha
    inicio = datetime.combine(fecha, r.hora or time.min)
    if r.hora is not None and r.hora_fin is not None:
        fin = datetime.combine(fecha + timedelta(days=r.hora_fin < r.hora), r.hora_fin)
        return (inicio, fin), (inicio, fin)
    # Sin salida conocida solo existe certeza de la coincidencia a la llegada.
    # La posibilidad se considera hasta medianoche; completar horarios permite
    # distinguir turnos y estimar también las salidas del día siguiente.
    fin = datetime.combine(fecha + timedelta(days=1), time.min)
    previsto = (inicio, inicio + timedelta(microseconds=1)) if r.hora is not None else None
    return previsto, (inicio, fin)


def _pico(intervalos, fecha):
    eventos = defaultdict(lambda: [0, 0])
    for r, intervalo in intervalos:
        if intervalo is None:
            continue
        inicio, fin = intervalo
        propio = int(r.jornada.fecha == fecha)
        for instante, signo in ((inicio, 1), (fin, -1)):
            eventos[instante][0] += signo * r.personas
            eventos[instante][1] += signo * propio
    actual = propios = maximo = 0
    momento = None
    # Agrupar salidas y entradas en el mismo instante evita sumar turnos contiguos.
    for instante, (delta, dp) in sorted(eventos.items()):
        actual += delta
        propios += dp
        if propios > 0 and actual > maximo:
            maximo, momento = actual, instante
    return maximo, momento.isoformat(timespec="minutes") if momento else None


def evaluar(fecha, umbral, reservas):
    activos = [r for r in reservas if r.activa]
    planes, posibles = [], []
    for r in activos:
        previsto, posible = _intervalos(r)
        planes.append((r, previsto))
        posibles.append((r, posible))
    pico, momento = _pico(planes, fecha)
    potencial, momento_posible = _pico(posibles, fecha)
    sin_horario = sum(r.hora is None or r.hora_fin is None
                      for r in activos if r.jornada.fecha == fecha)
    estado = "prevista" if pico > umbral else "posible" if potencial > umbral else "normal"
    return dict(umbral=umbral, pico_previsto=pico, pico_posible=potencial,
                momento_previsto=momento, momento_posible=momento_posible,
                grupos_horario_incompleto=sin_horario, estado=estado)


def evaluar_jornada(j, propios=None):
    propios = list(j.reservas.filter(activa=True).select_related("jornada")) if propios is None else propios
    otras = Reserva.objects.filter(activa=True, jornada__fecha__range=(
        j.fecha-timedelta(days=1), j.fecha+timedelta(days=1))).exclude(jornada=j).select_related("jornada")
    return evaluar(j.fecha, j.umbral_alerta, [*propios, *otras])
