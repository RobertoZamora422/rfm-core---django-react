import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { CalendarDays, RefreshCw, Plus } from 'lucide-react'
import { apiClient } from '../../services/apiClient'
import { useAuth } from '../../hooks/useAuth'
import { rolUsuario } from '../../operaciones/roles'
import { hoyEcuador, shift, dateLabel } from '../../operaciones/fechas'
import { useAutoRefresh } from '../../hooks/useAutoRefresh'
import { getApiErrorMessage } from '../../utils/apiErrors'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Modal } from '../../components/ui/Modal'
import { PageHeader } from '../../components/ui/PageHeader'
import { ComprobanteDialog } from './ComprobanteDialog'
import { PaseDialog } from './PaseDialog'
import { ValidarPase } from './ValidarPase'
import { ExtractoDialog } from './ExtractoDialog'
import { CorteFinanciero } from './CorteFinanciero'
import { listaContingencia } from './contingencia'
import './operaciones.css'

const banks = ['Pichincha','Guayaquil','Pacífico','Produbanco','Austro','Efectivo']
const editions = ['Institucional','Navideña','Día de la Madre','San Valentín','Corporativa','Especial']
const currency = n => new Intl.NumberFormat('es-EC',{style:'currency',currency:'USD'}).format(n/100)
const money = n => Math.round(Number(n)*100)
const textField = (name,label,value='',type='text',required=true,extra={}) => ({name,label,value,type,required,...extra})
const checkbox = (name,label) => ({name,label,type:'checkbox',value:false})
const numberField = (name,label,value,min=1,max=32767,step=1) => textField(name,label,value,'number',true,{min,max,step})
const selectField = (name,label,options,value=options[0]?.value??options[0]??'') => ({name,label,options,value,type:'select',required:true})
const endpoint = fecha => '/operaciones/jornadas/'+fecha+'/'
const pendingLabel = s => ({sin_cupo:'En revisión: abono pendiente por la antigua regla de cupo. Puede aplicarse si corresponde.',fecha_pasada:'La jornada ya pasó; revisa el pago.',requiere_autorizacion_pago_total_y_cocina:'Para hoy se requiere autorización de administración, cocina y pago completo.',requiere_cocina:'Falta la autorización de cocina.',ya_aplicado:'Este movimiento ya estaba aplicado.',requiere_revision_bancaria:'Pago en revisión: los datos no coinciden con el extracto. No se aplicó el abono.'})[s]

const alertaOcupacion = o => {
  if (!o || !['prevista','posible'].includes(o.estado)) return ''
  const seguro=o.estado==='prevista', cantidad=seguro?o.pico_previsto:o.pico_posible
  const momento=seguro?o.momento_previsto:o.momento_posible
  return `Advertencia: ${cantidad} personas ${seguro?'previstas simultáneamente':'podrían coincidir'}${momento?' el '+momento.slice(8,10)+'/'+momento.slice(5,7)+' a las '+momento.slice(11,16):''} (referencia: ${o.umbral}). Revisar con Administración; no bloquea reservas.`
}

