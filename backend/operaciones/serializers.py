from django.utils import timezone
from rest_framework import serializers as s
from negocio.models import Persona
from negocio.validators import normalizar_telefono
from django.core.exceptions import ValidationError as ModelValidationError


class TelefonoContacto(s.CharField):
    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        if not value:
            return ""
        try:
            return normalizar_telefono(value)
        except ModelValidationError as exc:
            raise s.ValidationError(exc.messages) from exc


EDICIONES = ["Institucional", "Navideña", "Día de la Madre", "San Valentín", "Corporativa", "Especial"]
BANCOS = ["Pichincha", "Guayaquil", "Pacífico", "Produbanco", "Austro", "Efectivo"]


class JornadaInput(s.Serializer):
    umbral_alerta = s.IntegerField(min_value=1, max_value=32767, default=250)
    edicion = s.ChoiceField(choices=EDICIONES)


class PrevisualizarOcupacionInput(s.Serializer):
    personas = s.IntegerField(min_value=1, max_value=32767)
    hora = s.TimeField(required=False, allow_null=True)
    hora_fin = s.TimeField(required=False, allow_null=True)
    reserva = s.IntegerField(required=False, min_value=1)


class MovimientoInput(s.Serializer):
    cuenta = s.ChoiceField(choices=BANCOS)
    referencia = s.CharField(max_length=100)
    fecha = s.DateField()
    pagador = s.CharField(max_length=100)
    valor = s.IntegerField(min_value=1, max_value=100000000)
    jornada_sugerida = s.DateField(required=False, allow_null=True)
    def validate_fecha(self, value):
        if value > timezone.localdate():
            raise s.ValidationError("La fecha del movimiento no puede ser futura.")
        return value


class GrupoInput(s.Serializer):
    grupo = s.CharField(max_length=100, allow_blank=True)
    responsable = s.CharField(max_length=100)
    contacto = s.PrimaryKeyRelatedField(queryset=Persona.objects.all(), required=False, allow_null=True)
    telefono_contacto = TelefonoContacto(max_length=30, required=False, allow_blank=True)
    hora = s.TimeField(required=False, allow_null=True)
    hora_fin = s.TimeField(required=False, allow_null=True)
    menu = s.CharField(max_length=100)
    personas = s.IntegerField(min_value=1, max_value=32767)
    tarifa = s.IntegerField(min_value=1, max_value=1000000)


class ConfirmarInput(GrupoInput):
    movimiento = s.IntegerField(min_value=1)
    autorizacion = s.BooleanField(default=False)
    cocina = s.BooleanField(default=False)


class AbonoInput(s.Serializer):
    movimiento = s.IntegerField(min_value=1)


class EdicionInput(s.Serializer):
    revision = s.IntegerField(min_value=1)
    grupo = s.CharField(max_length=100, allow_blank=True, required=False)
    responsable = s.CharField(max_length=100, required=False)
    contacto = s.PrimaryKeyRelatedField(queryset=Persona.objects.all(), required=False, allow_null=True)
    telefono_contacto = TelefonoContacto(max_length=30, required=False, allow_blank=True)
    hora = s.TimeField(required=False, allow_null=True)
    hora_fin = s.TimeField(required=False, allow_null=True)
    personas = s.IntegerField(min_value=1, max_value=32767, required=False)
    cocina = s.BooleanField(default=False)
    identificacion = s.RegexField(r"^(?:[0-9]{10}|[0-9]{13})$", allow_blank=True, required=False)
    nombres_factura = s.CharField(max_length=150, allow_blank=True, required=False)
    direccion_factura = s.CharField(max_length=200, allow_blank=True, required=False)
    telefono_factura = s.CharField(max_length=30, allow_blank=True, required=False)
    correo_factura = s.EmailField(allow_blank=True, required=False)


class MesaInput(s.Serializer):
    mesa = s.CharField(max_length=60, allow_blank=True)


class EntradaInput(s.Serializer):
    intento = s.UUIDField()
    cantidad = s.IntegerField(min_value=1, max_value=32767)


class MotivoInput(s.Serializer):
    motivo = s.CharField(max_length=200)


class TrasladoInput(MotivoInput):
    nueva = s.DateField()


class GastoInput(s.Serializer):
    clave = s.CharField(max_length=80)
    concepto = s.CharField(max_length=120)
    valor = s.IntegerField(min_value=1, max_value=100000000)


class ConciliarInput(s.Serializer):
    incluir = s.BooleanField()
    huella_revision = s.RegexField(r"^[a-f0-9]{64}$", required=False, allow_blank=True)
    nota = s.CharField(min_length=8, max_length=400)


class CorteInput(s.Serializer):
    huella = s.RegexField(r"^[a-f0-9]{64}$")
    nota = s.CharField(min_length=8, max_length=400)
    confirmado = s.BooleanField()


class CreditoInput(s.Serializer):
    referencia = s.CharField(max_length=100)
    fecha = s.DateField()
    valor = s.IntegerField(min_value=1, max_value=100000000)
    pagador = s.CharField(max_length=100, allow_blank=True, default="")

    def validate_fecha(self, value):
        if value > timezone.localdate():
            raise s.ValidationError("El extracto no puede contener ingresos futuros.")
        return value


class ExtractoInput(s.Serializer):
    cuenta = s.ChoiceField(choices=[b for b in BANCOS if b != "Efectivo"])
    creditos = CreditoInput(many=True, min_length=1, max_length=300)
    confirmado = s.BooleanField()

    def validate_confirmado(self, value):
        if not value:
            raise s.ValidationError("Confirma que el archivo viene de tu cuenta receptora y que las filas son créditos.")
        return value


class CapturarCreditoInput(s.Serializer):
    pagador = s.CharField(max_length=100)
    jornada_sugerida = s.DateField(required=False, allow_null=True)


class CorregirMovimientoInput(MovimientoInput):
    motivo = s.CharField(min_length=8, max_length=200)

class PrepararRecordatorioInput(s.Serializer):
    reserva = s.IntegerField(min_value=1)
    firma = s.RegexField(r"^[a-f0-9]{64}$")


class RegistrarEnvioInput(s.Serializer):
    firma = s.RegexField(r"^[a-f0-9]{64}$")
    confirmado = s.BooleanField()

class ValidarPaseInput(s.Serializer):
    codigo = s.CharField(max_length=50)


class EntradaPaseInput(EntradaInput):
    codigo = s.CharField(max_length=50)
