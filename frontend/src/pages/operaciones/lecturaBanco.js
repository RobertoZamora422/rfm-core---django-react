import Papa from 'papaparse'

export function sinAcentos(texto){
  return String(texto).normalize('NFD').replace(/[\u0300-\u036f]/g,'').toUpperCase()
}

export function fechaISO(valor, formato='AUTO'){
  const s=String(valor??'').trim()
  let y,m,d
  const iso=s.match(/^(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?:\s+\d{1,2}:\d{2}(?::\d{2})?)?$/)
  const local=s.match(/^(\d{1,2})[-/](\d{1,2})[-/](\d{4})(?:\s+\d{1,2}:\d{2}(?::\d{2})?)?$/)
  if(iso && ['AUTO','ISO'].includes(formato)) [,y,m,d]=iso
  else if(local && ['AUTO','DMY','MDY'].includes(formato)){
    if(formato==='MDY') [,m,d,y]=local
    else [,d,m,y]=local
  } else return ''
  y=Number(y);m=Number(m);d=Number(d)
  const date=new Date(Date.UTC(y,m-1,d))
  if(y<2000||y>2100||date.getUTCFullYear()!==y||date.getUTCMonth()+1!==m||date.getUTCDate()!==d)return ''
  return date.toISOString().slice(0,10)
}

export function centavos(valor, decimal='AUTO'){
  let s=String(valor??'').normalize('NFKC').trim().replace(/^(USD|US\$|\$)\s*/i,'').trim()
  if(!s)return null
  let signo=1
  if(s.startsWith('-')){signo=-1;s=s.slice(1).trim()}
  else if(s.startsWith('+'))s=s.slice(1).trim()
  if(/^\(.*\)$/.test(s)){signo=-1;s=s.slice(1,-1)}
  if(/\s/.test(s))return null
  if(decimal==='AUTO'){
    if(/^\d+$/.test(s))decimal='.'
    else if(/^\d{1,3}(?:\.\d{3})+,\d{2}$/.test(s)||/^\d+,\d{1,2}$/.test(s))decimal=','
    else if(/^\d{1,3}(?:,\d{3})+\.\d{2}$/.test(s)||/^\d+\.\d{1,2}$/.test(s))decimal='.'
    else return null
  }
  const sep=decimal==='.'?',':'.'
  const part=s.split(decimal)
  if(part.length>2||!part[0]||part[1]!==undefined&&!/^\d{1,2}$/.test(part[1]))return null
  if(part[0].includes(sep)){
    const groups=part[0].split(sep)
    if(!/^\d{1,3}$/.test(groups[0])||groups.slice(1).some(x=>!/^\d{3}$/.test(x)))return null
    part[0]=groups.join('')
  }
  if(!/^\d+$/.test(part[0]))return null
  const v=Number(part[0])*100+Number((part[1]??'').padEnd(2,'0'))
  return Number.isSafeInteger(v)&&v<=100000000?signo*v:null
}

