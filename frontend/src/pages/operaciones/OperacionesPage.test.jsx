import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { AuthContext } from '../../hooks/AuthContext'
import { apiClient } from '../../services/apiClient'
import { OperacionesPage } from './OperacionesPage'

vi.mock('../../services/apiClient',()=>({apiClient:{get:vi.fn(),post:vi.fn(),put:vi.fn()},DATA_CHANGED_EVENT:'test:op'}))
const fecha=new Intl.DateTimeFormat('en-CA',{timeZone:'America/Guayaquil',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date())
const grupo={id:1,grupo:'Coral',codigo:'grupo-prueba',personas:17,ingresados:0,hora:'19:30:00',activa:true,mesa:'3'}
function renderPage(rol){
  apiClient.get.mockImplementation(async url=>({data:url.includes('/semana/')?{hoy:fecha,dias:[{fecha,grupos:1}]}:url.includes('/movimientos/')?[]:{
    fecha,configurada:true,aforo:100,libres:83,personas:17,edicion:'Navideña',grupos:[rol==='puerta'?grupo:{...grupo,total:35700,pagado:15000,saldo:20700,tarifa:2100,menu:'Navideño',cobrables:17,avisos:[],faltantes:[]}],
  }}))
  return render(<AuthContext.Provider value={{user:{rol_operaciones:rol,is_staff:rol==='administracion'}}}><OperacionesPage/></AuthContext.Provider>)
}
describe('Operaciones',()=>{
  beforeEach(()=>{vi.clearAllMocks();apiClient.post.mockResolvedValue({data:{resultado:'ingreso'}})})
  it('puerta registra tandas y nunca solicita caja',async()=>{
    renderPage('puerta')
    await screen.findByText('Coral')
    expect(screen.queryByText('Caja')).not.toBeInTheDocument()
    expect(apiClient.get.mock.calls.every(([url])=>!url.includes('/movimientos/'))).toBe(true)
    fireEvent.click(screen.getByRole('button',{name:'Registrar entrada'}))
    fireEvent.change(screen.getByLabelText('Personas que ingresan ahora'),{target:{value:'7'}})
    fireEvent.click(screen.getByRole('button',{name:'Guardar'}))
    await waitFor(()=>expect(apiClient.post).toHaveBeenCalledWith(expect.stringContaining('/grupos/1/entrada/'),expect.objectContaining({cantidad:7,intento:expect.any(String)})))
    expect(await screen.findByRole('status')).toHaveTextContent('Operación guardada')
  })
  it('administración ve caja, cocina y saldo antes de verificar',async()=>{
    renderPage('administracion')
    await screen.findByText('Coral')
    expect(screen.getByRole('button',{name:'Caja'})).toBeInTheDocument()
    expect(screen.getByRole('button',{name:'Servicio'})).toBeInTheDocument()
    expect(screen.getByRole('button',{name:'Confirmar grupo'})).toBeDisabled()
    fireEvent.click(screen.getByRole('button',{name:'Caja'}))
    expect(screen.getByText('Comprobantes sin aplicar')).toBeInTheDocument()
    expect(screen.getAllByRole('button',{name:'Registrar comprobante'}).length).toBeGreaterThan(0)
  })
})
