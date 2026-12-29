# RFM Operaciones · transición controlada a producción

Preparación técnica de la rama `desarrollo/rfm-operaciones`. CORE, el entorno
de ensayo y sus bases permanecen separados. Esta etapa no autoriza ni ejecuta
la salida a producción, la creación de reservas reales ni el envío a clientes.

## 1. Diagnóstico

La versión anterior de CORE en `main` no incluye el módulo Operaciones.
El backend productivo se despliega desde `main`; su configuración de
publicación no ejecuta migraciones por sí sola. El frontend productivo
también tiene documentada la publicación desde `main`. Por ello no se debe
fusionar la rama de desarrollo como primera acción.

Operaciones incorpora nueve migraciones nuevas, sin modificar las migraciones
de las aplicaciones históricas de CORE. Las relaciones con personas, el
dashboard y reportes necesitan esas tablas. La base existente debe respaldarse
y migrarse con el módulo aún desactivado.

## 2. Activación

| Configuración | CORE antes de activar | Ensayo | Operación real |
| --- | --- | --- | --- |
| `RFM_OPERACIONES_HABILITADO` | False (predeterminado) | True forzado | True tras acreditar migraciones |
| `RFM_MENSAJERIA_ASISTIDA` | False | False forzado | True solo para flujo manual aprobado |
| `RFM_PASE_ENSAYO` | True (predeterminado) | True forzado | False tras validar el pase definitivo |
| Rutas del laboratorio Meta | Ausentes | Exclusivas del ensayo | Ausentes |

La API de Operaciones exige el permiso del rol y la migración
`0009_corte_financiero`. Si se solicita activar antes de migrar, los endpoints
operativos rechazan la solicitud y `/api/ready/` devuelve 503.
CORE conserva autenticación administrativa y sus consultas históricas sin
tocar tablas de Operaciones. El frontend solo muestra el acceso cuando la
API confirma explícitamente que el módulo está habilitado; funciona también
si el frontend nuevo se publica antes del backend. No se introducen
bloqueos de reservas por umbral de ocupación.

La comprobación de la migración es de solo lectura y añade una consulta
constante cuando el módulo está solicitado, no consultas por persona.
No sustituye la verificación del esquema ni el control de cambios.

## 3. Orden de la salida (no ejecutado)

1. Identificar ventana operativa, confirmar vigencia de la candidata y
   examinar los resultados de CI. Pausar cambios concurrentes. No fusionar
   `main` hasta superar el respaldo y la migración.
2. Crear copia cifrada e independiente de la base CORE desde un entorno
   administrativo autorizado. Usar conexión directa, credenciales
   administradas y certificado del custodio. Acreditar integridad y
   restauración; no transportar dumps en claro ni claves a chats, Git o
   al servidor de ensayo. Ver `18-operaciones-corte-y-continuidad.md`.
3. Con el código exacto de la candidata, revisar `manage.py migrate --plan`
   contra la base correcta. El plan esperado comprende exclusivamente las
   nueve migraciones de Operaciones. Si hay divergencia, detenerse. Aplicar
   `manage.py migrate --noinput` en la ventana, mediante conexión directa
   autorizada; mantener el módulo deshabilitado. No incluir datos de
   demostración, ejecutar seeders ni migraciones inversas.
4. Verificar migraciones registradas, tablas, índices y restricciones,
   integridad de datos CORE y endpoints anteriores. Publicar la candidata
   en `main` solo tras revisión del cambio; comprobar los despliegues de
   frontend y backend, salud y readiness. La opción de activar sigue en
   False; no hay cambios de operación para los usuarios.
5. Configurar cuentas nominativas de mínimo privilegio para Caja, Atención,
   Servicio y Puerta con asignación de un único grupo. Nunca compartir
   la cuenta administrativa. Probar permisos, cerrar sesiones de ensayo,
   comprobar acceso desde teléfonos reales y disponibilidad de conexión.
