# RFM Operaciones — pases digitales y preparación Meta

## Alcance del ensayo

- Tras verificar y aplicar el primer abono, se confirma la reserva y se preparan
  confirmación y solicitud de datos por separado. Al completar ficha, grupo y
  hora, se emite una tarjeta PNG privada. No hay enlaces externos para clientes.
- La imagen contiene grupo, fecha, hora, cantidad, edición, código y QR (solo
  código aleatorio). No contiene información fiscal, teléfono ni importes.
  Es un prototipo neutro marcado ENSAYO; no es el diseño aprobado de marca.
- La tarjeta está vinculada a una versión. Cambios de fecha, grupo, hora,
  cantidad o edición generan una nueva; cancelar o incompletar la ficha
  invalida la anterior. Se conserva el historial; no se reactivan tarjetas.
- Recepción valida el código en servidor; puede escribirlo, leer una imagen o
  escanear con cámara. No se requiere subir una foto a un proveedor. Se muestra
  la identidad del grupo y los ingresos/restantes, no datos fiscales ni saldos.
  El registro exige cantidad explícita, fecha real de jornada, vigencia,
  capacidad restante y clave de idempotencia; se conserva la lista manual.
- Administración, atención y caja pueden descargar la tarjeta vigente. Se
  revalida al descargar; la bandeja solo registra simulaciones en el ensayo.
- Dos migraciones aditivas crean los pases y preparan los de reservas existentes
  que cumplen condiciones. No modifican tablas del CORE de producción.

## Transporte oficial de WhatsApp (sin activar)

El adaptador `meta_whatsapp.py` prepara texto y carga PNG (media ID), verifica
desafío y firma HMAC de webhooks, filtra cuenta/ID de teléfono y destinatarios
de prueba, deduplica dentro de cada lote, distingue aceptación de entrega.
Por defecto no dispone de transporte real. No hay endpoint público ni
credenciales, tampoco ejecución automática ni persistencia de webhooks.
Las pruebas usan transporte simulado.

Actualización: [15-operaciones-laboratorio-meta.md](15-operaciones-laboratorio-meta.md) documenta la persistencia y el callback de prueba segregado incorporados en la etapa siguiente. Activación real aún pendiente de Meta.

Antes de uso real: comprobar número de prueba de Meta y lista permitida,
tarifas y ventana de atención, configurar credenciales segregadas, instalar
endpoint autenticado, persistir IDs/estados y deduplicación, probar un mensaje y
una imagen a un destinatario autorizado. Solo después evaluar la coexistencia
con el número comercial, sin alterar la aplicación actual. Si un mensaje puede
generar un cargo, mantenerlo pendiente para envío asistido. No usar
automatización no oficial ni la sesión de WhatsApp Web.

Referencias:
https://developers.facebook.com/documentation/business-messaging/whatsapp/overview/
https://whatsappbusiness.com/products/platform-pricing/

## Operación

Misma rama y mismo entorno aislado Render/Neon Free; no se crean servicios
adicionales. Los QR se validan en línea; ante falta de conexión, recepción debe
coordinar con administración y evitar confirmar entradas duplicadas.
El diseño final de pases y sus ediciones requiere activos reales autorizados
del Rancho. La cámara física se verificará con los equipos de recepción.
