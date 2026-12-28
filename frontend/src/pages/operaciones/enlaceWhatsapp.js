const telefonoValido=t=>typeof t==='string' && /^5939\d{8}$/.test(t)
export function enlaceWhatsapp(telefono,texto,modo){
  return modo==='asistido'&&telefonoValido(telefono)?'https://wa.me/'+telefono+'?text='+encodeURIComponent(texto):null
}
