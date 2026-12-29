# Corte financiero de jornada y continuidad operativa

Alcance inicial: ensayo de RFM OPERACIONES, rama
`desarrollo/rfm-operaciones`. Se trata de controles de gestión internos;
no constituyen un cierre contable/fiscal, una conciliación bancaria completa
ni una orden de devolución. No se interviene CORE real ni se cambian las
políticas de pago, aforo o recepción.

## 1. Tres controles diferentes

| Control | Función | Responsable |
|---|---|---|
| Cierre de cocina | Conserva cubiertos comprometidos. | Cocina/Administración |
| Revisión con CORE | Evita duplicar contratos y costos en el consolidado. | Administración |
| Corte financiero | Conserva la situación económica registrada de la jornada en un momento dado. | Administración (Caja consulta) |

El **corte** es manual y de solo anexado mediante la API. Puede guardarse aun
con incidencias, dejándolas identificadas; no implica que estén resueltas.
No se genera ningún corte automático ni se prohíben abonos legítimos después
del corte, ni se libera un saldo, cancela una reserva o genera un pago.
Un cambio posterior en importes, aplicaciones, gastos o evidencia bancaria
se muestra como «Cambios posteriores al último corte». La Administración
puede generar una nueva versión con sus observaciones; las anteriores
se conservan y se pueden consultar por número. Reintentar el mismo corte
no crea otro. No hay acciones de edición/borrado de cortes por la API.
La huella SHA-256 comprueba la consistencia de los datos vistos; no es una
firma digital ni sustituye la protección de acceso y copias de la base.

### Lectura de importes

- Ventas y saldos registrados de grupos activos.
- Aplicaciones a grupos activos y a grupos cancelados por separado.
- Coincidencia con extracto, verificación manual, discrepancia y registro
  no verificado se distinguen; la suma histórica aplicada no se altera.
- Excedentes registrados: no equivalen a una devolución autorizada.
- Gastos de jornada y resultado directo estimado (ventas menos esos gastos),
  **no utilidad neta contable**, pues puede faltar gasto operativo/fiscal.
- Comprobantes sugeridos para esta jornada aún no aplicados.
- Comprobantes sin jornada e ingresos de extracto sin comprobante de la misma
  **fecha bancaria**: bandejas de contexto, no ingresos de la jornada; no se
  suman a las ventas ni se asignan automáticamente. Un movimiento de otra
  jornada no aparece como pendiente de esta. La conciliación bancaria global
  conserva independientemente sus movimientos, incluidas las otras fechas.
- En una discrepancia se conserva el importe ingresado históricamente y se
  informa que el saldo registrado no acredita una deuda exigible. La resolución
  debe ser administrativa, nunca una corrección masiva automática.

El corte no cambia el estado de consolidación de CORE ni el cierre de cocina.
Su fin es poder comparar y explicar cambios. El eventual cierre definitivo,
fiscal/contable, política de ajustes, crédito y devoluciones debe definirse
con Dirección y los responsables administrativos; no se aplica por inferencia.

## 2. Continuidad durante una desconexión

**Antes de abrir la jornada:** Administración verifica que la agenda,
recepción y cocina cargan en los equipos que se usarán. Cocina y recepción
descargan, cada uno, la «Lista de respaldo» de su área, revisan la fecha y la
hora de la última consulta del servidor (Ecuador). Se conserva una sola lista
maestra por área y una copia privada de contingencia. No entregar a proveedores
o asistentes archivos con códigos, ni compartir listas por grupos públicos.

**Durante una caída:**

1. Designar a una sola persona por recepción y una por cocina como responsables
   de las listas maestras. Si hay varias puertas, centralizar el conteo.
2. Recepción coteja el pase vigente/ID del grupo, los ingresos registrados y
   restantes al corte. Numera nuevas tandas manuales, anota hora, cantidad y
   operador; no cuenta reingresos. Una solicitud digital sin respuesta queda
   marcada DUDOSA, no se presume fallida. Un dato desactualizado, pase ausente,
   diferencia, ampliación, fecha cambiada o recepción después de medianoche
   requiere coordinación con Administración.
3. Cocina conserva el menú, mesa y cubiertos comprometidos de su lista; no
   asume nuevas cantidades. Anota cambios efectivamente autorizados.
4. Caja no confirma depósitos ni aplica pagos sin comprobar el banco y el
   sistema. Mantiene por separado los comprobantes pendientes y su evidencia
   con acceso restringido. No pide que el cliente pague de nuevo por una caída,
   ni asegura que un importe quedó aplicado. El corte posterior mostrará
   los registros efectivamente incorporados.
5. No se habilita un sincronizador offline automático ni un sistema paralelo
   que pudiera duplicar reservas, pagos o entradas.

**Al volver la conexión:** actualizar la jornada, confrontar las tandas
digitales (incluidos los intentos con respuesta perdida) con el registro
manual numerado; resolver los casos dudosos antes de registrar únicamente
lo faltante. Las correcciones siguen el flujo administrativo con evidencia.
Cocina compara sus cambios y confirma el listado. Caja coteja los movimientos
antes de registrar los pendientes y genera un corte nuevo si corresponde.
Conservar la evidencia de reconciliación bajo política interna. El archivo
descargado no es autorización de entrada ni versión vigente garantizada.
El sistema aún no habilita recepción por fecha de jornada después de
medianoche: la ventana requiere decisión operativa y un ensayo separado.

