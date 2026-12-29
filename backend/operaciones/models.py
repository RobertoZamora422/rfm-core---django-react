"""Registros operativos de jornadas compartidas. Los importes usan enteros en centavos."""
import uuid
from django.conf import settings
from django.db import models as m


class Jornada(m.Model):
    fecha = m.DateField(unique=True)
    # Valor histórico de la regla retirada; no interviene en ninguna decisión.
    aforo_anterior = m.PositiveSmallIntegerField(null=True, blank=True, editable=False)
    umbral_alerta = m.PositiveSmallIntegerField(default=250)
    edicion = m.CharField(max_length=32, default="Institucional")
    cierre = m.JSONField(null=True, blank=True)
    conciliada = m.BooleanField(default=False)
    nota_conciliacion = m.TextField(blank=True)
    huella_conciliacion = m.CharField(max_length=64, blank=True, default="")
    class Meta:
        constraints = [
            m.CheckConstraint(condition=m.Q(umbral_alerta__gte=1), name="op_umbral_alerta_valido"),
        ]


class Reserva(m.Model):
    jornada = m.ForeignKey(Jornada, on_delete=m.PROTECT, related_name="reservas")
    codigo = m.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    grupo = m.CharField(max_length=100, blank=True)
    contacto = m.ForeignKey("negocio.Persona", on_delete=m.PROTECT, null=True, blank=True)
    responsable = m.CharField(max_length=100)
    hora = m.TimeField(null=True, blank=True)
    hora_fin = m.TimeField(null=True, blank=True)
    menu = m.CharField(max_length=100)
    mesa = m.CharField(max_length=60, blank=True)
    personas = m.PositiveSmallIntegerField()
    cobrables = m.PositiveSmallIntegerField()
    puestos = m.PositiveSmallIntegerField()
    tarifa = m.PositiveIntegerField()
    activa = m.BooleanField(default=True)
    version = m.PositiveIntegerField(default=1)  # versión de pase
    revision = m.PositiveIntegerField(default=1) # control de cambios
    identificacion = m.CharField(max_length=13, blank=True)
    nombres_factura = m.CharField(max_length=150, blank=True)
    direccion_factura = m.CharField(max_length=200, blank=True)
    telefono_factura = m.CharField(max_length=30, blank=True)
    correo_factura = m.EmailField(blank=True)
    class Meta:
        indexes = [m.Index(fields=["jornada", "activa"])]
        constraints = [
            m.CheckConstraint(condition=m.Q(personas__gte=1,
                 cobrables__gte=m.F("personas"),
                 puestos__gte=m.F("cobrables"), tarifa__gt=0), name="op_grupo_valido"),
            m.CheckConstraint(condition=m.Q(hora_fin__isnull=True) | (m.Q(hora__isnull=False) & ~m.Q(hora=m.F("hora_fin"))), name="op_horas_distintas"),
        ]

    @property
    def nombre(self):
        return self.grupo or f"Grupo de {self.responsable}"

    @property
    def total(self):
        return self.cobrables * self.tarifa

    @property
    def faltantes(self):
        etiquetas = {"grupo": "nombre del grupo", "hora": "hora de llegada",
                    "identificacion": "cédula o RUC", "nombres_factura": "nombres o razón social",
                    "direccion_factura": "dirección", "telefono_factura": "teléfono",
                    "correo_factura": "correo electrónico"}
        return [texto for campo, texto in etiquetas.items() if not getattr(self, campo)]


