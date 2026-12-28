import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { apiClient } from '../../services/apiClient'
import { MensajesPage } from './MensajesPage'
import { enlaceWhatsapp } from './enlaceWhatsapp'

vi.mock('../../services/apiClient',()=>({apiClient:{get:vi.fn(),post:vi.fn()},DATA_CHANGED_EVENT:'test:msg'}))
const firma='a'.repeat(64)
const mensaje={id:3,reserva_id:1,grupo:'Grupo ficticio',responsable:'Responsable prueba',fecha:'2027-01-02',tipo:'confirmacion',texto:'Confirmamos su reserva. Saldo $207.00.',telefono:'593990000000',firma,listo:true,estado:'pendiente'}
const respuesta={modo:'ensayo',finanzas:true,administracion:true,hoy:'2027-01-01',pendientes:[mensaje],recordatorios:[],historial:[],alertas:[],total_pendientes:1,total_historial:0}
function abrir(data=respuesta, path='/operaciones/mensajes'){
  apiClient.get.mockResolvedValue({data})
  return render(<MemoryRouter initialEntries={[path]}><MensajesPage/></MemoryRouter>)
}
describe('Bandeja de mensajes',()=>{
  beforeEach(()=>{vi.clearAllMocks();apiClient.post.mockResolvedValue({data:{resultado:'simulado'}})})
  it('ensayo no abre WhatsApp y requiere confirmación para registrar',async()=>{
    abrir()
    await screen.findByText('Grupo ficticio')
    expect(screen.queryByRole('link',{name:'Abrir WhatsApp'})).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button',{name:'Simular envío'}))
    expect(apiClient.post).not.toHaveBeenCalled()
    apiClient.get.mockResolvedValue({data:{...respuesta,pendientes:[],historial:[{...mensaje,estado:'simulado'}],total_pendientes:0,total_historial:1}})
    fireEvent.click(screen.getByRole('button',{name:'Sí, simular'}))
    await waitFor(()=>expect(apiClient.post).toHaveBeenCalledWith('/operaciones/mensajes/3/registrar/',{firma,confirmado:true}))
    expect(await screen.findByRole('status')).toHaveTextContent('sin contactar a nadie')
    expect(await screen.findByText('No hay mensajes coincidentes')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button',{name:'Historial (1)'}))
    expect(await screen.findByText('Envío simulado')).toBeInTheDocument()
  })
  it('recordatorio requiere preparación y no es declarado automáticamente',async()=>{
    abrir({...respuesta,pendientes:[],total_pendientes:0,recordatorios:[{...mensaje,tipo:'recordatorio',id:undefined}],alertas:[{reserva_id:2,grupo:'Saldo vencido',fecha:'2027-01-01',saldo:12000}]})
    await screen.findByRole('button',{name:'Preparar recordatorio'})
    expect(screen.getByText('Saldo vencido')).toBeInTheDocument()
    expect(apiClient.post).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button',{name:'Preparar recordatorio'}))
    await waitFor(()=>expect(apiClient.post).toHaveBeenCalledWith('/operaciones/mensajes/recordatorio/',{reserva:1,firma}))
  })
  it('bloquea el pase y filtrado por grupo',async()=>{
    abrir({...respuesta,pendientes:[mensaje,{...mensaje,id:4,reserva_id:2,grupo:'Otro grupo',tipo:'pase',listo:false,bloqueo:'La tarjeta digital todavía no está disponible.'}]} ,'/operaciones/mensajes?grupo=2')
    expect(await screen.findByText('Otro grupo')).toBeInTheDocument()
    expect(screen.queryByText('Grupo ficticio')).not.toBeInTheDocument()
    expect(screen.queryByRole('button',{name:'Simular envío'})).not.toBeInTheDocument()
  })
  it('enlace de envío asistido valida teléfono y codifica texto',()=>{
    expect(enlaceWhatsapp('593990000000','Hola & adiós','ensayo')).toBeNull()
    expect(enlaceWhatsapp('593990000000','Hola & adiós','asistido')).toBe('https://wa.me/593990000000?text=Hola%20%26%20adi%C3%B3s')
    expect(enlaceWhatsapp('123','Texto','asistido')).toBeNull()
  })
})
