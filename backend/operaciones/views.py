from datetime import date
from django.core.exceptions import ObjectDoesNotExist
from django.http import HttpResponse
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError, PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView
from . import serializers as s, services as svc, banco, mensajeria, pases
from .models import Movimiento
from .permisos import AccesoOperaciones, rol
from .selectors import FINANZAS, OPERACION, fila_movimiento, jornada, semana

TODOS = OPERACION | {"puerta", "servicio"}
ADMIN = {"administracion"}


def datos(cls, request):
    input_ = cls(data=request.data)
    input_.is_valid(raise_exception=True)
    return dict(input_.validated_data)


class Operaciones(APIView):
    permission_classes = [AccesoOperaciones]
    roles = TODOS

    def handle_exception(self, exc):
        if isinstance(exc, ObjectDoesNotExist):
            exc = NotFound("No se encontró ese registro.")
        return super().handle_exception(exc)


class Semana(Operaciones):
    def get(self, request):
        try:
            fecha = date.fromisoformat(request.query_params.get("fecha", timezone.localdate().isoformat()))
        except ValueError:
            raise ValidationError("Fecha inválida.") from None
        if not 2000 <= fecha.year <= 2100:
            raise ValidationError("Fecha fuera del calendario.")
        return Response(dict(hoy=timezone.localdate(), dias=semana(fecha, rol(request.user))))


class JornadaView(Operaciones):
    def get(self, request, fecha):
        perfil = rol(request.user)
        if request.query_params.get("previsualizar") == "1":
            if perfil not in FINANZAS:
                raise PermissionDenied()
            from types import SimpleNamespace
            from .models import Jornada
            from .ocupacion import evaluar_jornada
            entrada = s.PrevisualizarOcupacionInput(data=request.query_params)
            entrada.is_valid(raise_exception=True)
            d = entrada.validated_data
            j = Jornada.objects.filter(fecha=fecha).first()
            if not j:
                raise NotFound("Configura primero la jornada.")
            propios = list(j.reservas.filter(activa=True).select_related("jornada"))
            rid = d.get("reserva")
            if rid is not None and not any(r.id == rid for r in propios):
                raise NotFound("Reserva no encontrada en esta jornada.")
            svc.validar_horario(d.get("hora"), d.get("hora_fin"))
            simulado = SimpleNamespace(jornada=j, activa=True, personas=d["personas"],
                                       hora=d.get("hora"), hora_fin=d.get("hora_fin"))
            return Response(evaluar_jornada(j, [r for r in propios if r.id != rid] + [simulado]))
        return Response(jornada(fecha, perfil))

    def put(self, request, fecha):
        if rol(request.user) not in ADMIN:
            raise PermissionDenied()
        svc.configurar(fecha, request.user, **datos(s.JornadaInput, request))
        return Response(jornada(fecha, rol(request.user)))


class CortesJornada(Operaciones):
    roles = FINANZAS

    def get(self,request,fecha):
        from . import cortes
        numero=request.query_params.get("numero")
        if numero is not None:
            if len(numero)>10 or not numero.isascii() or not numero.isdecimal() or not 1 <= int(numero) <= 2147483647:
                raise ValidationError("Número de corte inválido.")
            numero=int(numero)
        return Response(cortes.consultar(fecha,numero))

    def post(self,request,fecha):
        from . import cortes
        if rol(request.user) not in ADMIN:
            raise PermissionDenied()
        corte,nuevo=cortes.registrar(fecha,request.user,**datos(s.CorteInput,request))
        return Response(cortes.ficha(corte,detalle=True),status=201 if nuevo else 200)


class Movimientos(Operaciones):
    roles = FINANZAS
    def get(self, request):
        qs = banco.anotar_discrepancias(Movimiento.objects.filter(aplicacion__isnull=True)).order_by("-fecha", "-id")
        return Response([fila_movimiento(m) for m in qs[:200]])

    def post(self, request):
        m, nuevo = svc.capturar(datos(s.MovimientoInput, request), request.user)
        return Response(fila_movimiento(m), status=201 if nuevo else 200)


class Verificar(Operaciones):
    roles = FINANZAS
    def post(self, request, mid):
        if request.data.get("aceptado") is not True:
            raise ValidationError("Confirma que el ingreso consta en la cuenta receptora.")
        return Response(fila_movimiento(svc.verificar(mid, request.user)))


