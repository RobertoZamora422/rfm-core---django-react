const clean = s => String(s??'').replace(/[\r\n\t|]+/g,' ').trim()
const fechaHora = v => v ? new Intl.DateTimeFormat('es-EC',{dateStyle:'medium',timeStyle:'medium',timeZone:'America/Guayaquil'}).format(new Date(v)) : 'Hora de servidor no disponible'
const line = fields => fields.map(clean).join(' | ')

// El documento no autoriza reservas, pagos ni entradas extraordinarias.
// Solo reproduce cantidades y códigos obtenidos de la última consulta.
export function listaContingencia({tab,fecha,grupos,generadoEn}){
  if (!['Puerta','Servicio'].includes(tab)) throw new Error('Área no válida')
  const door = tab==='Puerta'
  const titulo = door ? 'RECEPCIÓN' : 'COCINA Y MONTAJE'
  const rows=grupos.filter(r=>r.activa).map(r=>door?
    line([r.id,r.grupo,r.codigo_pase||r.pase?.codigo||'Sin pase vigente',r.mesa||'Sin asignar',r.personas,r.ingresados,Math.max(r.personas-r.ingresados,0)]):
    line([r.id,r.grupo,r.menu,r.mesa||'Sin asignar',r.cobrables]))
  const header=door?'ID | Grupo | Pase vigente | Mesa | Personas | Registrados al corte | Restantes':
    'ID | Grupo | Menú | Mesa | Platos comprometidos'
  const instrucciones=door?[
    'CONTROL MANUAL DE TANDAS (asignar una sola lista maestra a recepción).',
    'Verificar que la jornada y el pase coincidan con esta lista; puede estar desactualizada.',
    'Anotar solo nuevas entradas, no reingresos. No exceder restantes sin revisión de Administración.',
    'Si una solicitud al sistema quedó sin respuesta, marcarla como DUDOSA; no registrarla otra vez sin comprobar el historial.',
    'Si no hay pase vigente, cambió la reserva, pasó medianoche o hay una diferencia: consultar Administración, no asumir autorización.',
    'N.º manual | Hora Ecuador | ID grupo / pase | Cantidad | Operador | Confirmada o DUDOSA',
    ...Array(12).fill('____ | ______ | __________________ | ____ | __________ | __________________')
  ]:[
    'CONTROL MANUAL DE CAMBIOS (una lista maestra a cargo de Cocina).',
    'Mantener platos comprometidos al corte. No reducirlos ni aceptar ampliaciones por inferencia.',
    'Registrar cambios comunicados por Administración y cotejarlos al restablecer el servicio.',
    'Hora Ecuador | ID grupo | Cambio / cantidad | Autorizó | Operador',
    ...Array(8).fill('______ | _______ | ______________________ | __________ | __________')
  ]
  return ['RANCHO FLOR MARÍA · '+titulo+' · CONTINGENCIA','Jornada: '+fecha,
    'Última consulta al servidor (Ecuador): '+fechaHora(generadoEn),
    'Uso interno. Lista de respaldo; no es un pase ni una autorización de pagos.',
    '',header,...rows,'',...instrucciones,'','Al recuperar conexión: cotejar los registros ya guardados y las anotaciones manuales; registrar únicamente lo faltante bajo revisión de Administración. Conservar evidencia según el procedimiento interno.'].join('\n')
}
