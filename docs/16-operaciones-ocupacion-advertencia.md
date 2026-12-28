# Concurrencia de grupos: rectificación de la regla de capacidad

Decisión de Dirección, 28/12/2026: **250 personas simultáneas** como referencia
inicial configurable, sin rechazar una reserva por su volumen ni por el total
del día. No se ha establecido aquí el aforo físico autorizado del local.

- Administración puede cambiar la referencia en cada jornada; los registros
  previos conservan el antiguo valor en `aforo_anterior`, sin efecto operativo.
- Las confirmaciones, aumentos y reprogramaciones no se bloquean por la
  referencia. Continúan los controles de pago verificado, fecha, cocina y
  recepción (no admitir más de los asistentes confirmados).
- Una reserva puede indicar llegada y salida previstas. Si salida es anterior
  a llegada, corresponde al día siguiente. Turnos contiguos no se cuentan
  doble. Se analizan coincidencias con jornadas vecinas.
- Sin salida, la estimación conservadora solo considera la posible coincidencia
  hasta medianoche de la fecha operativa; una llegada registrada también cuenta
  en su instante de inicio. Sin llegada, se considera posible todo el día.
  Para estimar una salida después de medianoche debe registrarse expresamente.
  No se infiere una duración real ni se presenta el cálculo como ocupación real.
- Se distingue coincidencia prevista superior al umbral de posible coincidencia
  por información incompleta. Al confirmar o editar hay previsualización de
  lectura; después, advertencia visible en resumen y calendario. La referencia
  nunca es un motivo automático para rechazar.
- Los comprobantes históricamente pendientes por `sin_cupo` no se aplican ni
  modifican por la migración. Conservan su estado para revisión administrativa.
- El cálculo cuenta personas previstas, no cubiertos comprometidos ni entradas
  acumuladas. No libera los cubiertos del cierre de cocina.

La migración 0007 añade la referencia inicial y la salida prevista, conserva el
valor anterior como dato histórico y no cambia importes, aplicaciones, fichas,
pases ni registros de ingresos. Despliegue únicamente al entorno de ensayo, no
al entorno real de CORE.

## Casos de aceptación

- 150 + 100 al mismo tiempo: 250, sin advertencia; +1: 251, advertencia,
  los tres pagos aplicados.
- 200 de 10:00–12:00 y 200 de 12:00–14:00: 400 en el día, pico 200, sin alerta.
- 160 y 120 con salidas sin indicar: pico posible 280, advertencia posible,
  no requisito de confirmación adicional.
- 200 de 23:00–02:00 y 80 de 00:30–01:30 en la jornada siguiente: 280.
- Aumentar, trasladar y confirmar concurrentemente por encima de la referencia:
  operaciones permitidas; persistencia y alerta correctas.
- La previsualización no genera reserva, aplicación, pase ni movimiento.
