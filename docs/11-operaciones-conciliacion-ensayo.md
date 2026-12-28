# RFM Operaciones — OCR, conciliación y ambiente de ensayo

## Flujo operativo implementado

1. En WhatsApp el cliente conversa con atención y envía su comprobante.
2. Caja o administración abre RFM Operaciones > Caja > Registrar comprobante y
   adjunta la imagen o registra los datos manualmente.
3. El navegador carga Tesseract (WASM) y su diccionario español desde el mismo
   servidor. Propone referencia, valor, fecha, pagador y, solamente cuando
   está etiquetado, banco receptor. La imagen no sale del navegador ni se
   conserva. Un formato desconocido o ambiguo se deja sin completar.
4. El operador revisa los campos. El comprobante es **pendiente** salvo que
   exista una coincidencia exacta con un crédito bancario importado.
5. Caja descarga el estado de cuenta directamente del banco, selecciona la
   cuenta, importa el CSV, mapea encabezados, formatos y criterio de crédito,
   revisa la vista previa y confirma su origen. No hay conexión a la cuenta
   bancaria, claves, scraping, API de pago ni envío de la imagen a un tercero.
6. La API normaliza la referencia y compara cuenta, referencia, fecha y valor
   (centavos enteros). Una coincidencia exacta verifica el movimiento y lo
   deja listo para aplicar. Si no hay comprobante, la fila queda en la bandeja.
   Una fecha o importe discrepante requiere revisión. No se crea una reserva
   ni se aplica un pago automáticamente.
7. Se puede corregir un comprobante pendiente, dejando registro de los datos
   previos, los nuevos, el motivo, operador y fecha. No se modifican pagos
   verificados.
8. Confirmar un grupo consume el movimiento verificado, aplica las reglas
   de fecha, cocina y pago y muestra la advertencia no bloqueante de concurrencia. Se prepara un mensaje de confirmación y
   otro con los campos de facturación y/o detalles de grupo faltantes.

## Alcance y decisiones

- OCR de imágenes JPG, PNG y WebP de hasta 12 MB; sin PDF por ahora, sin
  inteligencia artificial remota, sin almacenamiento de imágenes.
- Se empaquetan los recursos OCR mediante dependencias npm fijadas. No se
  descargan recursos de CDNs externos durante la lectura. La carga inicial
  del motor es diferida y su velocidad depende del dispositivo.
- Importación CSV con delimitador coma, punto y coma, tabulador o barra;
  formatos de fecha seleccionados (DMY, MDY, ISO), decimal punto o coma.
  La importación acepta un máximo de 300 créditos por lote y 1 MB de archivo.
  No se carga el CSV completo al servidor, solo créditos revisados.
- Un alias bancario representa una cuenta receptora. Si el Rancho tiene más
  de una cuenta activa del mismo banco, antes del uso real se debe crear un
  alias por cuenta. La referencia debe ser el identificador único del
  movimiento de la cuenta. Los créditos con misma cuenta y referencia,
  fecha/valor incompatibles no se fusionan ni verifican.
- El estado de cuenta descargado y confirmado por caja se considera fuente
  operativa; un CSV falsificado por un operador autorizado sigue siendo un
  riesgo. Se mantiene la opción de comprobación manual en la banca.
- Los formatos particulares de los cinco bancos se deberán calibrar con
  ejemplos anonimizados. El módulo no supone que toda captura o transferencia
  sea válida.
- No se cambia la cuenta del WhatsApp Business actual. El envío de mensajes
  sigue siendo preparado/manual. La imagen del pase, su canal de envío y
  el asistente inteligente aún no se han implementado.

## Ambiente local independiente (PC y celular en la misma Wi-Fi)

Desde la raíz de la rama de ensayo, en una copia **separada**. Instalar
Python 3.12+, Node.js 24 y npm. Crear un entorno virtual, activarlo e instalar
las dependencias del backend:

```sh
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r backend/requirements.txt
python infra/ensayo/arrancar.py
```

El lanzador compila el frontend con API relativa, crea una base SQLite exclusiva
en `.rfm-ensayo/ensayo.sqlite3`, ejecuta migraciones y crea el usuario
`ensayo-admin` con la contraseña que el operador introduce una sola vez.
No carga ningún archivo .env ni acepta DATABASE_URL heredada.
En PC abrir http://127.0.0.1:8765/operaciones/. Para acceder desde el celular, identificar
la IPv4 privada de la PC (por ejemplo con ipconfig en Windows) e iniciar con:

```sh
python infra/ensayo/arrancar.py --host 192.168.1.25 --no-build
```

Reemplazar la IP con la real y abrir http://192.168.1.25:8765/operaciones/ desde el
dispositivo conectado a la misma red privada. No abrir puertos en el router.
HTTP local solo para datos y usuarios ficticios. El servidor debe estar activo.
El sistema limita los hosts permitidos a la IP privada indicada. Ctrl+C detiene
el servidor. SQLite de ensayo no debe usarse como base para operación real.

## Preparación de ensayo cloud

Se incluye un Dockerfile multietapa en `infra/ensayo/Dockerfile` en la rama
`desarrollo/rfm-operaciones`. El frontend y Django se sirven en el mismo origen
con un único servicio Render Free, independiente de CORE y con autodespliegue
desactivado. El ensayo usa un proyecto **independiente** Neon Free, base `rfm_ensayo`
con credenciales de uso exclusivo. No clonar los datos de producción.
El arranque comprueba el nombre exacto de la base y su host autorizado
antes de ejecutar las migraciones; se identifica visualmente como ensayo, añade
noindex y bloquea la pre-cotización pública. Los valores secretos deben quedar
exclusivamente en la configuración del recurso de ensayo.

La publicación se limita a la rama de desarrollo y a los recursos de ensayo gratuitos. Render comparte sus horas gratuitas a nivel de workspace;
el servicio de ensayo debe permanecer suspendido cuando no se use si pudiera
agotar el presupuesto de horas de CORE. No habilitar cron de prueba ni servicios
facturables. El proyecto Neon debe mantener suspensión automática y cuota gratuita.
No activar un cambio productivo como parte de esta instalación.

## Verificación

- Backend aislado: `python backend/run_ci_checks.py test`. Los cuatro casos de
  concurrencia requieren PostgreSQL; se omiten deliberadamente en SQLite.
- Frontend: `npm ci && npm test && npm run lint` en frontend.
- Compilar: `VITE_API_BASE_URL=/api npm run build -- --mode ensayo` (PowerShell
  establecer variable de entorno a /api antes de ejecutar npm).
- Comprobar el flujo de móvil: iniciar sesión, registrar una imagen de prueba
  etiquetada con importe, banco receptor, fecha y referencia; comprobar que
  queda pendiente, importar un CSV ficticio con la misma referencia y verificar
  el estado conciliado. Reimportar el mismo archivo y comprobar que no se duplica.
