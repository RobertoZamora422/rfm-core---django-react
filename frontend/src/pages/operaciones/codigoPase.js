export function normalizarPase(value){
  const code=String(value??'').trim().toUpperCase().replace(/[\s-]/g,'')
  const raw=code.startsWith('RF')&&code.length===14?code.slice(2):code
  return /^[2-9A-HJ-NP-Z]{12}$/.test(raw)?'RF-'+raw.slice(0,4)+'-'+raw.slice(4,8)+'-'+raw.slice(8):null
}
export function nuevoIntento(){
  return crypto.randomUUID?.()??Array.from(crypto.getRandomValues(new Uint8Array(16)),(v,i)=>((i===6?(v&15)|64:i===8?(v&63)|128:v).toString(16).padStart(2,'0'))).join('').replace(/^(........)(....)(....)(....)/,'$1-$2-$3-$4-')
}