class Movimiento(m.Model):
    cuenta = m.CharField(max_length=24)  # alias interno de la cuenta receptora
    referencia = m.CharField(max_length=100)
    fecha = m.DateField()
    pagador = m.CharField(max_length=100)
    valor = m.PositiveBigIntegerField()
    jornada_sugerida = m.DateField(null=True, blank=True, db_index=True)
    reserva_sugerida = m.ForeignKey(Reserva, on_delete=m.PROTECT, null=True, blank=True)
    registrado_por = m.ForeignKey(settings.AUTH_USER_MODEL, on_delete=m.PROTECT, related_name="movimientos_registrados")
    registrado_en = m.DateTimeField(auto_now_add=True)
    verificado = m.BooleanField(default=False)
    verificado_por = m.ForeignKey(settings.AUTH_USER_MODEL, on_delete=m.PROTECT, null=True, related_name="movimientos_verificados")
    verificado_en = m.DateTimeField(null=True)
    observacion = m.CharField(max_length=200, blank=True)
    evidencia_banco = m.OneToOneField("CreditoBancario", on_delete=m.PROTECT, null=True,
                                       blank=True, related_name="comprobante")
    class Meta:
        constraints = [
            m.UniqueConstraint(fields=["cuenta", "referencia"], name="op_movimiento_unico"),
            m.CheckConstraint(condition=m.Q(valor__gt=0), name="op_valor_positivo"),
        ]


class Aplicacion(m.Model):
    movimiento = m.OneToOneField(Movimiento, on_delete=m.PROTECT, related_name="aplicacion")
    reserva = m.ForeignKey(Reserva, on_delete=m.PROTECT, related_name="abonos")
    aplicado_en = m.DateTimeField(auto_now_add=True)


class Aviso(m.Model):
    reserva = m.ForeignKey(Reserva, on_delete=m.PROTECT, related_name="avisos")
    clave = m.CharField(max_length=100, unique=True)
    tipo = m.CharField(max_length=32)
    estado = m.CharField(max_length=16, default="pendiente")
    texto = m.TextField()
    creado_en = m.DateTimeField(auto_now_add=True)
    resuelto_en = m.DateTimeField(null=True)
    resuelto_por = m.ForeignKey(settings.AUTH_USER_MODEL, on_delete=m.PROTECT, null=True)
    class Meta:
        indexes = [m.Index(fields=["reserva", "estado"])]


class Registro(m.Model):
    jornada = m.ForeignKey(Jornada, on_delete=m.PROTECT)
    reserva = m.ForeignKey(Reserva, on_delete=m.PROTECT, null=True)
    operador = m.ForeignKey(settings.AUTH_USER_MODEL, on_delete=m.PROTECT)
    accion = m.CharField(max_length=80)
    detalle = m.JSONField(default=dict)
    instante = m.DateTimeField(auto_now_add=True)


class Ingreso(m.Model):
    reserva = m.ForeignKey(Reserva, on_delete=m.PROTECT, related_name="ingresos")
    intento = m.UUIDField(unique=True)
    cantidad = m.PositiveSmallIntegerField()
    operador = m.ForeignKey(settings.AUTH_USER_MODEL, on_delete=m.PROTECT)
    instante = m.DateTimeField(auto_now_add=True)
    corregido = m.BooleanField(default=False)
    class Meta:
        constraints = [m.CheckConstraint(condition=m.Q(cantidad__gt=0), name="op_entrada_positiva")]


class Gasto(m.Model):
    jornada = m.ForeignKey(Jornada, on_delete=m.PROTECT, related_name="gastos")
    clave = m.CharField(max_length=80)
    concepto = m.CharField(max_length=120)
    valor = m.PositiveBigIntegerField()
    class Meta:
        constraints = [
            m.UniqueConstraint(fields=["jornada", "clave"], name="op_gasto_unico"),
            m.CheckConstraint(condition=m.Q(valor__gt=0), name="op_gasto_positivo"),
        ]


class CuentaConciliacion(m.Model):
    """Serializa las escrituras del extracto y comprobantes de una cuenta."""
    alias = m.CharField(max_length=24, unique=True)


class LoteBancario(m.Model):
    cuenta = m.CharField(max_length=24)
    huella = m.CharField(max_length=64, unique=True)
    filas = m.PositiveIntegerField()
    operador = m.ForeignKey(settings.AUTH_USER_MODEL, on_delete=m.PROTECT)
    importado_en = m.DateTimeField(auto_now_add=True)