class Accion(Operaciones):
    permisos = {
        "confirmar": FINANZAS, "abonar": FINANZAS, "editar": FINANZAS,
        "cerrar": ADMIN | {"servicio"}, "mesas": ADMIN | {"servicio"},
        "entrada": ADMIN | {"puerta"}, "corregir": ADMIN | {"puerta"},
        "cancelar": ADMIN, "trasladar": ADMIN, "gasto": ADMIN, "conciliar": ADMIN,
    }

    def post(self, request, fecha, accion, rid=None, item=None):
        if rol(request.user) not in self.permisos.get(accion, set()):
            raise PermissionDenied()
        grupo_acciones = {"abonar", "editar", "mesas", "entrada", "corregir", "cancelar", "trasladar"}
        if (accion in grupo_acciones) != (rid is not None) or ((accion in {"corregir"}) != (item is not None)):
            raise NotFound()
        u = request.user
        if accion == "confirmar":
            d = datos(s.ConfirmarInput, request)
            mid, autorizacion, cocina = d.pop("movimiento"), d.pop("autorizacion"), d.pop("cocina")
            return Response(svc.aplicar(fecha, mid, u, grupo=d,
                                        autorizacion=autorizacion, cocina=cocina))
        if accion == "abonar":
            return Response(svc.aplicar(fecha, datos(s.AbonoInput, request)["movimiento"], u, rid=rid))
        if accion == "editar":
            d = datos(s.EdicionInput, request)
            svc.editar(fecha, rid, u, d.pop("revision"), d, cocina=d.pop("cocina"))
        elif accion == "cerrar":
            svc.cerrar(fecha, u)
        elif accion == "mesas":
            svc.mesas(fecha, rid, u, **datos(s.MesaInput, request))
        elif accion == "entrada":
            return Response({"resultado": svc.entrada(fecha, rid, u, **datos(s.EntradaInput, request))})
        elif accion == "corregir":
            svc.corregir(fecha, rid, item, u, **datos(s.MotivoInput, request))
        elif accion == "cancelar":
            svc.cancelar(fecha, rid, u, **datos(s.MotivoInput, request))
        elif accion == "trasladar":
            destino = svc.trasladar(fecha, rid, u, **datos(s.TrasladoInput, request))
            from .ocupacion import evaluar_jornada
            return Response({"resultado": "traslado", "ocupacion": evaluar_jornada(destino), "fecha_destino": destino.fecha})
        elif accion == "gasto":
            svc.gasto(fecha, u, **datos(s.GastoInput, request))
        elif accion == "conciliar":
            svc.conciliar(fecha, u, **datos(s.ConciliarInput, request))
        return Response(jornada(fecha, rol(u)))


class Extractos(Operaciones):
    roles = FINANZAS
    def get(self, request):
        cuenta = request.query_params.get("cuenta")
        if cuenta and cuenta not in s.BANCOS:
            raise ValidationError("Cuenta inválida.")
        return Response(banco.listado(cuenta))

    def post(self, request):
        d = datos(s.ExtractoInput, request)
        return Response(banco.importar(d["cuenta"], d["creditos"], request.user), status=201)


class CapturarCredito(Operaciones):
    roles = FINANZAS
    def post(self, request, cid):
        m, nuevo = banco.capturar_credito(cid, datos(s.CapturarCreditoInput, request), request.user)
        return Response(fila_movimiento(m), status=201 if nuevo else 200)


class CorregirComprobante(Operaciones):
    roles = FINANZAS
    def post(self, request, mid):
        m = banco.corregir_comprobante(mid, datos(s.CorregirMovimientoInput, request), request.user)
        return Response(fila_movimiento(m))

class Mensajes(Operaciones):
    roles = OPERACION

    def get(self, request):
        return Response(mensajeria.bandeja(rol(request.user)))


class PrepararRecordatorio(Operaciones):
    roles = FINANZAS

    def post(self, request):
        d = datos(s.PrepararRecordatorioInput,request)
        return Response(mensajeria.preparar_recordatorio(d["reserva"],request.user,rol(request.user),d["firma"]),status=201)


class RegistrarEnvio(Operaciones):
    roles = OPERACION

    def post(self, request, aid):
        d = datos(s.RegistrarEnvioInput,request)
        return Response(mensajeria.registrar_envio(aid,request.user,rol(request.user),d["firma"],d["confirmado"]))


class PaseImagen(Operaciones):
    roles = OPERACION
    def get(self, request, pid):
        p = pases.obtener_imagen(pid)
        response = HttpResponse(pases.renderizar_png(p), content_type="image/png")
        response["Cache-Control"] = "private, no-store"
        response["Content-Disposition"] = f'attachment; filename="RFM-Pase-{p.codigo}-v{p.version}.png"'
        return response


class ValidarPase(Operaciones):
    roles = ADMIN | {"puerta"}
    def post(self, request):
        d = datos(s.ValidarPaseInput,request)
        return Response(pases.consultar(d["codigo"]))


class EntradaPase(Operaciones):
    roles = ADMIN | {"puerta"}
    def post(self, request):
        from .models import PaseDigital
        d = datos(s.EntradaPaseInput, request)
        codigo = pases.normalizar(d.pop("codigo"))
        p = PaseDigital.objects.select_related("reserva__jornada").filter(codigo=codigo).first()
        if not p:
            raise NotFound("Pase no encontrado.")
        result = svc.entrada(p.reserva.jornada.fecha, p.reserva_id,request.user,
                             pase_id=p.id,**d)
        return Response({"resultado":result,"pase":pases.consultar(codigo)})
