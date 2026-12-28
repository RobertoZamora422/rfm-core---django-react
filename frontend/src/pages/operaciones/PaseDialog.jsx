import { useEffect, useState } from 'react'
import { Download } from 'lucide-react'
import { apiClient } from '../../services/apiClient'
import { Button } from '../../components/ui/Button'
import { Modal } from '../../components/ui/Modal'
import './pases.css'

export function PaseDialog({pase,close}){
  const [imagen,setImagen]=useState(''),[error,setError]=useState(''),[descargando,setDescargando]=useState(false)
  useEffect(()=>{
    let activo=true,url=''
    const controller=new AbortController()
    apiClient.get('/operaciones/pases/'+pase.id+'/imagen/',{responseType:'blob',signal:controller.signal})
      .then(r=>{
        if(!activo)return
        if(r.data.type!=='image/png')throw Error('Respuesta de imagen incorrecta')
        url=URL.createObjectURL(r.data);setImagen(url)
      }).catch(()=>{if(activo)setError('El pase no está disponible. Actualiza la reserva y abre su versión vigente.')})
    return()=>{activo=false;controller.abort();if(url)URL.revokeObjectURL(url)}
  },[pase.id])
  const descargar=async()=>{
    if(!imagen||descargando)return
    setDescargando(true);setError('')
    try{
      const r=await apiClient.get('/operaciones/pases/'+pase.id+'/imagen/',{responseType:'blob'})
      if(r.data.type!=='image/png')throw Error('Respuesta de imagen incorrecta')
      const url=URL.createObjectURL(r.data),a=document.createElement('a')
      a.href=url;a.download='RFM-Pase-'+pase.codigo+'-v'+pase.version+'.png';a.click()
      setTimeout(()=>URL.revokeObjectURL(url),1000)
    }catch{setError('No se pudo descargar el pase vigente. Actualiza la reserva.')}
    finally{setDescargando(false)}
  }
  return <Modal title={'Pase digital · '+pase.grupo} isOpen onClose={close}>
    <div className="pass-preview">
      {error?<p className="op-error" role="alert">{error}</p>:imagen?
        <img src={imagen} alt={'Pase de '+pase.grupo+' · '+pase.personas+' personas · '+pase.fecha+' · versión '+pase.version}/>:<p>Cargando imagen del pase…</p>}
      <p className="pass-note">Prototipo técnico de ensayo. El código pertenece únicamente a esta versión; si la reserva cambia, descarga el nuevo pase.</p>
      <Button disabled={!imagen||descargando||!!error} icon={Download} onClick={descargar}>Descargar pase PNG</Button>
    </div>
  </Modal>
}
