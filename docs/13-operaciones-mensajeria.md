# RFM Operaciones — comunicaciones posteriores a la confirmación

## Alcance

La ruta privada `/operaciones/mensajes` centraliza los avisos que ya nacían
en las transacciones de reserva, abonos y cambios. No se crean registros de
prospectos ni se obliga al cliente a rellenar formularios o visitar páginas.

1. Después de aplicar un importe verificado y confirmar el grupo, se prepara
   el mensaje de confirmación. No basta una captura ni una promesa de pago.
2. Se prepara una segunda comunicación independiente para solicitar únicamente
   los datos pendientes: cédula/RUC, nombres, dirección, teléfono y correo para
   factura; nombre de grupo y hora si no se conocen.
3. Se impide registrar la solicitud de datos antes de la confirmación. No se
   vuelve a solicitar un conjunto idéntico de datos por una edición ajena.
4. El saldo y el número de personas se recalculan para mensajes aún pendientes.
   El sistema rechaza el registro de una versión antigua o un destinatario
   cambiado. El mensaje de pase requiere una tarjeta vigente y la confirmación previa.
5. La bandeja propone un recordatorio la víspera de la cena (criterio inicial,
   ajustable posteriormente). La propuesta se calcula al consultar, no requiere
   cron ni dispara un mensaje. Caja/administración puede prepararla una vez por
   reserva y fecha, y si se paga el saldo o pasa el plazo deja de ser enviable.
6. Cuando llega el día de la cena con saldo pendiente, administración ve una
   alerta privada. La reserva y sus puestos se conservan. Las alertas internas
   incluyen los últimos 30 días y no disparan comunicaciones al cliente.

## Seguridad, envío y trazabilidad

- Caja y administración ven los avisos financieros. Atención solo ve solicitudes
  de datos y avisos de pase, sin importes ni datos de facturación ya registrados.
  Servicio y recepción no acceden a la bandeja/API. El saldo vencido se
  comunica internamente en la bandeja de administración.
- No se utiliza el teléfono de factura como destinatario. El número del
  responsable procede exclusivamente del contacto vinculado; sin un celular
  ecuatoriano válido se bloquea el registro del envío.
- Hay una firma HMAC del borrador vigente (reserva, aviso, revisión, teléfono y
  contenido) y un bloqueo transaccional de jornada/reserva antes del registro.
  No se registra un texto anterior, una reserva cancelada ni un aviso
  sustituido. La confirmación repetida no duplica el registro.
- Los avisos se guardan como pendientes o sustituidos; el historial distingue
  registro manual de simulación. Registra operador, instante y texto, y la
  bitácora conserva referencia, tipo, fecha y últimos cuatro dígitos del
  destinatario. No se considera confirmación de entrega por WhatsApp.
- El ensayo fuerza el modo simulado por configuración del servidor. No abre
  enlaces de WhatsApp ni llama APIs externas, incluso si se configura el flag
  de envío asistido en el entorno de ensayo. No se envía mensaje a ningún
  contacto real. El modo asistido existe detrás de una habilitación explícita
  futura: genera un enlace click-to-chat y exige al operador confirmar **después**
  de enviar. No se activa en producción en esta etapa.
- La bandeja actual muestra hasta 200 pendientes, ordenados por jornada y
  grupo, y hasta 100 registros de historial del intervalo consultado.

## Integración oficial futura — objetivo estricto de $0

La preparación, la bandeja y el seguimiento son independientes del proveedor.
La siguiente integración debe utilizar el canal oficial de WhatsApp Business
Platform y conservar, si resulta elegible, la aplicación Business y el número
actual (coexistencia). No se conecta ni se migra la cuenta productiva en esta
etapa. No se usa scraping, extensión que controle WhatsApp Web ni un bot de
sesión no oficial.

Antes de activar automatización real hace falta acreditar elegibilidad,
configurar un número de pruebas y verificar las condiciones de tarifa y la
ventana de atención vigentes de la cuenta. Si el coste de un envío no está
garantizado en cero, debe permanecer pendiente en la bandeja para el canal
asistido. No contratar proveedor ni activar facturación automáticamente.
Una futura integración debe autenticar webhooks, deduplicar identificadores
de mensajes, separar aceptación de entrega, manejar reintentos sin duplicar y
proteger todo dato personal. La documentación oficial de Meta distingue
mensajes por categoría, mercado y ventana:
https://whatsappbusiness.com/products/platform-pricing/
https://developers.facebook.com/documentation/business-messaging/whatsapp/overview/

El prototipo técnico de pase digital está documentado en [14-operaciones-pases-whatsapp.md](14-operaciones-pases-whatsapp.md). El diseño de su identidad visual queda para una fase posterior, utilizando activos reales del Rancho.

## Infraestructura

Esta fase de mensajería no requiere nuevos servicios. Se conservan Render Free,
Neon Free, el repositorio y la rama de ensayo `desarrollo/rfm-operaciones`.
No se modifica el CORE en producción, ni los dominios, ni el WhatsApp actual.
