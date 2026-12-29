import { useCallback, useEffect, useRef, useState } from 'react'
import { apiClient } from '../../services/apiClient'
import { getApiErrorMessage } from '../../utils/apiErrors'
import { Card } from '../../components/ui/Card'
import { Button } from '../../components/ui/Button'
import { Modal } from '../../components/ui/Modal'

const usd = n => new Intl.NumberFormat('es-EC',{style:'currency',currency:'USD'}).format((n??0)/100)
const stamp = v => new Intl.DateTimeFormat('es-EC',{dateStyle:'short',timeStyle:'short',timeZone:'America/Guayaquil'}).format(new Date(v))
const states = {sin_corte:'Sin corte registrado',vigente:'Corte vigente',cambios:'Cambios posteriores al último corte'}
const paymentState = {extracto:'Coincidencia con extracto',manual:'Verificado manualmente',discrepancia:'Discrepancia',sin_verificar:'Sin verificar'}

function Resumen({datos,detalles=true}){
  const t=datos.totales
  const moneyRows=[['Ventas de grupos activos',t.venta],['Aplicado a grupos activos',t.aplicado_activos],
    ['Saldo registrado',t.saldo_registrado],['Gastos de jornada',t.gastos]]
  return <>
    <div className="op-metrics">{moneyRows.map(([name,v])=><div key={name}><small>{name}</small><strong>{usd(v)}</strong></div>)}</div>
    <div className="op-cut-amounts">
      <p><span>Resultado directo estimado (ventas − gastos)</span><strong>{usd(t.resultado_directo_estimado)}</strong></p>
      <p><span>Aplicaciones con coincidencia en extracto</span><strong>{usd(t.aplicado_extracto)}</strong></p>
      <p><span>Aplicaciones verificadas manualmente</span><strong>{usd(t.aplicado_manual)}</strong></p>
      <p><span>Aplicaciones en disputa o sin verificar</span><strong>{usd(t.aplicado_en_disputa+t.aplicado_no_verificado)}</strong></p>
      <p><span>Aplicado a reservas canceladas</span><strong>{usd(t.aplicado_cancelados)}</strong></p>
      <p><span>Excedente registrado en reservas activas</span><strong>{usd(t.excedente_registrado)}</strong></p>
    </div>
    {(t.aplicado_en_disputa>0||t.aplicado_no_verificado>0)&&<p className="op-note" role="status">Los importes aplicados en revisión conservan su valor registrado. El saldo registrado no confirma una deuda exigible.</p>}
    <h3>Por revisar, fuera del importe aplicado</h3>
    <div className="op-cut-amounts">
      <p><span>Comprobantes sin aplicar de esta jornada</span><strong>{usd(t.pendientes_jornada)}</strong></p>
      <p><span>Comprobantes sin jornada (fecha bancaria del día)</span><strong>{usd(t.pendientes_sin_jornada)}</strong></p>
      <p><span>Créditos del día sin comprobante</span><strong>{usd(t.creditos_sin_comprobante)}</strong></p>
    </div>
    {detalles&&<details className="op-cut-detail">
      <summary>Ver grupos, movimientos y gastos que respaldan el corte</summary>
      {datos.grupos.map(g=><div className="op-row" key={g.id}><div><strong>{g.grupo}{!g.activa?' · Cancelada':''}</strong>
        <small>{usd(g.total)} valor registrado · {usd(g.aplicado)} aplicado</small>
        {g.pagos.map(p=><small key={p.id}>{p.cuenta} · {p.referencia} · {usd(p.valor)} · {paymentState[p.estado]??p.estado}</small>)}</div></div>)}
      {[[datos.pendientes_jornada,'Sin aplicar · jornada'],[datos.pendientes_sin_jornada,'Sin jornada · día bancario'],[datos.creditos_sin_comprobante,'Sin comprobante · día bancario']].map(([items,title])=>
        items.length>0&&<div key={title}><h4>{title}</h4>{items.map(p=><div className="op-row" key={p.id}><div><strong>{usd(p.valor)} · {p.cuenta}</strong><small>{p.fecha} · {p.referencia}{p.estado?' · '+(paymentState[p.estado]??p.estado):''}</small></div></div>)}</div>)}
      {datos.gastos.map(g=><p key={g.id}>{g.concepto} · {usd(g.valor)}</p>)}
    </details>}
  </>
}