6. Activar Operaciones únicamente cuando el responsable dé inicio a la
   operación real. Habilitar mensajes asistidos y retirar la marca de ensayo
   del pase solo si sus flujos se validaron; la modalidad asistida requiere
   que el operador revise y envíe manualmente. No conectar la API real de
   WhatsApp ni generar envíos automáticos. Revisar el umbral configurable de
   concurrencia, que es una advertencia, no el aforo autorizado.
7. Durante las primeras jornadas verificar ingresos, comprobantes, aplicación
   de abonos, cocina, recepción y consolidación financiera. Conservar
   evidencia de conciliación y de continuidad.

Si no se cuenta con una copia verificable, un ejecutor administrativo seguro
o un mecanismo de recuperación, la salida se mantiene bloqueada. La retención
del proveedor por sí sola no acredita una copia independiente.

## 4. Reversión

- Si la activación produce incidencias, apagar
  `RFM_OPERACIONES_HABILITADO` para denegar nuevas operaciones y volver a
  CORE. Los datos de Operaciones quedan almacenados, pero sus resúmenes y
  referencias no se presentan en CORE mientras el módulo está desactivado:
  no interpretar el consolidado histórico como consolidado completo.
- Si el problema es de código, restituir la versión anterior verificada del
  backend/frontend, SIN ejecutar `migrate operaciones zero`: el código
  anterior no conoce las nuevas tablas. Mantener datos y evidencia. Coordinar
  solicitudes pendientes y evitar pagos o entradas duplicados durante la pausa.
- Una restauración de base real requiere decisión independiente: restaurar
  una copia histórica puede perder operaciones posteriores al punto de
  recuperación. No realizarla automáticamente.

## 5. Ensayo reproducible

`python infra/ensayo/verificar-transicion.py --pg-bin /ruta/postgresql/bin --base a95ce07fbf26023a70ddfbd3e52512ae58b3796f`

El script crea dos bases PostgreSQL locales efímeras con credenciales
desechables, extrae el backend de la versión anterior mediante git archive,
registra cotización, contrato, abono, costo, gasto y recurrente ficticios,
restaura un respaldo y coteja 13 respuestas de la API. Comprueba el acceso
bloqueado antes de migrar, el plan de nueve migraciones, la igualdad exacta
de los registros de negocio/comercial/financiero, la activación con una reserva
vinculada a un contacto existente y el retorno al código anterior con la
reserva conservada. No acepta conexiones remotas.

`python infra/ensayo/verificar-recuperacion.py --pg-bin /ruta/postgresql/bin --cifrado`

Ensaya copia cifrada y recuperación de una jornada ficticia con reservas,
abonos, pases, cocina, gastos, revisión y corte financiero. El certificado
de prueba no se reutiliza para producción.

## 6. Límites pendientes

Las pruebas con datos ficticios no acreditan capacidad física, restauración
real, calidad de los registros existentes, disponibilidad del proveedor o
seguridad de una eventual recepción tras medianoche. No se ha autorizado
la extracción de datos reales ni el cambio de infraestructura, plan o coste.
La aceptación de pase definitivo y la política de jornada de madrugada
requieren la validación operativa correspondiente, no una decisión técnica
arbitraria.

## 7. Control de dependencias de la candidata

La primera integración continua de la transición informó 14 hallazgos de
`npm audit` (2 moderados, 10 altos y 2 críticos). No se eliminó ese control
ni se redujo su severidad. Se actualizaron Axios, PapaParse, React Router,
Vite, Wrangler, el plugin de Cloudflare y el override de minimatch dentro de
sus versiones mayores existentes; se regeneró el lockfile con correcciones
transitivas. La auditoría local del lockfile actualizado informó **0**
vulnerabilidades conocidas. Las 58 pruebas de frontend, lint, compilación
productiva y simulación Wrangler se repitieron correctamente. Mantener CI
como condición de liberación: esta auditoría no garantiza ausencia absoluta
de vulnerabilidades futuras.