function FormDialog({ spec, busy, failure, close, submit }) {
  const [draft,setDraft]=useState(()=>Object.fromEntries((spec?.fields??[]).map(f=>[f.name,f.value])))
  const [preview,setPreview]=useState(null)
  useEffect(()=>{
    const n=Number(draft.personas)
    if(!spec?.preview||!Number.isInteger(n)||n<1||n>32767)return
    let cancelled=false
    const timer=window.setTimeout(async()=>{
      try {
        const res=await apiClient.get(spec.preview.base,{params:{previsualizar:'1',personas:n,
          ...(draft.hora?{hora:draft.hora}:{}),...(draft.hora_fin?{hora_fin:draft.hora_fin}:{}),
          ...(spec.preview.reserva?{reserva:spec.preview.reserva}:{})}})
        if(!cancelled)setPreview(res.data)
      }catch{if(!cancelled)setPreview(null)}
    },250)
    return ()=>{cancelled=true;window.clearTimeout(timer)}
  },[spec,draft.personas,draft.hora,draft.hora_fin])
  return <Modal isOpen={Boolean(spec)} onClose={close} title={spec?.title??''}>
    {spec && <form className="op-form" onChange={e=>{if(spec.preview&&['personas','hora','hora_fin'].includes(e.target.name)){setPreview(null);setDraft(d=>({...d,[e.target.name]:e.target.value}))}}} onSubmit={e=>{
      e.preventDefault()
      const data = new FormData(e.currentTarget)
      const values = Object.fromEntries(spec.fields.map(f=>[f.name,f.type==='checkbox'?data.has(f.name):data.get(f.name)]))
      submit(values)
    }}>
      {spec.note && <p className="op-note">{spec.note}</p>}
      {spec.fields.map(f=><label className={f.type==='checkbox'?'op-check':'field'} key={f.name}>
        {f.type!=='checkbox' && <span className="field__label">{f.label}</span>}
        {f.type==='select'? <select className="field__control" name={f.name} defaultValue={f.value} required={f.required}>
          {f.options.map(o=><option key={o.value??o} value={o.value??o}>{o.label??o}</option>)}
        </select>: f.type==='checkbox'? <><input name={f.name} type="checkbox" defaultChecked={f.value} required={f.required}/><span>{f.label}</span></>:
          <input className="field__control" name={f.name} type={f.type} required={f.required} defaultValue={f.value??''} min={f.min} max={f.max} step={f.step} autoComplete="off"/>}
      </label>)}
      {alertaOcupacion(preview)&&<div className="op-capacity-alert" aria-live="polite">{alertaOcupacion(preview)}</div>}
      {failure&&<p className="op-error" role="alert">{failure}</p>}
      <Button type="submit" isLoading={busy}>{spec.button??'Guardar'}</Button>
    </form>}
  </Modal>
}

