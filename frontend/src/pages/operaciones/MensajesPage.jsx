import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { AlertCircle, CheckCircle2, Copy, MessageCircle, RefreshCw, Send } from 'lucide-react'
import { apiClient } from '../../services/apiClient'
import { useAutoRefresh } from '../../hooks/useAutoRefresh'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { PageHeader } from '../../components/ui/PageHeader'
import { getApiErrorMessage } from '../../utils/apiErrors'
import { dateLabel } from '../../operaciones/fechas'
import { enlaceWhatsapp } from './enlaceWhatsapp'
import { PaseDialog } from './PaseDialog'
import { MetaEnsayoPanel } from './MetaEnsayoPanel'
import './mensajes.css'

const nombres={confirmacion:'Confirmación de reserva',abono:'Abono recibido',datos:'Solicitud de datos',cambio:'Actualización de reserva',recordatorio:'Recordatorio de saldo',pase:'Pase digital'}
const formato=n=>new Intl.NumberFormat('es-EC',{style:'currency',currency:'USD'}).format(n/100)
const urlGrupo=(m)=>'/operaciones/agenda?fecha='+m.fecha


export function MensajesPage(){
  const [params,setParams]=useSearchParams()
  const grupo=params.get('grupo')
  const [bandeja,setBandeja]=useState(null),[vista,setVista]=useState('pendientes')
  const [busqueda,setBusqueda]=useState(''),[tipo,setTipo]=useState('todos')
  const [error,setError]=useState(''),[estado,setEstado]=useState(''),[ocupado,setOcupado]=useState(null)
  const [confirmar,setConfirmar]=useState(null)
  const [paseAbierto,setPaseAbierto]=useState(null)
  const seq=useRef(0), lock=useRef(false)
  const cargar=useCallback(async()=>{
    const id=++seq.current
    try{
      const response=await apiClient.get('/operaciones/mensajes/')
      if(id===seq.current){setBandeja(response.data);setError('')}
    }catch(e){if(id===seq.current)setError(getApiErrorMessage(e))}
  },[])
  const invalidar=useCallback(()=>{seq.current++},[])
  useEffect(()=>{const t=window.setTimeout(cargar,0);return()=>{window.clearTimeout(t);invalidar()}},[cargar,invalidar])
  useAutoRefresh(cargar,{intervalMs:30000})
  const ensayo=bandeja?.modo!=='asistido'
  const pendientes=bandeja?.pendientes??[], recordatorios=bandeja?.recordatorios??[], historial=bandeja?.historial??[], alertas=bandeja?.alertas??[]
  const items=vista==='historial'?historial:[...pendientes,...recordatorios.map(m=>({...m,propuesto:true}))]
  const mostrado=items.filter(m=>(!grupo||String(m.reserva_id)===grupo)&&(tipo==='todos'||m.tipo===tipo)
    && [m.grupo,m.responsable,m.telefono,nombres[m.tipo]].join(' ').toLowerCase().includes(busqueda.toLowerCase().trim()))
  const historialMsg=m=>m.estado==='simulado'?'Envío simulado':'Envío registrado manualmente'

  async function copiar(m){
    try{
      if(!navigator.clipboard) throw Error()
      await navigator.clipboard.writeText(m.texto)
      setEstado('Texto copiado.')
    }catch{setEstado('No se pudo copiar automáticamente. Selecciona y copia el texto del mensaje.')}
  }
  async function mutar(key,url,body,ok){
    if(lock.current)return
    lock.current=true;setOcupado(key);setError('');setEstado('')
    try{await apiClient.post(url,body);setConfirmar(null);setEstado(ok);await cargar()}
    catch(e){setConfirmar(null);await cargar();setError(getApiErrorMessage(e))}
    finally{lock.current=false;setOcupado(null)}
  }
  const preparar=m=>mutar('r'+m.reserva_id,'/operaciones/mensajes/recordatorio/',{reserva:m.reserva_id,firma:m.firma},'Recordatorio preparado; revisa el destinatario antes de enviarlo.')
  const registrar=m=>mutar(m.id,'/operaciones/mensajes/'+m.id+'/registrar/',{firma:m.firma,confirmado:true},ensayo?'Envío simulado, sin contactar a nadie.':'Envío registrado por el operador. No implica confirmación de entrega.')
  const limpiarGrupo=()=>{const p=new URLSearchParams(params);p.delete('grupo');setParams(p)}
  return <div className="page-stack msg-page">
    <PageHeader title="Mensajes" description="Comunicaciones de reservas confirmadas" actions={<Button variant="secondary" icon={RefreshCw} onClick={cargar}>Actualizar</Button>}/>
    {bandeja&&<div className="msg-mode"><MessageCircle size={20} aria-hidden="true"/><div><strong>{ensayo?'Modo ensayo · sin envíos reales':'Envío asistido por WhatsApp'}</strong><p>{ensayo?'Puedes probar el proceso completo con datos ficticios. No se abrirá WhatsApp.':'Revisa los textos preparados, abre el chat del responsable y registra el envío después de enviarlo.'}</p></div></div>}
    {error&&<p className="op-error" role="alert">{error} <button onClick={cargar}>Reintentar</button></p>}
    {estado&&<p className="op-note" role="status">{estado}</p>}
    {paseAbierto&&<PaseDialog key={paseAbierto.id} pase={paseAbierto} close={()=>setPaseAbierto(null)}/>}
    {!bandeja&&!error&&<p>Cargando bandeja…</p>}
    {bandeja?.administracion&&import.meta.env.MODE==='ensayo'&&<MetaEnsayoPanel/>}
    {bandeja&&<>
      <div className={"msg-totals"+(!bandeja.finanzas?" msg-totals--single":!bandeja.administracion?" msg-totals--double":"")}>
        <Card><small>Mensajes pendientes</small><strong>{bandeja.total_pendientes}</strong></Card>
        {bandeja.finanzas&&<><Card><small>Recordatorios para hoy</small><strong>{recordatorios.length+pendientes.filter(m=>m.tipo==="recordatorio").length}</strong></Card></>}
        {bandeja.administracion&&<Card><small>Saldos vencidos · revisar</small><strong>{alertas.length}</strong></Card>}
      </div>
      {alertas.length>0&&<Card className="msg-alert"><div className="msg-section-title"><AlertCircle size={21}/><h2>Revisión privada de administración</h2></div>
        <p>El saldo no se completó antes de la cena. La reserva se conserva; no se libera ningún puesto automáticamente.</p>
        {alertas.map(a=><div key={a.reserva_id} className="msg-alert-row"><div><strong>{a.grupo}</strong><small>{dateLabel(a.fecha)}</small></div><strong>{formato(a.saldo)}</strong><Link to={urlGrupo(a)}>Ver jornada</Link></div>)}
      </Card>}
      <Card className="msg-toolbar">
        <div className="msg-tabs" aria-label="Vista de mensajes">
          <button aria-pressed={vista==='pendientes'} onClick={()=>setVista('pendientes')}>Por atender ({bandeja.total_pendientes+recordatorios.length})</button>
          <button aria-pressed={vista==='historial'} onClick={()=>setVista('historial')}>Historial ({bandeja.total_historial})</button>
        </div>
        <div className="msg-filters">
          <input className="field__control" aria-label="Buscar mensajes" placeholder="Buscar grupo o responsable" value={busqueda} onChange={e=>setBusqueda(e.target.value)}/>
          <select className="field__control" aria-label="Tipo de mensaje" value={tipo} onChange={e=>setTipo(e.target.value)}>
            <option value="todos">Todos los tipos</option>{Object.entries(nombres).filter(([k])=>bandeja.finanzas||["datos","pase"].includes(k)).map(([k,v])=><option key={k} value={k}>{v}</option>)}
          </select>
        </div>
        {grupo&&<div className="msg-group-filter">Mostrando solo el grupo seleccionado <button onClick={limpiarGrupo}>Ver todos</button></div>}
      </Card>
      {mostrado.length===0&&<Card className="msg-empty"><CheckCircle2 size={30}/><h2>{vista==='historial'?'No hay envíos registrados':'No hay mensajes coincidentes'}</h2><p>{vista==='historial'?'Aquí aparecerán los mensajes después de registrar su envío.':'Los avisos se preparan al confirmar un pago o actualizar una reserva.'}</p></Card>}
      {mostrado.map(m=>{
        const key=m.propuesto?'r'+m.reserva_id:m.id
        const link=enlaceWhatsapp(m.telefono,m.texto,bandeja.modo)
        const seleccion=confirmar?.id===m.id&&!m.propuesto
        return <Card key={key} className="msg-item">
          <div className="msg-item__head"><div><span className="msg-tag">{nombres[m.tipo]??m.tipo}</span><h2>{m.grupo}</h2><p>{dateLabel(m.fecha)} · {m.responsable}</p></div><Link to={urlGrupo(m)}>Ver jornada</Link></div>
          {vista==='historial'?<p className="msg-history"><CheckCircle2 size={17}/>{historialMsg(m)} {m.resuelto_en&&'· '+new Date(m.resuelto_en).toLocaleString('es-EC',{timeZone:'America/Guayaquil'})}</p>:
          <p className="msg-recipient">{m.telefono?'Destinatario: +'+m.telefono:'Sin celular vinculado'}</p>}
          <div className="msg-preview">{m.texto}</div>
          {vista==='pendientes'&&<>
            {m.propuesto?<div className="msg-actions"><Button variant="secondary" disabled={ocupado!==null} onClick={()=>preparar(m)}>Preparar recordatorio</Button></div>:
              <>{m.bloqueo&&<p className="msg-blocked">{m.bloqueo}</p>}
              {m.pase&&<div className="msg-actions"><Button variant="secondary" onClick={()=>setPaseAbierto(m.pase)}>Ver y descargar pase · v{m.pase.version}</Button></div>}
              {m.listo&&<div className="msg-actions">
                <Button variant="secondary" icon={Copy} onClick={()=>copiar(m)}>Copiar texto</Button>
                {link&&<a href={link} target="_blank" rel="noopener noreferrer" className="button button--secondary"><MessageCircle size={17}/>Abrir WhatsApp</a>}
                <Button disabled={ocupado!==null} icon={Send} onClick={()=>setConfirmar({id:m.id,firma:m.firma})}>{ensayo?'Simular envío':'Registrar envío'}</Button>
              </div>}
              {seleccion&&<div className="msg-confirm">
                <strong>{ensayo?'¿Registrar un envío de prueba?':'¿Ya enviaste este mensaje al responsable?'}</strong>
                <p>{ensayo?'No se enviará un mensaje real ni se abrirá WhatsApp.':m.tipo==='pase'?'Confirma después de enviar el mensaje y adjuntar la imagen vigente del pase en WhatsApp.':'Confirma únicamente después de verificar el número y enviar el mensaje desde WhatsApp.'}</p>
                {confirmar.firma!==m.firma?<p className="op-error">El contenido cambió. Cierra y revisa el nuevo mensaje.</p>:
                <Button disabled={ocupado!==null} onClick={()=>registrar(m)}>{ensayo?'Sí, simular':'Sí, ya lo envié'}</Button>}
                <Button variant="ghost" onClick={()=>setConfirmar(null)}>Volver</Button>
              </div>}</>}
          </>}
        </Card>
      })}
      {bandeja.total_pendientes>pendientes.length&&vista==='pendientes'&&<p>Mostrando los primeros {pendientes.length} mensajes pendientes. Atiende estos para ver los siguientes.</p>}
      {bandeja.total_historial>historial.length&&vista==='historial'&&<p>Mostrando los últimos {historial.length} envíos de los últimos 30 días.</p>}
    </>}
  </div>
}
