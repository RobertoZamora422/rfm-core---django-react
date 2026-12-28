# RFM Operaciones — integración independiente (etapa 6)

## Alcance y separación

Esta rama integra jornadas compartidas dentro de CORE mediante una app Django
`operaciones`, tablas nuevas en PostgreSQL y la ruta privada `/operaciones`.
Se reutilizan autenticación, personas, navegación, indicadores y reportes.
Los clientes con reservas confirmadas (incluidas las posteriormente canceladas)
aparecen en el repositorio de personas. Una jornada representa una fecha
operativa, un umbral de advertencia por concurrencia (inicialmente 250; no un aforo máximo) y una edición. No se crean cotizaciones ni
contratos por cada grupo de una cena compartida.

No publicar, ejecutar migraciones ni conectar cuentas, WhatsApp o datos reales en
producción desde esta rama. Mantener su base de datos y variables independientes.
La aplicación no requiere OpenAI, un proveedor de OCR, WhatsApp API ni un plan
de infraestructura de pago para el funcionamiento implementado.

## Operación

- Atención y caja registran comprobantes con alias del banco y referencia. Caja
  verifica el ingreso; atención confirma una reserva sobre un movimiento
  verificado. El primer abono aceptado basta salvo las reglas especiales de reservas del mismo día.
- Fecha, horario previsto, advertencia de concurrencia, cierre de cocina, edición, menú, responsables, cantidad, saldos,
  datos pendientes, mensajes y pases versionados se administran por jornada.
- Las reservas del propio día exigen autorización administrativa, cocina y pago
  completo. Los saldos pendientes no liberan reservas. El cierre protege la
  cantidad cobrable. Los cambios y traslados se auditan.
- Cocina/servicio consulta la jornada y puerta registra ingresos sin acceso a
  importes ni datos de facturación. Los accesos se controlan en el servidor.
- CORE muestra información operativa y consolidación financiera por separado.
  Administración debe revisar cada jornada antes de incluirla en el consolidado
  para evitar duplicar ingresos ya registrados como contratos. Los cambios
  relevantes reinician la conciliación.
- Los mensajes quedan preparados y se pueden copiar; el envío y su confirmación
  son manuales por ahora. La emisión de imagen del pase, OCR, conciliación
  bancaria automática, avisos automáticos en WhatsApp y asistente inteligente
  quedan como integraciones posteriores. El arte de los pases deberá usar
  identidad y material auténticos aprobados del Rancho.

## Ensayo aislado

Clonar la rama en otro directorio, crear un entorno virtual e instalar
`backend/requirements.txt`. Usar los valores de los archivos de ejemplo del
repositorio y una base nueva de PostgreSQL exclusiva de ensayo, nunca las
variables ni la conexión de producción. Ejecutar en `backend/`:

```sh
python manage.py migrate
python manage.py createsuperuser
python manage.py test
python manage.py runserver
```

En `frontend/`: `npm ci`, configurar la URL de la API aislada,
`npm run test -- --run`, `npm run lint`, `npm run build` y `npm run dev`.
Ingresar con el administrador de ensayo y abrir `/operaciones`. Configurar una
jornada ficticia y seguir el flujo de pago, reserva, servicio y puerta.
Para evaluar concurrencia ejecutar la suite `operaciones` en PostgreSQL (las
pruebas de concurrencia se omiten en SQLite).

Crear usuarios sin acceso administrativo y asignar exactamente uno de los
grupos Django: `RFM Atención`, `RFM Caja`, `RFM Servicio`, `RFM Puerta`.
Los administradores existentes mantienen los permisos de CORE. Usar únicamente
datos ficticios durante el ensayo.

## Disponibilidad con presupuesto adicional cero

Se incluye un Worker opcional en `infra/operaciones-disponibilidad/` que consulta
exclusivamente la ruta existente `/api/health/` de Render, sin acceder a datos
de clientes ni despertar la base. El ejemplo de Cron Trigger precalienta a las
16:50 y consulta cada diez minutos dentro de la ventana operativa (UTC-5).
Ajustar el horario real, confirmar las cuotas y probar el reinicio antes de
cualquier despliegue; no activar un servicio facturable ni una ruta pública.
Render documenta la suspensión de instancias gratuitas tras 15 minutos sin
tráfico y una cuota mensual compartida de 750 horas por workspace; el
precalentamiento selectivo evita consumir horas innecesarias. El Cron todavía
no está instalado en ninguna cuenta.

Referencias:
- https://render.com/docs/free
- https://developers.cloudflare.com/workers/configuration/cron-triggers/
