import { useEffect, useRef, useState } from 'react'
import { Camera, ImageUp } from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { normalizarPase } from './codigoPase'

// Cámara e imágenes se procesan en el dispositivo. Ningún fotograma sale del navegador.
export function LectorPase({encontrado}){
  const [activo,setActivo]=useState(false),[aviso,setAviso]=useState(''),[procesando,setProcesando]=useState(false)
  const video=useRef(null), callback=useRef(encontrado), generacion=useRef(0)
  useEffect(()=>{callback.current=encontrado},[encontrado])
  useEffect(()=>{
    if(!activo)return
    let cancelado=false,stream=null,raf=0,ultimo=0
    const limpiar=()=>{cancelado=true;cancelAnimationFrame(raf);stream?.getTracks().forEach(t=>t.stop())}
    async function iniciar(){
      try{
        if(!navigator.mediaDevices?.getUserMedia)throw Error('no cámara')
        const {default:leer}=await import('jsqr')
        if(cancelado)return
        stream=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'}},audio:false})
        if(cancelado){stream.getTracks().forEach(t=>t.stop());return}
        const v=video.current
        if(!v){limpiar();return}
        v.srcObject=stream
        await v.play()
        const canvas=document.createElement('canvas'),ctx=canvas.getContext('2d',{willReadFrequently:true})
        function frame(t){
          if(cancelado)return
          if(t-ultimo>160&&v.readyState>=2&&v.videoWidth){
            ultimo=t
            const escala=Math.min(1,720/Math.max(v.videoWidth,v.videoHeight))
            canvas.width=Math.max(1,Math.round(v.videoWidth*escala));canvas.height=Math.max(1,Math.round(v.videoHeight*escala))
            ctx.drawImage(v,0,0,canvas.width,canvas.height)
            const data=ctx.getImageData(0,0,canvas.width,canvas.height)
            const qr=leer(data.data,data.width,data.height,{inversionAttempts:'dontInvert'})
            if(qr){
              const codigo=normalizarPase(qr.data)
              if(codigo){limpiar();setActivo(false);setAviso('Código leído.');callback.current(codigo);return}
              setAviso('El QR no pertenece a un pase del Rancho.')
            }
          }
          raf=requestAnimationFrame(frame)
        }
        raf=requestAnimationFrame(frame)
      }catch{if(!cancelado){limpiar();setActivo(false);setAviso('No se pudo usar la cámara. Escribe el código o selecciona una imagen del pase.')}}
    }
    void iniciar()
    return limpiar
  },[activo])
  useEffect(()=>()=>{generacion.current++},[])
  async function leerImagen(file){
    if(!file)return
    if(file.size>12*1024*1024){setAviso('Selecciona una imagen de hasta 12 MB.');return}
    const id=++generacion.current
    setProcesando(true);setAviso('')
    let url=''
    try{
      const {default:leer}=await import('jsqr')
      url=URL.createObjectURL(file)
      const im=new Image()
      await new Promise((res,rej)=>{im.onload=res;im.onerror=rej;im.src=url})
      if(id!==generacion.current)return
      const escala=Math.min(1,1600/Math.max(im.naturalWidth,im.naturalHeight))
      const c=document.createElement('canvas');c.width=Math.round(im.naturalWidth*escala);c.height=Math.round(im.naturalHeight*escala)
      const ctx=c.getContext('2d',{willReadFrequently:true});ctx.drawImage(im,0,0,c.width,c.height)
      const d=ctx.getImageData(0,0,c.width,c.height),qr=leer(d.data,d.width,d.height)
      const codigo=normalizarPase(qr?.data)
      if(!codigo){setAviso('No se encontró un QR de pase válido. Puedes escribir el código de la tarjeta.');return}
      setAviso('Código leído.');callback.current(codigo)
    }catch{if(id===generacion.current)setAviso('No se pudo leer la imagen. Escribe el código del pase.')}
    finally{if(url)URL.revokeObjectURL(url);if(id===generacion.current)setProcesando(false)}
  }
  return <div className="pass-reader">
    <div className="pass-reader-actions">
      <Button variant="secondary" icon={Camera} disabled={procesando} onClick={()=>{setAviso('');setActivo(v=>!v)}}>{activo?'Cerrar cámara':'Escanear QR'}</Button>
      <label className="button button--secondary pass-upload"><ImageUp size={18}/><span>Leer imagen</span><input aria-label="Seleccionar imagen del pase" type="file" accept="image/png,image/jpeg,image/webp" disabled={activo||procesando} onChange={e=>{const file=e.target.files?.[0];e.target.value='';leerImagen(file)}}/></label>
    </div>
    {activo&&<div className="pass-camera"><video ref={video} playsInline muted autoPlay aria-label="Visor para escanear QR"/><p>Enfoca el QR del pase. No se registrará ninguna entrada hasta que confirmes la cantidad.</p></div>}
    {aviso&&<p role="status" className="pass-note">{aviso}</p>}
    {procesando&&<p className="pass-note">Leyendo QR de la imagen…</p>}
  </div>
}