## 3. Respaldo independiente cifrado

La restauración local anterior demostró pg_dump/pg_restore; esta etapa incorpora
`infra/ensayo/respaldo-cifrado.py`, que toma un origen explícito y crea una
copia lógica cifrada CMS con AES-256-GCM y RSA-OAEP SHA-256. Requiere
OpenSSL 3 y clientes PostgreSQL compatibles con la base. La copia se cifra
en flujo, sin escribir el dump en claro, y no sobrescribe archivos existentes.
El origen debe coincidir con las variables `PGHOST` y `PGDATABASE`; conexión
remota requiere TLS verify-full. El certificado se comprueba por huella
SHA-256 y fecha de expiración. No acepta contraseñas por argumentos. No se
crean llaves productivas, servicios de pago ni automatizaciones en esta etapa.

### Procedimiento inicial propuesto (pendiente de organización)

- Custodiar el certificado **público** utilizado para cifrado y verificar
  su huella por un canal independiente. La clave privada debe estar cifrada,
  con acceso restringido, respaldo separado y recuperación comprobada.
  Nunca subir la clave privada junto al archivo cifrado ni a Git.
- Un operador autorizado configura localmente PGHOST, PGPORT, PGDATABASE,
  PGUSER, PGSSLMODE=verify-full y CA confiable; usar una credencial autorizada
  de lectura del origen y archivo de contraseña privado/gestor de secretos.
  No poner DSN, contraseñas o llaves en historial de comandos, chat ni Git.
- Crear un directorio privado con permisos 0700 y seleccionar un nombre nuevo
  de archivo. Ejemplo conceptual (valores de entorno/huella previamente
  verificados por el responsable, **no** credenciales reales):

  ```sh
  python infra/ensayo/respaldo-cifrado.py \
    --pg-bin /ruta/clientes-postgres/bin \
    --certificado /ruta/privada/certificado-publico.pem \
    --huella HUELLA_SHA256_VERIFICADA \
    --host-esperado HOST_VERIFICADO \
    --base-esperada BASE_VERIFICADA \
    --salida /ruta/privada/rfm-fecha-hora.cms
  ```

  Guardar la huella SHA-256 y tamaño generados en un inventario privado. Copiar
  únicamente el archivo cifrado a un almacenamiento autorizado e independiente
  de la base, con acceso restringido y verificación de integridad al copiar.
- Propuesta inicial: respaldo después de cada jornada real, antes de cambios
  técnicos y diariamente cuando haya actividad; ensayo mensual de restauración.
  Ajustar frecuencia y retención al volumen y disponibilidad real; no se
  presume que las seis horas de historial del ensayo cubran este objetivo.
- Restaurar siempre primero en base **nueva y aislada**. Verificar huella
  del cifrado. Descifrar a un directorio privado y comprobar que OpenSSL
  finaliza correctamente antes de restaurar; si falla, no usar el archivo
  parcial. Ejecutar pg_restore con --exit-on-error, sin --clean sobre
  producción; verificar conteos, saldos, estados, referencias, pases, cortes
  y accesos. Eliminar el texto claro del directorio controlado al terminar.
  No sustituir la base real sin otra autorización y revisión.

### Evidencia del ensayo local desechable

`python infra/ensayo/verificar-recuperacion.py --pg-bin /ruta/bin --cifrado`
crea dos bases PostgreSQL en loopback y un certificado de laboratorio
desechable, con datos ficticios exclusivamente. Se comprobó que:

- La copia cifrada no se sobrescribe y rechaza un origen distinto del indicado.
- Alterar un byte del cifrado provoca fallo de descifrado.
- La copia restaura una jornada, reserva, movimiento, aplicación, gasto,
  pase digital, corte histórico, tres avisos, siete registros de bitácora,
  valores económicos y huellas de revisión y corte idénticos.
- Tamaño observado de la copia cifrada: 148.073 bytes. Los tiempos de laboratorio
  no son un compromiso de recuperación cloud. El entorno temporal se destruyó;
  no es un respaldo de Neon real ni de su proyecto de ensayo.

Pendiente: elegir y probar el destino de respaldo independiente, aprobar
custodia/recuperación de la clave y responsables, restaurar una copia real
autorizada a una base aislada, simular interrupción de conexión con el
personal y evaluar continuidad con los dispositivos en sitio. No se ha
creado ninguna suscripción, ni cambiado un servicio a un plan de pago.

## 4. Pruebas

- Backend CORE: 245 casos, 240 ejecutados satisfactoriamente y cinco omitidos
  por requerir PostgreSQL; 72 casos de Operaciones sobre PostgreSQL real,
  todos aprobados, incluidas cinco pruebas de concurrencia.
- Frontend: 57 pruebas aprobadas, lint y compilación del ensayo correctos.
- Esquema: migración 0009 únicamente aditiva, reversión y reaplicación en
  entorno desechable, sin alterar registros existentes.
- En producción no se aprueba un cierre irreversible ni la activación de cobros,
  pagos o mensajería ni se modifica CORE real. La publicación a ensayo no
  equivale a autorización de operación real.
