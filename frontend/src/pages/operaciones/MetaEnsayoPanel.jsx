import { useCallback, useEffect, useRef, useState } from 'react'
import { CheckCircle2, FlaskConical, RefreshCw, Send } from 'lucide-react'
import { apiClient } from '../../services/apiClient'
import { Card } from '../../components/ui/Card'
import { Button } from '../../components/ui/Button'
import { getApiErrorMessage } from '../../utils/apiErrors'
import { nuevoIntento } from './codigoPase'
import './metaEnsayo.css'

const tipos={confirmacion:'Confirmación',datos:'Solicitud de datos',pase:'Pase PNG'}
const fases={procesando:'Procesando · no repetir',aceptado:'Aceptado por el transporte',sent:'Enviado',delivered:'Entregado',read:'Leído',rechazado:'Rechazado',failed:'Falló la entrega',incierto:'Incierto · revisar'}
const fmt=(v)=>v?new Date(v).toLocaleString('es-EC',{timeZone:'America/Guayaquil',dateStyle:'short',timeStyle:'short'}):'—'

export function MetaEnsayoPanel(){
  const [abierto,setAbierto]=useState(false),[estado,setEstado]=useState(null),[error,setError]=useState('')
  const [destino,setDestino]=useState(''),[seleccion,setSeleccion]=useState(null),[busy,setBusy]=useState(false)
  const [resultado,setResultado]=useState('')
  const lock=useRef(false)
  const cargar=useCallback(async()=>{
    try{
      const r=await apiClient.get('/operaciones/meta/estado/')
      setEstado(r.data);setDestino(prev=>r.data.destinatarios.some(d=>d.id===prev)?prev:r.data.destinatarios[0]?.id??'')
    }catch(e){setError(getApiErrorMessage(e))}
  },[])
  useEffect(()=>{
    if(!abierto)return
    const timer=setTimeout(cargar,0)
    return()=>clearTimeout(timer)
  },[abierto,cargar])
  useEffect(()=>{
    if(!abierto)return
    const id=setInterval(()=>{if(!lock.current)cargar()},15000)
    return()=>clearInterval(id)
  },[abierto,cargar])
  async function enviar(){
    if(lock.current||!seleccion)return
    lock.current=true;setBusy(true);setError('');setResultado('')
    try{
      const r=await apiClient.post('/operaciones/meta/enviar/',{...seleccion,confirmado:true},{timeout:45000})
      setResultado(fases[r.data.estado]??r.data.estado)
      setSeleccion(null)
    }catch(e){
      setError(getApiErrorMessage(e)+' Si no conoces el resultado, revisa el historial antes de repetir. El mismo intento no se reenvía.')
    }finally{
      await cargar();lock.current=false;setBusy(false)
    }
  }
  async function recepcion(){
    if(lock.current)return
    lock.current=true;setBusy(true);setError('');setResultado('')
    try{await apiClient.post('/operaciones/meta/simular-recepcion/',{});await cargar();setResultado('Mensaje entrante simulado y verificado.')}
    catch(e){setError(getApiErrorMessage(e))}
    finally{lock.current=false;setBusy(false)}
  }
  const contacto=estado?.destinatarios.find(d=>d.id===destino)
  const sim=estado?.modo==='simulado',habilitado=sim||estado?.modo==='sandbox'
  const sinResolver=tipo=>estado?.envios.some(e=>e.destinatario===destino&&e.tipo===tipo&&['procesando','incierto'].includes(e.estado_transporte))
  return <Card className="meta-lab">
    <div className="meta-heading"><FlaskConical size={22}/><div><h2>Laboratorio de WhatsApp</h2><p>Pruebas de conexión independientes de las conversaciones y reservas.</p></div><Button variant="secondary" onClick={()=>{setAbierto(v=>!v);setSeleccion(null)}}>{abierto?'Cerrar':'Abrir laboratorio'}</Button></div>
    {abierto&&<div className="meta-body">
      {error&&<p role="alert" className="op-error">{error}</p>}
      {resultado&&<p role="status" className="op-note">{resultado}</p>}
      {!estado?<p>Cargando estado del canal…</p>:<>
        <div className="meta-mode"><span className={'meta-pill '+(sim?'meta-pill--sim':'')}>{sim?'Simulación local':estado.modo==='sandbox'?'Número de prueba de Meta':'Conexión bloqueada'}</span>
          <Button variant="ghost" icon={RefreshCw} onClick={cargar} disabled={busy}>Actualizar estado</Button></div>
        <p>{sim?'Ningún mensaje sale de RFM. Los estados de entrega y lectura son simulados.':estado.modo==='sandbox'?'Solo destinos de prueba autorizados. Sin plantillas ni mensajes a clientes. Es necesario que el destinatario escriba primero.':'La conexión permanecerá bloqueada hasta verificar el número de prueba, el coste cero y las credenciales.'}</p>
        {habilitado&&<>
          <div className="meta-control"><label className="field"><span className="field__label">Destinatario de prueba</span><select className="field__control" value={destino} disabled={busy||!!seleccion} onChange={e=>setDestino(e.target.value)}>{estado.destinatarios.map(d=><option key={d.id} value={d.id}>{d.etiqueta}</option>)}</select></label>
            {sim&&<Button variant="secondary" disabled={busy||!!seleccion} onClick={recepcion}>Simular mensaje entrante</Button>}</div>
          <div className="meta-window">
            <strong>{contacto?.ventana_abierta?<><CheckCircle2 size={17}/> Ventana de atención abierta</>:'Esperando mensaje entrante'}</strong>
            <span>{contacto?.ultimo_recibido?'Último recibido: '+fmt(contacto.ultimo_recibido):'Aún no se ha recibido un mensaje verificado.'}</span>
            {contacto?.ventana_abierta&&<span>Disponible hasta: {fmt(contacto.cierre)}</span>}
            <span>Intentos disponibles en 24 horas: {estado.restantes}</span>
          </div>
          <div className="meta-actions">{Object.entries(tipos).map(([tipo,etiqueta])=><Button key={tipo} variant="secondary" icon={Send}
            disabled={busy||!contacto?.ventana_abierta||!estado.restantes||!!seleccion||sinResolver(tipo)}
            onClick={()=>setSeleccion({tipo,destino,intento:nuevoIntento()})}>{'Probar '+etiqueta.toLowerCase()}</Button>)}</div>
          {seleccion&&<div className="meta-confirm"><strong>{sim?'¿Registrar este ensayo?':'¿Enviar al destinatario de prueba autorizado?'}</strong>
            <p>{tipos[seleccion.tipo]} · {contacto?.etiqueta}. {sim?'El resultado será simulado.':'Mensaje ficticio; no se utilizarán datos de clientes.'}</p>
            <div className="meta-actions"><Button onClick={enviar} isLoading={busy}>{sim?'Sí, simular':'Sí, enviar prueba'}</Button><Button variant="ghost" disabled={busy} onClick={()=>setSeleccion(null)}>Cerrar</Button></div>
          </div>}
          <h3>Seguimiento de pruebas</h3>
          {!estado.envios.length?<p>Los estados aparecen después de registrar el primer intento.</p>:<div className="meta-history">{estado.envios.map(e=><div key={e.intento} className="meta-history-row"><div><strong>{tipos[e.tipo]}</strong><small>{estado.destinatarios.find(d=>d.id===e.destinatario)?.etiqueta??"Destino de prueba"} · {fmt(e.creado_en)}</small></div><span className={'meta-pill '+(['delivered','read'].includes(e.estado)?'meta-pill--ok':'')}>{fases[e.estado]??e.estado}{sim?' (simulado)':''}</span></div>)}</div>}
        </>}
      </>}
    </div>}
  </Card>
}
