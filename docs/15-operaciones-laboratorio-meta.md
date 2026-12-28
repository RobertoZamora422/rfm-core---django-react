# RFM Operaciones: laboratorio del canal oficial de WhatsApp

## Separación y coste

El laboratorio de administración aparece dentro de Mensajes únicamente en la
compilación de ensayo. No sustituye ni modifica la bandeja de clientes. No
utiliza datos de reservas, números de contacto ni el WhatsApp comercial.
No se activa ningún servicio de pago ni se añade un servicio Render/Neon.

Por defecto `RFM_META_MODO=simulado`: la interfaz genera un mensaje ficticio
entrante y simula confirmación, solicitud de datos y pase PNG. Los resultados
son **simulados**, se registran en base de datos y no existe tráfico a Meta.
El pase demo no pertenece a ninguna reserva y tiene un código inválido en
recepción deliberadamente. El modo simulado no admite webhooks externos.

## Flujo sandbox supervisado

1. Iniciar sesión en Meta for Developers con la cuenta autorizada del Rancho.
   Crear una app de prueba independiente, caso de uso WhatsApp. En el panel
   API Setup confirmar el número de prueba generado por Meta y su WABA;
   **no añadir, migrar ni registrar el número comercial del Rancho**.
2. Confirmar en la consola y la documentación que el recurso de prueba no
   genera cargos; no introducir método de pago ni enviar plantillas pagadas.
   Si no hay certeza, detenerse. Añadir únicamente el teléfono propio de
   prueba que el responsable autorice; completar la verificación requerida.
3. Configurar en el servicio gratuito de ensayo, **fuera de Git y del chat**,
   las variables siguientes:
   - `RFM_META_MODO=sandbox` (por defecto es simulado).
   - `RFM_META_VERSION_API` (versión mostrada en consola).
   - `RFM_META_PHONE_ID`, `RFM_META_WABA_ID` (IDs de prueba verificados).
   - `RFM_META_DESTINATARIOS` (números permitidos E.164 sin +, separados por
     comas; máximo cinco). No teléfonos de clientes.
   - `RFM_META_ACCESS_TOKEN`, `RFM_META_APP_SECRET` y
     `RFM_META_VERIFY_TOKEN` (token propio aleatorio de mínimo 32 caracteres,
     distinto del App Secret).
   - `RFM_META_NUMERO_PRUEBA_VERIFICADO=true` y
     `RFM_META_COSTO_CERO_VERIFICADO=true` solamente después de comprobar
     ambos requisitos. No son pruebas independientes por sí mismas.
4. Desplegar y registrar el callback:
   `https://rfm-operaciones-ensayo.onrender.com/api/operaciones/meta/webhook/`.
   Introducir el token de verificación en consola, suscribir el campo
   messages de la cuenta de prueba siguiendo su flujo oficial. El endpoint
   GET devuelve únicamente challenge tras validar el token; POST comprueba
   HMAC del cuerpo original y filtra WABA, teléfono y destinatario. No
   necesita iniciar sesión de RFM porque usa autenticación del proveedor.
5. Desde el teléfono autorizado enviar un mensaje al número de prueba
   y verificar que el webhook auténtico abre la ventana. Dentro de 24 horas
   menos 5 minutos de margen, seleccionar y confirmar pruebas de texto y
   PNG desde el laboratorio. No se envía fuera de la ventana. No se envían
   plantillas, no hay envío automático ni disparador en reservas.
6. Constatar los estados aceptado, enviado, entregado y leído según los
   recibidos de Meta. No confundir aceptación con entrega. Una respuesta
   incierta bloquea la repetición del mismo tipo y destino hasta revisión
   manual. No hay reenvío automático, ni segundo intento con el mismo UUID.
   Son hasta diez intentos por período móvil de 24h, en todo el laboratorio.

## Persistencia y privacidad

La migración 0006 crea tablas separadas para intento, evento y bloqueo.
La identidad del número y del wamid se guardan como HMAC (no en claro);
solo se guardan estados y marcas temporales, nunca texto, comprobantes,
fotos ni fichas fiscales. El callback deduplica por alcance/ID/estado en
PostgreSQL; maneja eventos repetidos y fuera de orden. Un evento antiguo
no renueva la ventana tomando como referencia su hora de recepción.
Simulación y sandbox usan alcances distintos. Las rutas existen solo bajo
`config.urls_ensayo`; roles distintos de administración no acceden al panel.
No se muestra el token de Meta ni números completos en la interfaz.

La conexión real requiere confirmación de la configuración de Meta; el
laboratorio simulado no prueba comunicación con Meta ni entrega real.
No desplegar en producción sin validar coexistencia, costes, privacidad,
webhooks, operación del número de producción y gestión de excepciones.
La futura automatización de mensajes de clientes requiere una cola operativa
separada con política de costes y correspondencia a reservas, **no reutilizar
este laboratorio como canal productivo**.

Referencias oficiales:
https://developers.facebook.com/documentation/business-messaging/whatsapp/overview/
https://developers.facebook.com/docs/graph-api/webhooks/getting-started/
https://whatsappbusiness.com/products/platform-pricing/
