/* El documento permanece en memoria del navegador; las dependencias se sirven desde CORE. */
export async function reconocerComprobante(file, {progreso=()=>{},cancelado=()=>false}={}){
  if(!['image/png','image/jpeg','image/webp'].includes(file.type)||file.size>12*1024*1024||!file.size)
    throw new Error('Selecciona una imagen JPG, PNG o WebP de hasta 12 MB.')
  const bitmap=await createImageBitmap(file)
  let canvas
  try{
    if(bitmap.width*bitmap.height>40000000)throw new Error('La imagen tiene demasiados píxeles. Guarda una captura de menor resolución.')
    const scale=Math.min(1,2700/Math.max(bitmap.width,bitmap.height),Math.sqrt(5000000/(bitmap.width*bitmap.height)))
    canvas=document.createElement('canvas')
    canvas.width=Math.max(1,Math.round(bitmap.width*scale))
    canvas.height=Math.max(1,Math.round(bitmap.height*scale))
    const ctx=canvas.getContext('2d')
    ctx.fillStyle='#fff';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.drawImage(bitmap,0,0,canvas.width,canvas.height)
  } finally {bitmap.close()}
  const {createWorker}=await import('tesseract.js')
  if(cancelado())return ''
  const base=new URL('/ocr/',window.location.origin).href
  let worker
  try{
    worker=await createWorker('spa',1,{
      workerPath:base+'worker.min.js',corePath:base+'tesseract-core-lstm.wasm.js',
      langPath:base,workerBlobURL:false,cacheMethod:'none',logger:m=>progreso(m),
    })
    if(cancelado())return ''
    const {data}=await worker.recognize(canvas)
    return cancelado()?'':data.text
  }finally{
    if(worker)await worker.terminate()
    canvas.width=1;canvas.height=1
  }
}