export function CorteFinanciero({fecha,admin,actualizacion}){
  const [data,setData]=useState(null)
  const [error,setError]=useState('')
  const [modal,setModal]=useState(null)
  const [historico,setHistorico]=useState(null)
  const [notice,setNotice]=useState('')
  const [busy,setBusy]=useState(false)
  const [failure,setFailure]=useState('')
  const seq=useRef(0), guard=useRef(false)
  const url='/operaciones/jornadas/'+fecha+'/cortes/'
  const load=useCallback(async()=>{
    const id=++seq.current
    try{
      const r=await apiClient.get(url)
      if(id===seq.current){setData(r.data);setError('')}
    }catch(e){if(id===seq.current)setError(getApiErrorMessage(e))}
  },[url])
  useEffect(()=>{
    const timer=window.setTimeout(load,0)
    return ()=>{window.clearTimeout(timer);seq.current+=1}
  },[load,actualizacion])
  async function registrar(e){
    e.preventDefault()
    if(guard.current||!modal)return
    const values=new FormData(e.currentTarget)
    guard.current=true
    setBusy(true);setFailure('')
    try{
      const r=await apiClient.post(url,{huella:modal.huella,nota:String(values.get('nota')??'').trim(),confirmado:values.has('confirmado')})
      setModal(null);setNotice('Corte #'+r.data.numero+' registrado.');await load()
    }catch(err){setFailure(getApiErrorMessage(err))}
    finally{guard.current=false;setBusy(false)}
  }
  async function ver(numero){
    setError('')
    try{
      const r=await apiClient.get(url,{params:{numero}})
      setHistorico(r.data)
    }catch(e){setError(getApiErrorMessage(e))}
  }
  // Las pruebas antiguas de la página y una respuesta incompleta no deben
  // impedir otras tareas de Caja. El corte sigue siendo una consulta separada.
  const listo=data?.actual?.datos?.fecha===fecha
  return <Card>
    <div className="op-line"><h2>Corte financiero de jornada</h2>
      <div className="op-actions"><Button variant="ghost" onClick={load}>Actualizar corte</Button>
      {admin&&listo&&!error&&data.estado!=='vigente'&&<Button onClick={()=>{setFailure('');setNotice('');setModal(data.actual)}}>Registrar corte</Button>}</div></div>
    {error&&<p className="op-error" role="alert">{error}{listo?' · Los importes visibles son de la última consulta.':''}</p>}
    {notice&&<p className="op-note" role="status">{notice}</p>}
    {!listo?<p>Consultando el corte financiero…</p>:<>
      <p><span className={'op-pill '+(data.estado==='cambios'?'op-pill--warning':'')}>{states[data.estado]??data.estado}</span>
        {data.ultimo&&<small> · Último corte #{data.ultimo.numero}, {stamp(data.ultimo.creado_en)}</small>}</p>
      <Resumen datos={data.actual.datos}/>
      <p className="op-note">El corte no es un arqueo bancario ni un cierre fiscal. No bloquea pagos posteriores, no los devuelve, ni incluye los créditos sin aplicar como ingresos de la jornada.</p>
      {data.historial?.length>0&&<details className="op-cut-detail"><summary>Historial de cortes ({data.cantidad_cortes})</summary>
        {data.historial.map(c=><div className="op-row" key={c.numero}><div><strong>Corte #{c.numero} · {stamp(c.creado_en)}</strong><small>{c.operador} · {c.nota}</small></div><Button variant="ghost" onClick={()=>ver(c.numero)}>Ver corte #{c.numero}</Button></div>)}
        {data.cantidad_cortes>data.historial.length&&<form className="op-line" onSubmit={e=>{e.preventDefault();ver(Number(new FormData(e.currentTarget).get('numero')))}}><label className="field"><span className="field__label">Consultar un corte anterior por número</span><input name="numero" type="number" className="field__control" min="1" max={data.cantidad_cortes} required/></label><Button variant="secondary" type="submit">Consultar</Button></form>}
      </details>}
    </>}
    <Modal isOpen={!!modal} title="Registrar corte financiero" onClose={()=>{if(!guard.current)setModal(null)}}>
      {modal&&<form className="op-form" onSubmit={registrar}>
        <Resumen datos={modal.datos}/>
        <label className="field"><span className="field__label">Observaciones de revisión</span><textarea name="nota" className="field__control" minLength={8} maxLength={400} required placeholder="Indica qué revisaste y cómo quedan las incidencias."/></label>
        <label className="op-check"><input type="checkbox" name="confirmado" required/><span>Revisé los importes y las incidencias reflejadas en este corte.</span></label>
        {failure&&<p className="op-error" role="alert">{failure}</p>}
        <Button type="submit" isLoading={busy}>Guardar corte</Button>
      </form>}
    </Modal>
    <Modal isOpen={!!historico} title={historico?'Corte histórico #'+historico.numero:'Corte histórico'} onClose={()=>setHistorico(null)}>
      {historico&&<><p>{stamp(historico.creado_en)} · {historico.operador}</p><p>{historico.nota}</p><Resumen datos={historico.datos}/><p className="op-note">Este registro conserva los importes tal como estaban al guardar el corte.</p></>}
    </Modal>
  </Card>
}