const bankNames={'PICHINCHA':'Pichincha','GUAYAQUIL':'Guayaquil','PACIFICO':'Pacífico','PRODUBANCO':'Produbanco','AUSTRO':'Austro'}
const unique=items=>{
  const arr=[...new Set(items.filter(Boolean))]
  return arr.length===1?arr[0]:''
}
export function leerComprobante(texto){
  const lines=String(texto??'').slice(0,30000).split(/\r?\n/).map(s=>s.trim()).filter(Boolean)
  const result={}
  const referencias=[], montos=[], fechas=[], pagadores=[], destinos=[]
  const labelDate=/^(?:FECHA(?:\s+(?:DE\s+)?(?:TRANSFERENCIA|TRANSACCION|OPERACION|PAGO|EMISION))?)(?:\s*[:.-]\s*|\s+)(.*)$/i
  function buscarSiguiente(i,value){return value.trim()||lines[i+1]||''}
  lines.forEach((line,i)=>{
    const n=sinAcentos(line)
    let m=n.match(/^(?:MONTO(?:\s+(?:TRANSFERIDO|PAGADO|DE LA TRANSFERENCIA))?|VALOR(?:\s+(?:TRANSFERIDO|PAGADO))?|IMPORTE|TOTAL(?:\s+(?:TRANSFERIDO|PAGADO))?)\s*[:.-]?\s*(.*)$/)
    if(m){
      const val=buscarSiguiente(i,m[1]).match(/^(?:USD\s*|US\$\s*|\$\s*)?(\d[\d.,]*)(?:\s*USD)?$/)
      if(val){const c=centavos(val[1]);if(c>0)montos.push(String(c))}
    }
    m=n.match(/^(?:(?:NRO|NO|NUMERO|N[°º])\.?\s*(?:DE\s+)?(?:COMPROBANTE|TRANSACCION|OPERACION|REFERENCIA)|COMPROBANTE(?:\s+(?:NRO|NO|NUMERO|N[°º])\.?)?|REFERENCIA(?:\s+BANCARIA)?|CODIGO(?:\s+DE)?\s+(?:TRANSACCION|OPERACION))\s*[:#.-]?\s*(.*)$/)
    if(m){
      const ref=buscarSiguiente(i,m[1]).replace(/\s+/g,'')
      if(/^[A-Z0-9-]{4,100}$/.test(ref)&&/\d/.test(ref))referencias.push(ref)
    }
    m=n.match(labelDate)
    if(m){
      const d=buscarSiguiente(i,m[1]).match(/\b(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{4})\b/)
      if(d)fechas.push(fechaISO(d[0]))
    }else if(/^FECHA(?:\s+(?:DE\s+)?(?:TRANSFERENCIA|TRANSACCION|OPERACION|PAGO|EMISION))?\s*:??$/.test(n)){
      const d=(lines[i+1]??'').match(/^(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{4})/)
      if(d)fechas.push(fechaISO(d[0]))
    }
    m=line.match(/^(?:Ordenante|Remitente|Pagador|Titular\s+(?:de\s+)?origen|Nombre\s+del\s+ordenante)\s*[:.-]?\s*(.*)$/i)
    if(m){
      const name=buscarSiguiente(i,m[1])
      if(name.length>=3&&name.length<=100&&/^[\p{L} .'-]+$/u.test(name))pagadores.push(name)
    }
    m=n.match(/^(?:BANCO\s+(?:DESTINO|DESTINATARIO|RECEPTOR)|ENTIDAD\s+(?:DESTINO|RECEPTORA))\s*[:.-]?\s*(.*)$/)
    if(m){
      const destino=sinAcentos(buscarSiguiente(i,m[1]))
      for(const [label,bank] of Object.entries(bankNames))if(new RegExp('\\b'+label+'\\b').test(destino))destinos.push(bank)
    }
  })
  const amount=unique(montos)
  const ref=unique(referencias), date=unique(fechas), pay=unique(pagadores), bank=unique(destinos)
  if(amount)result.valor=(Number(amount)/100).toFixed(2)
  if(ref)result.referencia=ref
  if(date)result.fecha=date
  if(pay)result.pagador=pay
  if(bank)result.cuenta=bank
  return result
}

export function leerTabla(texto){
  const r=Papa.parse(String(texto).replace(/^\uFEFF/,''),{skipEmptyLines:'greedy',delimitersToGuess:[',',';','\t','|']})
  if(r.errors.length||r.data.length<2||r.data.length>10001)throw new Error('El archivo no es un CSV válido de hasta 10.000 filas.')
  const [headers,...rows]=r.data
  if(headers.length<3||headers.length>80||rows.some(row=>row.length!==headers.length))throw new Error('La tabla debe tener encabezados y el mismo número de columnas en cada fila.')
  return {headers:headers.map(String),rows}
}

export function sugerirColumnas(headers){
  const normalized=headers.map(x=>sinAcentos(x).trim())
  const pick=regex=>{
    const indexes=normalized.flatMap((v,i)=>regex.test(v)?[String(i)]:[])
    return indexes.length===1?indexes[0]:''
  }
  return {fecha:pick(/^(FECHA|FECHA VALOR|FECHA DE TRANSACCION)$/),
    referencia:pick(/^(REFERENCIA|DOCUMENTO|NUMERO DE DOCUMENTO|COMPROBANTE|NUMERO DE TRANSACCION)$/),
    valor:pick(/^(CREDITO[S]?|ABONO[S]?|IMPORTE|MONTO|VALOR)$/),
    pagador:pick(/^(ORDENANTE|PAGADOR|REMITENTE)$/),
    tipo:pick(/^(TIPO|DEBITO\/CREDITO|NATURALEZA)$/)}
}

export function prepararCreditos(rows, map, config){
  const {decimal,formato,modo,tipos}=config
  const core=['fecha','valor','referencia']
  if(core.some(k=>map[k]==='')||new Set(core.map(k=>map[k])).size!==3)throw new Error('Asigna tres columnas diferentes para fecha, referencia e importe.')
  if(modo==='tipo'&&(map.tipo===''||core.some(k=>map[k]===map.tipo)))throw new Error('Selecciona una columna de tipo de movimiento distinta.')
  const aceptados=sinAcentos(tipos??'').split('|').map(x=>x.trim()).filter(Boolean)
  if(modo==='tipo'&&!aceptados.length)throw new Error('Indica el valor que el banco usa para identificar los créditos.')
  const creditos=[], errores=[]
  let omitidos=0
  rows.forEach((r,i)=>{
    const get=k=>String(r[Number(map[k])]??'').trim()
    if(modo==='tipo'&&!aceptados.includes(sinAcentos(get('tipo')))){omitidos++;return}
    const bruto=get('valor')
    if(modo==='columna'&&!bruto){omitidos++;return}
    const valor=centavos(bruto,decimal)
    if(valor===0||(modo==='firmado'&&valor!==null&&valor<0)){omitidos++;return}
    const fecha=fechaISO(get('fecha'),formato)
    const referencia=get('referencia').replace(/\s+/g,'').toUpperCase()
    if(valor===null||valor<1||!fecha||!referencia||referencia.length>100){
      errores.push({fila:i+2,mensaje:'Fecha, referencia o importe incorrecto; revisa el formato o la fila.'});return
    }
    const pagador=map.pagador===''?'':get('pagador')
    if(pagador.length>100){errores.push({fila:i+2,mensaje:'El nombre del ordenante excede 100 caracteres.'});return}
    creditos.push({fecha,referencia,valor,pagador})
  })
  if(creditos.length>300)throw new Error('Importa como máximo 300 créditos por operación. Divide el extracto por periodos.')
  return {creditos,omitidos,errores}
}
