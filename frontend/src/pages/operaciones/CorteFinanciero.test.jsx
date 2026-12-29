import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { describe,it,expect,vi,beforeEach } from 'vitest'
import { apiClient } from '../../services/apiClient'
import { CorteFinanciero } from './CorteFinanciero'
vi.mock('../../services/apiClient',()=>({apiClient:{get:vi.fn(),post:vi.fn()}}))
const fecha='2026-12-28'
const huella='a'.repeat(64)
const totals={venta:153300,aplicado_activos:153300,saldo_registrado:0,excedente_registrado:0,aplicado_cancelados:0,
  aplicado_en_disputa:0,aplicado_extracto:153300,aplicado_manual:0,aplicado_no_verificado:0,gastos:63000,
  pendientes_jornada:58800,pendientes_sin_jornada:0,creditos_sin_comprobante:3500,resultado_directo_estimado:90300}
const datos={fecha,totales:totals,grupos:[],gastos:[],pendientes_jornada:[],pendientes_sin_jornada:[],creditos_sin_comprobante:[]}
const corte={numero:1,huella,datos,totales:totals,nota:'Prueba ficticia de corte',operador:'ensayo',creado_en:'2026-12-29T00:00:00Z'}
const inicio={actual:{huella,datos},estado:'sin_corte',ultimo:null,historial:[],cantidad_cortes:0}
describe('Cortes financieros de jornada',()=>{
  beforeEach(()=>{vi.clearAllMocks();apiClient.get.mockResolvedValue({data:inicio})})
  it('registra exactamente la revisión vista y permite consultar el histórico',async()=>{
    apiClient.post.mockResolvedValue({data:corte})
    render(<CorteFinanciero fecha={fecha} admin actualizacion={fecha}/>)
    await screen.findByText('Sin corte registrado')
    fireEvent.click(screen.getByRole('button',{name:'Registrar corte'}))
    fireEvent.change(screen.getByRole('textbox',{name:'Observaciones de revisión'}),{target:{value:'Prueba ficticia de corte'}})
    fireEvent.click(screen.getByRole('checkbox',{name:/Revisé los importes/}))
    apiClient.get.mockResolvedValue({data:{...inicio,estado:'vigente',ultimo:corte,historial:[corte],cantidad_cortes:1}})
    fireEvent.click(screen.getByRole('button',{name:'Guardar corte'}))
    await waitFor(()=>expect(apiClient.post).toHaveBeenCalledWith('/operaciones/jornadas/'+fecha+'/cortes/',{huella,nota:'Prueba ficticia de corte',confirmado:true}))
    expect(await screen.findByText('Corte vigente')).toBeInTheDocument()
    expect(screen.queryByRole('button',{name:'Registrar corte'})).not.toBeInTheDocument()
    fireEvent.click(screen.getByText('Historial de cortes (1)'))
    apiClient.get.mockResolvedValue({data:corte})
    fireEvent.click(screen.getByRole('button',{name:'Ver corte #1'}))
    expect(await screen.findByRole('dialog',{name:'Corte histórico #1'})).toBeInTheDocument()
    expect(apiClient.get).toHaveBeenCalledWith('/operaciones/jornadas/'+fecha+'/cortes/',{params:{numero:1}})
  })
  it('Caja no tiene autoridad para registrar y ve los cambios posteriores',async()=>{
    apiClient.get.mockResolvedValue({data:{...inicio,estado:'cambios',ultimo:corte,historial:[corte],cantidad_cortes:1}})
    render(<CorteFinanciero fecha={fecha} admin={false} actualizacion={fecha}/>)
    expect(await screen.findByText('Cambios posteriores al último corte')).toBeInTheDocument()
    expect(screen.queryByRole('button',{name:'Registrar corte'})).not.toBeInTheDocument()
    expect(apiClient.post).not.toHaveBeenCalled()
  })
})
