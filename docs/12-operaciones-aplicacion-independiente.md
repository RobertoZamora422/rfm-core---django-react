# RFM Operaciones — aplicación independiente integrada con CORE

## Decisión de arquitectura

Dos aplicaciones de cara al usuario y una plataforma de datos y negocio:
RFM CORE conserva la gestión administrativa, comercial, contractual y
financiera; RFM Operaciones gestiona jornadas, grupos confirmados, pagos,
conciliación, cocina y recepción. Cada una tiene su entrada HTML, aplicación
React, navegación y acceso. Operaciones no es una pantalla dentro de CORE.

Durante el ensayo se sirven desde el mismo origen, con autenticación, servicios
Django y PostgreSQL compartidos **dentro del entorno de ensayo**. No se
duplican clientes ni pagos: la API y sus transacciones siguen siendo la fuente
de verdad. La interfaz CORE abre Operaciones mediante un enlace y Operaciones
ofrece acceso a CORE solo a administración autorizada. La sesión se conserva
al cambiar de aplicación dentro del mismo origen. El diseño admite separar
los sitios en dominios propios más adelante, previa configuración de seguridad.

## Accesos y permisos

Origen de ensayo: https://rfm-operaciones-ensayo.onrender.com

| Destino | Ruta | Acceso |
|---|---|---|
| RFM Operaciones | `/operaciones/` | Entrada según cargo |
| Identificación | `/operaciones/login` | Personal autorizado |
| Agenda | `/operaciones/agenda` | Administración, caja y atención |
| Caja | `/operaciones/caja` | Administración y caja |
| Mensajes | `/operaciones/mensajes` | Administración, caja y atención |
| Cocina y montaje | `/operaciones/servicio` | Administración y servicio |
| Recepción | `/operaciones/puerta` | Administración y puerta |
| RFM CORE | `/inicio` | Personal administrativo autorizado |

Las vistas limitan navegación, acciones e información por cargo; la API aplica
sus propias comprobaciones de autorización. Atención puede identificar datos
faltantes sin consultar información financiera. La agenda muestra los grupos y
personas de cada fecha. Caja mantiene comprobantes, OCR local, conciliación y
saldos. Cocina y recepción tienen interfaces específicas para sus turnos.

## Implementación y aislamiento

- Vite genera `dist/index.html` y `dist/operaciones/index.html`; no se
  necesita un segundo backend, una segunda base productiva ni contratos nuevos.
- Django de ensayo entrega la entrada correcta al resolver cada ruta. La raíz
  de ensayo abre Operaciones; CORE continúa disponible en su ruta propia.
- La rama `desarrollo/rfm-operaciones`, el servicio Render Free existente y
  la base Neon Free de ensayo quedan separados de producción. Autodespliegue
  desactivado; no hay cambios en main, DNS ni datos productivos.
- No se configura envío automático de WhatsApp, conexiones bancarias directas
  ni servicios externos de IA. La confirmación y solicitud de datos siguen
  preparadas en la bandeja de mensajes (modo simulado en ensayo); el comprobante OCR no acredita por
  sí solo el pago. El diseño gráfico del pase queda pendiente de activos reales.
- No se solicita un nuevo plan de pago. Se deben vigilar las cuotas gratuitas
  compartidas y evitar activar un servicio facturable.

## Verificación realizada en entorno de prueba

- Backend: 200 casos; 196 correctos y 4 omitidos por requerir PostgreSQL.
- Frontend: 41 casos, lint y compilación multi-entrada correctos.
- Navegador: recorrido autenticado con datos ficticios y base SQLite aislada,
  aplicaciones separadas, sesión compartida, filtros, fecha, OCR de imagen
  ficticia, importación de crédito CSV, conciliación, confirmación y recepción.
- Interfaz: escritorio y móviles de 390 y 320 píxeles; acceso por los cuatro
  perfiles operativos y administración sin errores JavaScript.
- El entorno cloud permite comprobar el despliegue sin afectar al CORE
  productivo. Falta validar el flujo operativo real con personal autorizado,
  formatos bancarios anonimizados y pruebas de concurrencia PostgreSQL.
