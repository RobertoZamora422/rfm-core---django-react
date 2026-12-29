# Auditoría previa a producción · RFM OPERACIONES

28/12/2026. Alcance: rama `desarrollo/rfm-operaciones`, servicios y datos de
ensayo exclusivamente. No modifica el entorno de producción de RFM CORE,
cuentas bancarias, WhatsApp real ni el umbral de advertencia de ocupación.

## Controles corregidos

| Hallazgo | Control |
|---|---|
| La revisión de una jornada podía quedar vigente después de editar el total, incorporar un abono o cancelar. | Revisión invalidada al cambiar sus registros económicos; huella SHA-256 del conjunto revisado. |
| Cambios de CORE después de revisar una jornada podían pasar inadvertidos. | Huella incluye contratos por fecha de evento, costos directos activos por contrato y gastos adicionales activos por fecha. El panel muestra los registros que debe cotejar administración. |
| Un extracto podía contradecir un pago ya verificado manualmente. | No permite aplicar pagos con discrepancia conocida. Solo administración puede corregir un comprobante verificado no aplicado si coincide exactamente con el extracto; se conserva la auditoría anterior/nueva. |
| Un extracto posterior podía contradecir un pago ya aplicado. | Se conserva el registro original, se excluye la jornada del consolidado y se impide volver a incluirla mientras exista la discrepancia. La agenda y el dashboard muestran la revisión pendiente; no se generan confirmaciones de pago ni recordatorios mientras la reserva esté en disputa. |
| Sesiones y contenido privado. | Cambio de clave o desactivación mediante guardado del usuario revoca el token existente. Las respuestas API privadas y de autenticación indican `private, no-store`. Pruebas con tokens reales por rol; no se añaden privilegios ni cuentas operativas reales. |

La huella es una verificación de consistencia, no una firma electrónica ni una
validación de ingresos por parte del banco. La migración 0008 añade un campo
con valor inicial vacío: no supone que las revisiones previas sean correctas,
ni modifica importes. Es necesario revalidarlas antes de consolidar de nuevo.
Las cifras de cobros registrados conservan el importe histórico, incluso si
se encuentra en revisión; la discrepancia se presenta separadamente.
No se modifica un pago ya aplicado, no se cancelan pases ni se retiran
confirmaciones automáticamente y no se ejecutan devoluciones.

## Ensayo reproducible de recuperación

`infra/ensayo/verificar-recuperacion.py` levanta un PostgreSQL temporal
exclusivamente en 127.0.0.1, con contraseña aleatoria y dos bases nuevas.
Crea una jornada ficticia con 17 invitados, venta de $357, abono de $150,
saldo de $207, gasto de $120, pase, cierre de cocina y revisión administrativa.
Realiza `pg_dump -Fc` y `pg_restore --exit-on-error` a la segunda base.
Verifica igualdad de códigos, versiones, huella, totales y conteos:
1 jornada, 1 reserva, 1 movimiento, 1 aplicación, 1 gasto, 1 pase,
3 avisos y 6 registros de auditoría. Resultado observado: idéntico.
La copia local de 142.342 bytes y la restauración tardaron aproximadamente
0,10 s y 0,53 s respectivamente; no representan tiempos de recuperación
de una base real, ni se conserva el archivo desechable como respaldo cloud.

## Preparación operativa

- En el proyecto Neon de ensayo, la lectura de configuración mostró 21.600 s
  (6 horas) de historial y 0 snapshots. Render usa una instancia gratuita.
  No se cambió ningún plan, ni se generó una copia remota. El historial no
  reemplaza una copia independiente y verificaciones periódicas de restauración.
- Solo hay una cuenta administrativa activa en el entorno auditado: los cuatro
  roles de operador se ensayan en bases desechables con tokens propios.
  En producción debe verificarse la asignación nominativa, mínimos privilegios,
  la revocación de cuentas, protección de credenciales, estrategia MFA y
  custodia de secretos. El frontend sigue usando el mecanismo actual de token;
  el cambio no elimina el riesgo de un script malicioso del mismo origen.
- El cierre de cocina es distinto de un cierre financiero. La revisión de
  consolidación no congela ni liquida una caja. Debe definirse el cierre,
  tratamiento de cobros en revisión, no identificados y ajustes posteriores
  con trazabilidad; no se introduce una regla económica no aprobada.
- La ocupación estimada admite horarios de salida al día siguiente. Recepción
  aún habilita entradas únicamente en la fecha de la jornada. Antes de
  operar eventos que continúen pasada medianoche, definir la ventana de
  recepción y probarla sin afectar ingresos ya registrados.
- La comunicación asistida continúa desactivada para clientes en ensayo.
  La prueba real de Meta con números de laboratorio no autoriza WhatsApp
  automatizado para clientes ni envíos de producción.
- Para jornadas reales: probar la lista imprimible de respaldo en los
  dispositivos de recepción/cocina, definir el procedimiento ante una caída
  de internet, responsable de recuperación, copia cifrada independiente,
  frecuencia de respaldos y un ensayo de recuperación con datos autorizados.

**Criterio de salida:** una prueba técnica favorable no equivale a aprobar
producción. Mantener CORE real y sus datos intactos hasta completar los
controles operativos y de continuidad; no realizar gastos o activar envíos
automáticos por inferencia.

## Evidencia técnica de esta revisión

- Regresión CORE completa: 239 casos, 235 aprobados y 4 omitidos por requerir PostgreSQL.
- Operaciones sobre PostgreSQL temporal real: 66 casos aprobados, incluidos
  los cuatro de concurrencia; migraciones del módulo revertidas y reaplicadas.
- Frontend: 53 casos aprobados, ESLint y compilación sin errores.
- Esquema: `makemigrations --check --dry-run` sin migraciones pendientes.
- Recuperación lógica local de principio a fin: igualdad verificada.
- Pendientes: evaluación independiente de dependencias y vulnerabilidades
  del despliegue real, verificación completa de dispositivos y continuidad,
  respaldo cloud independiente y pruebas con usuarios operativos asignados.