class CreditoBancario(m.Model):
    """Crédito procedente de un extracto de la cuenta, no de la captura de WhatsApp."""
    lote = m.ForeignKey(LoteBancario, on_delete=m.PROTECT, related_name="creditos")
    cuenta = m.CharField(max_length=24)
    referencia = m.CharField(max_length=100)
    fecha = m.DateField()
    valor = m.PositiveBigIntegerField()
    pagador = m.CharField(max_length=100, blank=True)

    class Meta:
        constraints = [
            m.UniqueConstraint(fields=["cuenta", "referencia"], name="op_credito_banco_unico"),
            m.CheckConstraint(condition=m.Q(valor__gt=0), name="op_credito_banco_positivo"),
        ]
        indexes = [m.Index(fields=["cuenta", "fecha"])]


class CorreccionComprobante(m.Model):
    movimiento = m.ForeignKey(Movimiento, on_delete=m.PROTECT, related_name="correcciones")
    anterior = m.JSONField()
    nuevo = m.JSONField()
    motivo = m.CharField(max_length=200)
    operador = m.ForeignKey(settings.AUTH_USER_MODEL, on_delete=m.PROTECT)
    instante = m.DateTimeField(auto_now_add=True)


def codigo_pase():
    """Código aleatorio legible, sin números de identificación ni datos del cliente."""
    import secrets
    return "".join(secrets.choice("23456789ABCDEFGHJKLMNPQRSTUVWXYZ") for _ in range(12))


class PaseDigital(m.Model):
    """Una emisión inmutable. Su vigencia depende del estado/version de Reserva."""
    reserva = m.ForeignKey(Reserva, on_delete=m.PROTECT, related_name="pases")
    version = m.PositiveIntegerField()
    codigo = m.CharField(max_length=12, unique=True, default=codigo_pase, editable=False)
    grupo = m.CharField(max_length=100)
    fecha = m.DateField()
    hora = m.TimeField()
    personas = m.PositiveSmallIntegerField()
    edicion = m.CharField(max_length=32)
    emitido_en = m.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            m.UniqueConstraint(fields=["reserva", "version"], name="op_pase_version_unica"),
            m.CheckConstraint(condition=m.Q(personas__gte=1, personas__lte=450), name="op_pase_personas_validas"),
        ]


class MetaEnsayoSesion(m.Model):
    """Bloqueo transaccional del laboratorio; no se vincula a clientes."""
    alcance = m.CharField(max_length=64, primary_key=True)


class MetaEnsayoEvento(m.Model):
    """Solo huellas y estados. Nunca guarda el contenido de consultas."""
    alcance = m.CharField(max_length=64)
    destinatario = m.CharField(max_length=64)
    mensaje = m.CharField(max_length=64)
    estado = m.CharField(max_length=16)
    ocurrido_en = m.DateTimeField()
    registrado_en = m.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [m.UniqueConstraint(fields=["alcance", "mensaje", "estado"], name="meta_ensayo_evento_unico")]
        indexes = [m.Index(fields=["alcance", "destinatario", "estado", "ocurrido_en"])]


class MetaEnsayoEnvio(m.Model):
    intento = m.UUIDField(primary_key=True, editable=False)
    alcance = m.CharField(max_length=64)
    destinatario = m.CharField(max_length=64)
    tipo = m.CharField(max_length=16)
    estado = m.CharField(max_length=16, default="procesando")
    mensaje = m.CharField(max_length=64, blank=True)
    operador = m.ForeignKey(settings.AUTH_USER_MODEL, on_delete=m.PROTECT)
    creado_en = m.DateTimeField(auto_now_add=True)
    resuelto_en = m.DateTimeField(null=True)

    class Meta:
        indexes = [m.Index(fields=["alcance", "creado_en"])]


class CorteJornada(m.Model):
    """Registro financiero de solo anexado por la API; no liquida ni congela caja."""
    jornada = m.ForeignKey(Jornada, on_delete=m.PROTECT, related_name="cortes_financieros")
    numero = m.PositiveIntegerField()
    huella = m.CharField(max_length=64)
    datos = m.JSONField()
    nota = m.CharField(max_length=400)
    operador = m.ForeignKey(settings.AUTH_USER_MODEL, on_delete=m.PROTECT)
    creado_en = m.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-numero"]
        constraints = [
            m.UniqueConstraint(fields=["jornada","numero"], name="op_corte_jornada_numero_unico"),
            m.CheckConstraint(condition=m.Q(numero__gte=1), name="op_corte_numero_positivo"),
        ]
