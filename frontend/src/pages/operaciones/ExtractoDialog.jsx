import {useState,useMemo} from 'react'
import {Modal} from '../../components/ui/Modal'
import {Button} from '../../components/ui/Button'
import {apiClient} from '../../services/apiClient'
import {getApiErrorMessage} from '../../utils/apiErrors'
import {leerTabla,sugerirColumnas,prepararCreditos} from './lecturaBanco'
const banks=['Pichincha','Guayaquil','Pacífico','Produbanco','Austro']
const money=v=>new Intl.NumberFormat('es-EC',{style:'currency',currency:'USD'}).format(v/100)

export function ExtractoDialog({close,saved}){
  const [table,setTable]=useState(null),[map,setMap]=useState(null),[cuenta,setCuenta]=useState('')
  const [config,setConfig]=useState({decimal:'.',formato:'DMY',modo:'',tipos:'CRÉDITO|ABONO|C'})
  const [confirm,setConfirm]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('')
  const update=(k,v)=>{setConfig(c=>({...c,[k]:v}));setConfirm(false)}
  const preview=useMemo(()=>{
    if(!table||!map||!config.modo)return null
    try{return prepararCreditos(table.rows,map,config)}catch(e){return {error:e.message}}
  },[table,map,config])
  async function abrir(file){
    if(!file)return
    setError('');setTable(null);setMap(null);setConfirm(false)
    try{
      if(file.size>1024*1024)throw new Error('El extracto CSV debe pesar como máximo 1 MB.')
      const bytes=await file.arrayBuffer()
      let texto=new TextDecoder('utf-8').decode(bytes)
      if(texto.includes('\uFFFD'))texto=new TextDecoder('windows-1252').decode(bytes)
      const parsed=leerTabla(texto);setTable(parsed);setMap(sugerirColumnas(parsed.headers))
    }catch(e){setError(e.message)}
  }
  const column=(key,label,optional=false)=><label className="field"><span className="field__label">{label}</span>
    <select className="field__control" value={map[key]} required={!optional} onChange={e=>{setMap(m=>({...m,[key]:e.target.value}));setConfirm(false)}}>
      <option value="">{optional?'Sin columna':'Seleccionar columna'}</option>
      {table.headers.map((h,i)=><option value={i} key={i}>{h||'Columna '+(i+1)}</option>)}</select></label>
  async function guardar(e){
    e.preventDefault()
    if(!preview?.creditos?.length||preview.errores.length||!confirm||busy||!cuenta)return
    setBusy(true);setError('')
    try{
      const {data}=await apiClient.post('/operaciones/extractos/',{cuenta,creditos:preview.creditos,confirmado:confirm})
      saved(data)
    }catch(e){setError(getApiErrorMessage(e));setBusy(false)}
  }
  return <Modal isOpen title="Importar créditos bancarios" onClose={()=>{if(!busy)close()}}>
    <form className="op-form" onSubmit={guardar}>
      <p className="op-note">Usa un CSV descargado de la cuenta receptora. Selecciona las columnas y revisa la vista previa. No introduzcas claves bancarias.</p>
      <label className="field"><span className="field__label">Cuenta receptora</span>
        <select className="field__control" required value={cuenta} onChange={e=>{setCuenta(e.target.value);setConfirm(false)}}><option value="">Seleccionar cuenta</option>{banks.map(b=><option key={b}>{b}</option>)}</select></label>
      <label className="field"><span className="field__label">Archivo CSV del banco</span><input className="field__control" aria-label="Archivo CSV del banco" type="file" accept=".csv,.tsv,text/csv,text/tab-separated-values" onChange={e=>abrir(e.target.files?.[0])} required/></label>
      {table&&map&&<>
        <div className="op-bank-columns">{column('fecha','Fecha del crédito')}{column('referencia','Referencia bancaria')}{column('valor','Importe')}{column('pagador','Ordenante o pagador',true)}
          <label className="field"><span className="field__label">Formato de fecha</span><select className="field__control" value={config.formato} onChange={e=>update('formato',e.target.value)}><option value="DMY">Día / mes / año</option><option value="ISO">Año / mes / día</option><option value="MDY">Mes / día / año</option></select></label>
          <label className="field"><span className="field__label">Separador decimal</span><select className="field__control" value={config.decimal} onChange={e=>update('decimal',e.target.value)}><option value=".">Punto · 1,250.50</option><option value=",">Coma · 1.250,50</option></select></label>
        </div>
        <label className="field"><span className="field__label">Cómo distinguir ingresos de egresos</span><select className="field__control" required value={config.modo} onChange={e=>update('modo',e.target.value)}>
          <option value="">Selecciona según el extracto</option><option value="columna">Columna exclusiva de créditos / abonos</option><option value="firmado">Importe con signo: positivo = ingreso</option><option value="tipo">Columna de tipo: crédito o débito</option></select></label>
        {config.modo==='tipo'&&<>{column('tipo','Tipo de movimiento')}<label className="field"><span className="field__label">Valores que indican crédito (separados por |)</span><input className="field__control" required value={config.tipos} onChange={e=>update('tipos',e.target.value)}/></label></>}
        {preview?.error&&<p role="alert" className="op-error">{preview.error}</p>}
        {preview?.creditos&&<>
          <p className="op-note" role="status">{preview.creditos.length} créditos · {money(preview.creditos.reduce((sum,r)=>sum+r.valor,0))} · {preview.omitidos} filas excluidas · {preview.errores.length} filas inválidas</p>
          {preview.errores.length>0&&<div className="op-error" role="alert">Corrige el formato antes de importar. {preview.errores.slice(0,5).map(x=>'Fila '+x.fila+': '+x.mensaje).join(' ')}</div>}
          <div className="op-bank-preview" aria-label="Vista previa de créditos">{preview.creditos.slice(0,30).map((r,i)=><div key={i}><strong>{money(r.valor)}</strong><span>{r.fecha} · {r.referencia}</span><small>{r.pagador}</small></div>)}</div>
          {preview.creditos.length>30&&<small>Se muestran los primeros 30 créditos de {preview.creditos.length}.</small>}
          <label className="op-check"><input type="checkbox" checked={confirm} onChange={e=>setConfirm(e.target.checked)} required/><span>Confirmo que el archivo proviene de esta cuenta receptora y que las filas seleccionadas son ingresos, no saldos ni débitos.</span></label>
        </>}
      </>}
      {error&&<p role="alert" className="op-error">{error}</p>}
      <Button type="submit" disabled={!preview?.creditos?.length||!!preview.errores.length||!confirm||!cuenta} isLoading={busy}>Importar y conciliar</Button>
    </form>
  </Modal>
}
