import test from 'node:test'
import assert from 'node:assert/strict'
import worker from './worker.mjs'
const env = {RFM_API_ORIGIN:'https://api.example.test'}
test('consulta salud HTTP sin leer datos ni iniciar sesión',async()=>{
  const original=globalThis.fetch
  try{
    globalThis.fetch=async(url, options)=>{
      assert.equal(url.href,'https://api.example.test/api/health/')
      assert.equal(options.method,'GET')
      return {ok:true,json:async()=>({status:'ok',service:'rfm-core-backend'})}
    }
    await worker.scheduled({},env)
    globalThis.fetch=async()=>({ok:false,status:503})
    await assert.rejects(worker.scheduled({},env),/503/)
  }finally{globalThis.fetch=original}
})