export function OperacionesPage({tab, title, fecha, onFechaChange}){
  const { user } = useAuth()
  const role = rolUsuario(user)
  const admin = role==='administracion'
  const cash = admin || role==='caja'
  const service = admin || role==='servicio'
  const door = admin || role==='puerta'
  const cashView = cash && ['Agenda','Caja'].includes(tab)
  const attentionView = role === 'atencion' && tab === 'Agenda'
  const [filter,setFilter] = useState('todos')
  const [data,setData]=useState(null)
  const [week,setWeek]=useState(null)
  const [movs,setMovs]=useState([])
  const [creditos,setCreditos]=useState([])
  const [bankDialog,setBankDialog]=useState('')
  const [paseAbierto,setPaseAbierto]=useState(null)
  const [query,setQuery]=useState('')
  const [error,setError]=useState('')
  const [status,setStatus]=useState('')
  const [spec,setSpec]=useState(null)
  const [failure,setFailure]=useState('')
  const [busy,setBusy]=useState(false)
  const setFecha = value => { setQuery(''); setFilter('todos'); onFechaChange(value) }
  const seq=useRef(0), submitLock=useRef(false)
  const invalidate = useCallback(()=>{ seq.current += 1 },[])
  const load = useCallback(async()=>{
    const id=++seq.current
    try {
      const [w,d,m,b]=await Promise.all([apiClient.get('/operaciones/semana/',{params:{fecha}}),apiClient.get(endpoint(fecha)),
        cashView?apiClient.get('/operaciones/movimientos/'):Promise.resolve({data:[]}),
        cashView&&tab==='Caja'?apiClient.get('/operaciones/extractos/'):Promise.resolve({data:[]})])
      if(id===seq.current){setWeek(w.data);setData(d.data);setMovs(m.data);setCreditos(Array.isArray(b.data)?b.data:[]);setError('')}
    } catch(e){if(id===seq.current)setError(getApiErrorMessage(e))}
  },[fecha,cashView,tab])
  useEffect(()=>{
    const t=window.setTimeout(load,0)
    return ()=>{window.clearTimeout(t);invalidate()}
  },[load,invalidate])
  useAutoRefresh(load,{intervalMs:45000})
  const active=data?.fecha===fecha ? data:null
  const groups=(active?.grupos??[]).filter(r=>r.activa)
  const canceled=(active?.grupos??[]).filter(r=>!r.activa)
  const shown=groups.filter(r=> {
    const matches=[r.grupo,r.codigo,r.codigo_pase,r.pase?.codigo,r.mesa,r.responsable].join(' ').toLowerCase().includes(query.toLowerCase().trim())
    return matches && (filter==='todos' || (filter==='saldo'&&r.saldo>0)
      || (filter==='vencidos'&&r.vencido) || (filter==='ficha'&&r.faltantes?.length>0)
      || (filter==='avisos'&&r.avisos?.length>0))
  })
  const total=key=>groups.reduce((n,r)=>n+(r[key]??0),0)
  const hoy=week?.hoy??hoyEcuador()
  const base=endpoint(fecha)
  const groupUrl=(r,action)=>base+'grupos/'+r.id+'/'+action+'/'
  function open(s){setFailure('');setStatus('');setSpec(s)}
  const post=(url,body)=>apiClient.post(url,body)
  const simple=(title,url,fields,note,convert=v=>v,preview=null)=>open({title,fields,note,preview,run:v=>post(url,convert(v))})
  const close=()=>{if(!submitLock.current)setSpec(null)}
  async function submit(values){
    if(submitLock.current||!spec)return
    submitLock.current=true
    setBusy(true);setFailure('')
    try{
      const res=await spec.run(values)
      setSpec(null)
      const warning=alertaOcupacion(res?.data?.ocupacion)
      setStatus(pendingLabel(res?.data?.resultado)??('Operación guardada correctamente.'+(warning?' '+warning:'')))
      await load()
    }catch(e){setFailure(getApiErrorMessage(e))}
    finally{submitLock.current=false;setBusy(false)}
  }
  function config(){
    open({title:'Configurar jornada',fields:[numberField('umbral_alerta','Umbral de advertencia simultánea (personas)',active?.umbral_alerta??250),selectField('edicion','Edición del pase',editions,active?.edicion??(fecha.slice(5,7)==='12'?'Navideña':'Institucional'))],
      note:'Este valor es una referencia operativa para administración, no un aforo máximo ni un bloqueo de reservas.',
      run:v=>apiClient.put(base,{umbral_alerta:Number(v.umbral_alerta),edicion:v.edicion})})
  }
  const unassigned = movs.filter(m=>m.verificado&&!m.discrepancia&&m.aplicable!==false)
  const options=unassigned.map(m=>({value:m.id,label:currency(m.valor)+' · '+m.pagador+' · '+m.cuenta+' '+m.referencia}))
  function capture(){setBankDialog('comprobante');setStatus('')}
  function correction(m){
    simple('Corregir comprobante pendiente','/operaciones/movimientos/'+m.id+'/corregir/',[
      selectField('cuenta','Cuenta receptora',banks,m.cuenta),textField('referencia','Referencia bancaria',m.referencia),
      textField('fecha','Fecha del ingreso',m.fecha,'date'),textField('pagador','Pagador',m.pagador),
      numberField('valor','Importe ($)',m.valor/100,.01,1000000,.01),textField('motivo','Motivo de la corrección (mínimo 8 caracteres)')],
      m.verificado&&m.discrepancia?'Solo Administración puede corregir este pago no aplicado; los datos deben coincidir exactamente con el extracto. Se conserva la corrección auditada.':'Únicamente se pueden corregir comprobantes que todavía no se han verificado.',
      v=>({...v,valor:money(v.valor)}))
  }
  function capturarCredito(c){
    simple('Registrar ingreso del extracto','/operaciones/extractos/'+c.id+'/capturar/',[
      textField('pagador','Nombre de quien pagó',c.pagador)],
      currency(c.valor)+' · '+c.cuenta+' · '+c.referencia+' · '+c.fecha+'. Quedará disponible para aplicar a una reserva.',
      v=>({...v,jornada_sugerida:fecha}))
  }
  function bankSaved(msg){setBankDialog('');setStatus(msg);load()}
  function verify(m){
    simple('Verificar '+currency(m.valor),'/operaciones/movimientos/'+m.id+'/verificar/',[
      {...checkbox('aceptado','Comprobé que el dinero ingresó a la cuenta indicada.'),required:true}],
      m.pagador+' · '+m.cuenta+' · '+m.referencia)
  }
  function reserve(){
    simple('Confirmar grupo',base+'confirmar/',[
      selectField('movimiento','Primer abono verificado',options),
      textField('grupo','Nombre del grupo (opcional)','','text',false),textField('responsable','Responsable'),
      textField('telefono_contacto','Celular del responsable (opcional; vincula o crea la persona en CORE)','','tel',false),
      numberField('personas','Personas',1),textField('hora','Hora aproximada de llegada','','time',false),
      textField('hora_fin','Hora prevista de salida (opcional)','','time',false),
      textField('menu','Menú','Cena'),numberField('tarifa','Precio por persona ($)',21,0.01,10000,0.01),
      ...(fecha===hoy||active?.cierre?[checkbox('cocina','Cocina y montaje confirmaron disponibilidad')]:[]),
      ...(fecha===hoy?[checkbox('autorizacion','Administración autorizó la reserva para hoy')]:[])
    ],'Si los grupos podrían coincidir por encima del umbral, se mostrará una advertencia sin bloquear. Una salida anterior a la llegada corresponde al día siguiente.',
    v=>({...v,movimiento:Number(v.movimiento),personas:Number(v.personas),tarifa:money(v.tarifa),hora:v.hora||null,hora_fin:v.hora_fin||null}),{base})
  }
  function abonar(r){
    simple('Aplicar abono a '+r.grupo,groupUrl(r,'abonar'),[selectField('movimiento','Movimiento verificado',options)],
      'Saldo actual '+currency(r.saldo),v=>({movimiento:Number(v.movimiento)}))
  }
  function edit(r){
    simple('Editar '+r.grupo,groupUrl(r,'editar'),[
      textField('grupo','Grupo',r.nombre_grupo,'text',false),textField('responsable','Responsable',r.responsable),
      textField('telefono_contacto','Celular del responsable (opcional)',r.telefono_contacto??'','tel',false),
      numberField('personas','Personas',r.personas),textField('hora','Hora aproximada de llegada',r.hora?.slice(0,5)??'','time',false),
      textField('hora_fin','Hora prevista de salida (opcional)',r.hora_fin?.slice(0,5)??'','time',false),
      ...(active.cierre?[checkbox('cocina','Cocina autorizó este aumento, si corresponde')]:[]),
      textField('identificacion','Cédula o RUC',r.identificacion,'text',false),
      textField('nombres_factura','Nombres o razón social',r.nombres_factura,'text',false),
      textField('direccion_factura','Dirección',r.direccion_factura,'text',false),
      textField('telefono_factura','Teléfono',r.telefono_factura,'tel',false),
      textField('correo_factura','Correo',r.correo_factura,'email',false),
    ],active.cierre?'Cocina cerrada: las bajas no reducen los cubiertos previamente comprometidos.':'Cocina abierta: una baja aceptada recalcula el valor.',
      v=>({...v,revision:r.revision,personas:Number(v.personas),hora:v.hora||null,hora_fin:v.hora_fin||null}),{base,reserva:r.id})
  }
  function enter(r){
    const intento=crypto.randomUUID?.()??Array.from(crypto.getRandomValues(new Uint8Array(16)),(v,i)=>((i===6?(v&15)|64:i===8?(v&63)|128:v).toString(16).padStart(2,'0'))).join('').replace(/^(........)(....)(....)(....)/,'$1-$2-$3-$4-')
    simple('Ingreso · '+r.grupo,groupUrl(r,'entrada'),[
      numberField('cantidad','Personas que ingresan ahora',1,1,r.personas-r.ingresados)],
      (r.personas-r.ingresados)+' puestos por ingresar. Los reingresos no cuentan de nuevo.',
      v=>({intento,cantidad:Number(v.cantidad)}))
  }
  function printList(){
    const text=listaContingencia({tab,fecha,grupos:groups,generadoEn:active.generado_en})
    const url=URL.createObjectURL(new Blob([text],{type:'text/plain;charset=utf-8'}))
    const a=document.createElement('a');a.href=url;a.download='RFM-'+tab+'-'+fecha+'.txt';a.click();window.setTimeout(()=>URL.revokeObjectURL(url),1000)
  }
  return <div className="page-stack op-page">
    <PageHeader title={title} description={({Agenda:'Jornadas, reservas y grupos confirmados',Caja:'Abonos, saldos y conciliación bancaria',Servicio:'Cantidad de platos, mesas y cierre de cocina',Puerta:'Control de ingresos y grupos previstos'})[tab]}
      actions={<Button variant="secondary" icon={RefreshCw} onClick={load}>Actualizar</Button>}/>
    <Card className="op-calendar">
      <div className="op-date">
        <label className="field"><span className="field__label">Jornada seleccionada</span><input aria-label="Fecha de jornada" type="date" className="field__control" value={fecha} min="2000-01-01" max="2100-12-31" onChange={e=>{if(e.target.value)setFecha(e.target.value)}}/></label>
        <div className="op-calendar__actions"><Button variant="ghost" aria-label="Semana anterior" onClick={()=>setFecha(shift(fecha,-7))}>Anterior</Button>
          <Button variant="secondary" disabled={fecha===hoy} onClick={()=>setFecha(hoy)}>Hoy</Button>
          <Button variant="ghost" aria-label="Semana siguiente" onClick={()=>setFecha(shift(fecha,7))}>Siguiente</Button></div>
      </div>
      <div className="op-week" aria-label="Semana de jornadas">{week?.dias.map(d=><button key={d.fecha} type="button"
        aria-label={dateLabel(d.fecha,{weekday:'long',day:'numeric',month:'long'})+', '+d.grupos+' grupos, '+d.personas+' personas'}
        aria-pressed={fecha===d.fecha} className={fecha===d.fecha?'active':''} onClick={()=>setFecha(d.fecha)}>
        <small>{dateLabel(d.fecha,{weekday:'short'})}</small><strong>{d.fecha.slice(-2)}</strong><span>{d.grupos} grupos</span>
        <small className="op-week__guests">{d.personas??0} pers.</small>
        {cashView&&d.por_revisar>0&&<small>{d.por_revisar} por revisar</small>}
        {cashView&&d.pagos_disputados>0&&<small className="op-week-alert">{d.pagos_disputados} pagos en revisión</small>}
        {d.ocupacion?.estado && d.ocupacion.estado!=='normal'&&<small className="op-week-alert">Revisar coincidencia</small>}</button>)}</div>
    </Card>
    {error&&<p className="op-error" role="alert">{error} <button onClick={load}>Reintentar</button></p>}
    {status&&<p className="op-note" role="status">{status}</p>}
    {tab==='Puerta'&&door&&<ValidarPase despues={load}/>}
    {paseAbierto&&<PaseDialog key={paseAbierto.id} pase={paseAbierto} close={()=>setPaseAbierto(null)}/>}
    {cash&&tab==='Caja'&&<Card>
      <div className="op-line"><h2>Comprobantes sin aplicar</h2><div className="op-actions"><Button variant="secondary" onClick={()=>{setStatus('');setBankDialog('extracto')}}>Importar extracto</Button><Button icon={Plus} onClick={capture}>Registrar comprobante</Button></div></div>
      {!movs.length&&<p>No hay comprobantes pendientes.</p>}
      {movs.map(m=><div className="op-row" key={m.id}><div><strong>{currency(m.valor)} · {m.pagador}</strong><small>{m.cuenta} · {m.referencia} · {m.fecha}</small><small>{m.discrepancia?'Discrepancia bancaria · no aplicable':pendingLabel(m.observacion)??(m.verificado?(m.verificacion==='extracto'?'Conciliado con extracto · por aplicar':'Verificado manualmente · por aplicar'):'Pendiente de verificación')}</small></div>{(!m.verificado||(admin&&m.discrepancia))&&<div className="op-actions"><Button variant="ghost" onClick={()=>correction(m)}>Corregir</Button>{!m.verificado&&!m.discrepancia&&<Button variant="secondary" onClick={()=>verify(m)}>Verificar</Button>}</div>}</div>)}
    </Card>}
    {cash&&tab==='Caja'&&<Card>
      <div className="op-line"><h2>Conciliación bancaria</h2><small>Últimos 200 créditos importados</small></div>
      <div className="op-metrics"><div><small>Sin comprobante</small><strong>{creditos.filter(c=>c.estado==='sin_comprobante').length}</strong></div><div><small>Conciliados</small><strong>{creditos.filter(c=>c.estado==='conciliado').length}</strong></div><div><small>Discrepancias</small><strong>{creditos.filter(c=>c.estado==='conflicto').length}</strong></div></div>
      {!creditos.length&&<p>Aún no se han importado créditos bancarios.</p>}
      {creditos.map(c=><div className="op-row" key={c.id}><div><strong>{currency(c.valor)} · {c.cuenta}</strong><small>{c.fecha} · {c.referencia}{c.pagador?' · '+c.pagador:''}</small><small className={c.estado==='conflicto'?'op-conflict':''}>{({sin_comprobante:'Falta registrar comprobante',conciliado:'Coincidencia exacta',conflicto:'Fecha o importe no coincide: requiere revisión',pendiente:'Pendiente de conciliación'})[c.estado]}</small></div>
        {c.estado==='sin_comprobante'&&<Button variant="secondary" onClick={()=>capturarCredito(c)}>Registrar ingreso</Button>}</div>)}
    </Card>}
    {bankDialog==='comprobante'&&<ComprobanteDialog hoy={hoy} fecha={fecha} close={()=>setBankDialog('')} saved={bankSaved}/>}
    {bankDialog==='extracto'&&<ExtractoDialog close={()=>setBankDialog('')} saved={d=>bankSaved(d.nuevos+' créditos nuevos · '+d.repetidos+' repetidos · '+d.vinculados+' vinculados · '+d.conflictos+' discrepancias · '+d.sin_comprobante+' sin comprobante.')}/>}
    {!active&&!error&&<p>Cargando jornada…</p>}
    {active&&!active.configurada&&<Card><h2>{dateLabel(fecha)}</h2><p>Aún no se ha configurado esta jornada.</p>{admin&&<Button icon={CalendarDays} onClick={config}>Configurar jornada</Button>}</Card>}
    {active?.configurada&&<>
      <Card className="op-summary">
        <div className="op-line"><h2>{dateLabel(fecha)}</h2>{admin&&<Button variant="secondary" onClick={config}>Configurar</Button>}</div>
        <div className="op-metrics"><div><small>Grupos confirmados</small><strong>{groups.length}</strong></div><div><small>Personas previstas</small><strong>{active.personas}</strong></div>
          <div><small>{tab==='Puerta'?'Ingresaron':'Pico simultáneo posible'}</small><strong>{tab==='Puerta'?total('ingresados'):active.ocupacion?.pico_posible??'—'}</strong></div>
          {cash&&['Agenda','Caja'].includes(tab)&&<><div><small>{active.conflictos_aplicados?.length?'Cobros registrados':'Cobrado'}</small><strong>{currency(total('pagado'))}</strong></div><div><small>Por cobrar</small><strong>{currency(total('saldo'))}</strong></div></>}
          {tab==='Servicio'&&<div><small>Platos comprometidos</small><strong>{total('cobrables')}</strong></div>}</div>
        {tab!=='Puerta'&&active.ocupacion&&<div className="op-occupancy-detail"><small>Referencia de advertencia: {active.ocupacion.umbral} personas simultáneas.</small>{active.ocupacion.grupos_horario_incompleto>0&&<small>{active.ocupacion.grupos_horario_incompleto} grupo(s) con horario incompleto. La coincidencia es estimada; confirma entradas y salidas.</small>}</div>}
      </Card>
      {alertaOcupacion(active.ocupacion)&&<div className="op-capacity-alert" role="alert">{alertaOcupacion(active.ocupacion)}</div>}
      <Card>
        <div className="op-line"><h2>{tab==='Puerta'?'Recepción':tab==='Servicio'?'Cocina y montaje':'Grupos confirmados'}</h2>
          <div className="op-actions">
          {cashView&&<>{tab==='Agenda'&&<Button variant="secondary" onClick={capture}>Registrar comprobante</Button>}<Button disabled={!options.length} icon={Plus} onClick={reserve}>Confirmar grupo</Button></>}
          {service&&tab==='Servicio'&&!active.cierre&&<Button onClick={()=>simple('Cerrar cocina',base+'cerrar/',[{...checkbox('ok','Revisé las cantidades de todos los grupos.'),required:true}],'Se guarda quién cerró y se conservan los cubiertos comprometidos después de una baja.')}>Cerrar cocina</Button>}
          {['Servicio','Puerta'].includes(tab)&&<Button variant="secondary" onClick={printList}>Lista de respaldo</Button>}
          </div></div>
        {tab==='Servicio'&&<p className="op-note">{active.cierre?'Lista de cocina cerrada':'Lista de cocina abierta'}</p>}
        {tab==='Puerta'&&fecha!==hoy&&<p className="op-note">Puedes consultar esta lista. El registro de entradas se habilita el día de la cena.</p>}
        <div className="op-group-filters">
          <input aria-label="Buscar grupo o código" className="field__control op-search" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Buscar grupo, mesa o código"/>
          {(cashView||attentionView)&&<label className="field"><span className="field__label">Mostrar</span>
            <select aria-label="Filtrar grupos" className="field__control" value={filter} onChange={e=>setFilter(e.target.value)}>
              <option value="todos">Todos ({groups.length})</option>
              {cashView&&<><option value="saldo">Saldo pendiente ({groups.filter(r=>r.saldo>0).length})</option><option value="vencidos">Saldo vencido ({groups.filter(r=>r.vencido).length})</option></>}
              <option value="ficha">Ficha incompleta ({groups.filter(r=>r.faltantes?.length>0).length})</option>
              <option value="avisos">Mensajes pendientes ({groups.filter(r=>r.avisos?.length>0).length})</option>
            </select></label>}
        </div>
        {!shown.length&&<p>No hay grupos coincidentes.</p>}
        {shown.map(r=><article className="op-row op-group" key={r.id}>
          <div className="op-group-main"><strong>{r.grupo}</strong><small>{r.hora?.slice(0,5)??'Sin hora'}{r.hora_fin?' – '+r.hora_fin.slice(0,5)+(r.hora_fin<r.hora?' (+1 día)':''):''} · {r.personas} personas · Mesa {r.mesa||'por asignar'}</small>
            {tab==='Puerta'&&<><small>{r.codigo_pase||r.pase?.codigo?'Pase '+(r.codigo_pase||r.pase?.codigo):'Sin pase vigente · ID interno '+r.id}</small><progress value={r.ingresados} max={r.personas}/><small>{r.ingresados} dentro · faltan {r.personas-r.ingresados}</small></>}
            {tab==='Servicio'&&<small>{r.menu} · {r.cobrables} platos</small>}
            {(cashView||attentionView)&&<><small>Responsable: {r.responsable||'Por confirmar'}</small><div className="op-statusbar">
              {cashView&&<span className={'op-pill '+(r.saldo||r.discrepancia_bancaria?'op-pill--warning':'')}>{r.discrepancia_bancaria?'Pago en revisión':r.saldo?currency(r.saldo)+' pendiente':r.a_favor?currency(r.a_favor)+' a favor':'Pagado'}</span>}
              <span className={'op-pill '+(r.faltantes?.length?'op-pill--warning':'')}>{r.faltantes?.length?'Ficha incompleta':'Ficha completa'}</span>
              {r.vencido&&cashView&&<span className="op-pill op-pill--warning">Saldo vencido</span>}
            </div>
            {r.faltantes?.length>0&&<small>Por completar: {r.faltantes.join(', ')}</small>}
            {cashView&&<><small>{currency(r.total)} total · {currency(r.pagado)} {r.discrepancia_bancaria?'registrado (en revisión)':'pagado'}</small>
              {r.pagos?.map(p=><small key={p.id}>{currency(p.valor)} · {p.pagador} · {p.cuenta} · {p.referencia}{p.discrepancia?' · En revisión bancaria':''}</small>)}</>}
            <small>{r.pase?"Pase vigente · v"+r.pase.version:"Pase pendiente de ficha completa"}</small></>}
          </div>
          <div className="op-actions">
            {cash&&['Agenda','Caja'].includes(tab)&&<><Button variant="secondary" onClick={()=>edit(r)}>Editar</Button><Button variant="ghost" disabled={!options.length} onClick={()=>abonar(r)}>Aplicar abono</Button></>}
            {['Agenda','Caja'].includes(tab)&&r.pase&&fecha>=hoy&&<Button variant="secondary" onClick={()=>setPaseAbierto(r.pase)}>Ver pase</Button>}
            {['Agenda','Caja'].includes(tab)&&r.avisos?.length>0&&<Link className="button button--ghost" to={'/operaciones/mensajes?grupo='+r.id+'&fecha='+fecha}>Mensajes ({r.avisos.length})</Link>}
            {admin&&tab==='Agenda'&&<><Button variant="ghost" onClick={()=>simple('Reprogramar '+r.grupo,groupUrl(r,'trasladar'),[textField('nueva','Nueva jornada',shift(fecha,1),'date'),textField('motivo','Acuerdo con el responsable')],'Se conserva el abono y se actualiza el pase.')}>Reprogramar</Button><Button variant="ghost" onClick={()=>simple('Cancelar '+r.grupo,groupUrl(r,'cancelar'),[textField('motivo','Acuerdo de cancelación')],'El abono queda registrado como retenido. El pase se invalida.')}>Cancelar</Button></>}
            {tab==='Servicio'&&service&&<Button variant="secondary" onClick={()=>simple('Mesas de '+r.grupo,groupUrl(r,'mesas'),[textField('mesa','Mesa o ubicación',r.mesa,'text',false)])}>Asignar mesa</Button>}
            {tab==='Puerta'&&door&&<><Button disabled={fecha!==hoy||r.ingresados===r.personas} onClick={()=>enter(r)}>Registrar entrada</Button>
              {r.tandas?.length>0&&<Button variant="ghost" onClick={()=>simple('Corregir tanda',groupUrl(r,'corregir')+r.tandas.at(-1).id+'/',[textField('motivo','Motivo de corrección')],'La última tanda de '+r.tandas.at(-1).cantidad+' personas quedará anulada.')}>Corregir última</Button>}</>}
          </div>
        </article>)}
      </Card>
      {cash&&canceled.length>0&&['Agenda','Caja'].includes(tab)&&<Card><h2>Cancelaciones</h2>{canceled.map(r=><p key={r.id}>{r.grupo} · {currency(r.pagado)} retenidos</p>)}</Card>}
      {cashView&&tab==='Caja'&&<CorteFinanciero key={fecha} fecha={fecha} admin={admin} actualizacion={active}/>}
      {admin&&tab==='Caja'&&<Card>
        <div className="op-line"><h2>Gastos de jornada</h2><Button variant="secondary" onClick={()=>simple('Registrar gasto compartido',base+'gasto/',[textField('clave','Referencia única del gasto'),textField('concepto','Concepto'),numberField('valor','Valor ($)','',0.01,1000000,0.01)],'Ejemplo: una sola referencia para el DJ de la jornada.',v=>({...v,valor:money(v.valor)}))}>Agregar gasto</Button></div>
        {active.gastos?.map(g=><p key={g.clave}>{g.concepto} · {currency(g.valor)}</p>)}
        <hr/><h2>Conciliación con RFM CORE</h2><p>{active.conciliada?'Jornada incluida en el consolidado.':({discrepancia_bancaria:'Jornada excluida: existe un pago aplicado con discrepancia bancaria.',revision_anterior_sin_huella:'La revisión anterior requiere validarse de nuevo con el registro verificable.',datos_cambiaron:'Los datos cambiaron desde la revisión; vuelve a cotejarlos.'})[active.motivo_revision]??'Pendiente de verificar que no duplique contratos y costos ya registrados.'}</p>
        {active.conflictos_aplicados?.map(c=><p className="op-error" key={c.movimiento_id}>{c.grupo} · {currency(c.valor)} · {c.cuenta} · {c.referencia}. Requiere revisión administrativa del pago aplicado; no se modifica automáticamente.</p>)}
        {active.contratos_core?.map(c=><p key={c.id}>Contrato #{c.id} · {c.nombre} · {currency(Number(c.valor)*100)} · {c.estado}</p>)}
        {active.costos_core?.map(c=><p key={c.id}>Costo directo CORE · Contrato #{c.contrato} · {c.concepto} · {currency(Number(c.valor)*100)}</p>)}
        {active.gastos_core?.map(c=><p key={c.id}>Gasto adicional CORE · {c.concepto} · {currency(Number(c.valor)*100)}</p>)}
        <Button variant="secondary" onClick={()=>simple('Revisar consolidación',base+'conciliar/',[selectField('incluir','Incluir en el consolidado',[...(!active.conflictos_aplicados?.length?[{value:'true',label:'Sí, verifiqué que no duplica CORE'}]:[]),{value:'false',label:'No, conservar separado'}],active.conciliada?'true':'false'),textField('nota','Evidencia de revisión',active.nota_conciliacion??'')], 'Coteja contratos, costos y gastos existentes. Si cambian los datos, será necesario revisar nuevamente.',v=>({...v,incluir:v.incluir==='true',huella_revision:active.huella_revision??''}))}>Revisar jornada</Button>
      </Card>}
    </>}
    <FormDialog key={spec?.title??'closed'} spec={spec} busy={busy} failure={failure} close={close} submit={submit}/>
  </div>
}
