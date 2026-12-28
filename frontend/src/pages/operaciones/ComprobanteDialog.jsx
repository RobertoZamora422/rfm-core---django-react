import {useRef,useState,useEffect} from 'react'
import {Modal} from '../../components/ui/Modal'
import {Button} from '../../components/ui/Button'
import {getApiErrorMessage} from '../../utils/apiErrors'
import {apiClient} from '../../services/apiClient'
import {leerComprobante,centavos} from './lecturaBanco'
import {reconocerComprobante} from './ocrComprobante'

const banks=['Pichincha','Guayaquil','Pacífico','Produbanco','Austro','Efectivo']
export function ComprobanteDialog({hoy,fecha,close,saved}){
  const [values,setValues]=useState({cuenta:'',referencia:'',fecha:'',pagador:'',valor:''})
  const [texto,setTexto]=useState(''), [procesando,setProcesando]=useState(false)
  const [status,setStatus]=useState(''), [error,setError]=useState(''), [guardando,setGuardando]=useState(false)
  const activo=useRef(true)
  useEffect(()=>{activo.current=true;return()=>{activo.current=false}},[])
  async function reconocer(file){
    if(!file||procesando)return
    setProcesando(true);setError('');setStatus('Preparando reconocimiento en este dispositivo…');setTexto('')
    try{
      const resultado=await reconocerComprobante(file,{
        cancelado:()=>!activo.current,
        progreso:m=>{if(activo.current)setStatus(m.status==='recognizing text'?'Leyendo comprobante · '+Math.round(m.progress*100)+'%':'Preparando motor de lectura local…')},
      })
      if(!activo.current)return
      setTexto(resultado);const suggestions=leerComprobante(resultado)
      setValues(v=>({...v,...suggestions}))
      setStatus(Object.keys(suggestions).length?
        'Datos sugeridos. Comprueba la cuenta receptora, referencia, fecha e importe antes de guardar.':
        'No encontré campos suficientemente claros. Escribe los datos manualmente.')
    }catch(e){if(activo.current){setStatus('');setError(e.message||'Ocurrió un error durante la lectura. Puedes registrar los datos manualmente.')}}
    finally{if(activo.current)setProcesando(false)}
  }
  const field=(name,label,type='text',extra={})=><label className="field"><span className="field__label">{label}</span><input className="field__control" name={name} type={type} required value={values[name]} onChange={e=>setValues(v=>({...v,[name]:e.target.value}))} {...extra}/></label>
  async function save(e){
    e.preventDefault()
    if(guardando||procesando)return
    const valor=centavos(values.valor,'.')
    if(!valor||valor<1){setError('Escribe un importe válido.');return}
    setGuardando(true);setError('')
    try{
      const {data}=await apiClient.post('/operaciones/movimientos/',{...values,valor,jornada_sugerida:fecha})
      saved(data.verificacion==='extracto'?'Coincidencia con extracto bancario. Movimiento verificado, listo para aplicar.':'Comprobante registrado. Verifica que el dinero ingresó antes de aplicarlo.')
    }catch(e){setError(getApiErrorMessage(e));setGuardando(false)}
  }
  return <Modal isOpen onClose={()=>{if(!guardando)close()}} title="Registrar comprobante">
    <form className="op-form" onSubmit={save}>
      <p className="op-note">La imagen se lee dentro de este dispositivo. El reconocimiento propone datos; nunca acredita dinero.</p>
      <label className="field"><span className="field__label">Imagen del comprobante (opcional)</span>
        <input aria-label="Imagen del comprobante" className="field__control" type="file" accept="image/jpeg,image/png,image/webp" disabled={procesando||guardando} onChange={e=>reconocer(e.target.files?.[0])}/></label>
      {status&&<p role="status" className="op-note">{status}</p>}
      {texto&&<details className="op-ocr-text"><summary>Consultar texto reconocido</summary><pre>{texto}</pre></details>}
      <label className="field"><span className="field__label">Cuenta receptora</span>
        <select className="field__control" required value={values.cuenta} onChange={e=>setValues(v=>({...v,cuenta:e.target.value}))}>
          <option value="">Seleccionar cuenta</option>{banks.map(b=><option key={b}>{b}</option>)}</select></label>
      {field('referencia','Referencia del movimiento','text',{maxLength:100})}
      {field('fecha','Fecha del ingreso','date',{max:hoy})}
      {field('pagador','Nombre de quien pagó','text',{maxLength:100})}
      {field('valor','Importe ($)','number',{min:.01,max:1000000,step:.01})}
      {error&&<p className="op-error" role="alert">{error}</p>}
      <Button type="submit" disabled={procesando} isLoading={guardando}>Registrar comprobante</Button>
    </form>
  </Modal>
}
