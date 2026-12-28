import { useCallback, useRef, useState } from 'react'
import { CheckCircle2, ScanLine, AlertTriangle } from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { apiClient } from '../../services/apiClient'
import { dateLabel } from '../../operaciones/fechas'
import { getApiErrorMessage } from '../../utils/apiErrors'
import { normalizarPase, nuevoIntento } from './codigoPase'
import { LectorPase } from './LectorPase'
import './pases.css'

const estados={
  vigente:'Pase vigente',completo:'Todos los invitados ya ingresaron',no_encontrado:'Pase no encontrado',
  desactualizado:'Pase sustituido: solicita la versión vigente',cancelado:'Reserva cancelada',
  otra_fecha:'Este pase corresponde a otra fecha'
}

export function ValidarPase({despues}){
  const [codigo,setCodigo]=useState(''),[resultado,setResultado]=useState(null)
  const [cantidad,setCantidad]=useState(1),[ocupado,setOcupado]=useState(false),[error,setError]=useState(''),[nota,setNota]=useState('')
  const intento=useRef(null),lock=useRef(false)
  const validar=useCallback(async value=>{
    if(lock.current)return
    const limpio=normalizarPase(value)
    setResultado(null);setNota('');setError('');intento.current=null
    if(!limpio){setError('Escribe el código de 12 caracteres del pase.');return}
    lock.current=true;setCodigo(limpio);setOcupado(true)
    try{
      const r=await apiClient.post('/operaciones/pases/validar/',{codigo:limpio})
      setResultado(r.data);setCantidad(1)
    }catch(e){setError(getApiErrorMessage(e))}
    finally{lock.current=false;setOcupado(false)}
  },[])
  async function ingreso(e){
    e.preventDefault()
    if(lock.current||resultado?.estado!=='vigente')return
    const n=Number(cantidad)
    if(!Number.isInteger(n)||n<1||n>resultado.restantes){setError('Cantidad de personas fuera del límite.');return}
    if(!intento.current||intento.current.cantidad!==n||intento.current.codigo!==codigo)intento.current={cantidad:n,codigo,intento:nuevoIntento()}
    lock.current=true;setOcupado(true);setError('');setNota('')
    try{
      const r=await apiClient.post('/operaciones/pases/entrada/',intento.current)
      setResultado(r.data.pase);setNota(r.data.resultado==='repetida'?'Esta tanda ya estaba registrada.':'Ingreso registrado correctamente.')
      intento.current=null;setCantidad(1);despues?.()
    }catch(e){setError(getApiErrorMessage(e))}
    finally{lock.current=false;setOcupado(false)}
  }
  return <Card className="pass-validator">
    <div className="pass-title"><ScanLine size={24}/><div><h2>Validar pase digital</h2><p>Escanea el QR o escribe el código. La validez se comprueba según la fecha real en Ecuador.</p></div></div>
    <form className="pass-validate-form" onSubmit={e=>{e.preventDefault();validar(codigo)}}>
      <label className="field"><span className="field__label">Código del pase</span><input className="field__control" value={codigo}
        aria-label="Código del pase" placeholder="RF-XXXX-XXXX-XXXX" autoComplete="off" autoCapitalize="characters" maxLength={50}
        disabled={ocupado} onChange={e=>{setCodigo(e.target.value);setResultado(null);setNota('');setError('');intento.current=null}}/></label>
      <Button type="submit" disabled={ocupado||!codigo.trim()}>Validar pase</Button>
    </form>
    <LectorPase encontrado={validar}/>
    {error&&<p className="op-error" role="alert">{error}</p>}
    {nota&&<p className="op-note" role="status">{nota}</p>}
    {resultado&&<div className={'pass-result '+(['vigente','completo'].includes(resultado.estado)?'pass-result--ok':'pass-result--warn')}>
      <div className="pass-result-heading">{['vigente','completo'].includes(resultado.estado)?<CheckCircle2 size={23}/>:<AlertTriangle size={23}/>}<strong role="status">{estados[resultado.estado]??'Pase no válido'}</strong></div>
      {resultado.grupo&&<><h3>{resultado.grupo}</h3><p>{dateLabel(resultado.fecha)} · {resultado.hora?.slice(0,5)??'Sin hora'} · Mesa {resultado.mesa||'por asignar'}</p>
        <div className="pass-result-metrics"><div><span>Previstos</span><strong>{resultado.personas}</strong></div><div><span>Ingresaron</span><strong>{resultado.ingresados}</strong></div><div><span>Restantes</span><strong>{resultado.restantes}</strong></div></div>
        {resultado.estado==='desactualizado'&&<p>Presentado: v{resultado.version_presentada} · Vigente: v{resultado.version}. No registres el ingreso con esta tarjeta.</p>}
      </>}
      {resultado.estado==='vigente'&&<form className="pass-entry-form" onSubmit={ingreso}>
        <label className="field"><span className="field__label">Personas que ingresan ahora</span><input className="field__control" aria-label="Personas con pase que ingresan ahora" type="number" min={1} max={resultado.restantes} value={cantidad} onChange={e=>setCantidad(e.target.value)} required disabled={ocupado}/></label>
        <Button type="submit" isLoading={ocupado}>Registrar ingresos con pase</Button>
      </form>}
    </div>}
  </Card>
}
