import {render,screen,fireEvent,waitFor} from '@testing-library/react'
import {describe,it,expect,vi,beforeEach} from 'vitest'
import {MetaEnsayoPanel} from './MetaEnsayoPanel'
import {apiClient} from '../../services/apiClient'
vi.mock('../../services/apiClient',()=>({apiClient:{get:vi.fn(),post:vi.fn()}}))
const destino='a'.repeat(64),contacto={id:destino,etiqueta:'Contacto ficticio',ventana_abierta:false,ultimo_recibido:null}
const basal={modo:'simulado',destinatarios:[contacto],envios:[],webhook:false,restantes:10}
describe('Laboratorio WhatsApp separado de reservas',()=>{
  beforeEach(()=>vi.clearAllMocks())
  it('exige recepción y confirmación, muestra resultados explícitamente simulados',async()=>{
    apiClient.get.mockResolvedValueOnce({data:basal}).mockResolvedValueOnce({data:{...basal,destinatarios:[{...contacto,ventana_abierta:true}]}}).mockResolvedValue({data:{...basal,destinatarios:[{...contacto,ventana_abierta:true}],restantes:9,envios:[{tipo:'confirmacion',intento:'prueba',estado:'read',estado_transporte:'aceptado'}]}})
    apiClient.post.mockResolvedValueOnce({data:basal}).mockResolvedValueOnce({data:{estado:'read'}})
    render(<MetaEnsayoPanel/>)
    expect(apiClient.get).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button',{name:'Abrir laboratorio'}))
    expect(await screen.findByText('Simulación local')).toBeVisible()
    expect(screen.getByRole('button',{name:'Probar confirmación'})).toBeDisabled()
    fireEvent.click(screen.getByRole('button',{name:'Simular mensaje entrante'}))
    await waitFor(()=>expect(screen.getByRole('button',{name:'Probar confirmación'})).toBeEnabled())
    fireEvent.click(screen.getByRole('button',{name:'Probar confirmación'}))
    expect(apiClient.post).toHaveBeenCalledTimes(1)
    fireEvent.click(screen.getByRole('button',{name:'Sí, simular'}))
    await waitFor(()=>expect(apiClient.post).toHaveBeenCalledWith('/operaciones/meta/enviar/',expect.objectContaining({confirmado:true,tipo:'confirmacion',destino,intento:expect.any(String)}),{timeout:45000}))
    expect(await screen.findByText('Leído (simulado)')).toBeVisible()
  })
  it('no expone controles de envío si configuración está bloqueada',async()=>{
    apiClient.get.mockResolvedValue({data:{modo:'bloqueado',destinatarios:[],envios:[],restantes:0}})
    render(<MetaEnsayoPanel/>)
    fireEvent.click(screen.getByRole('button',{name:'Abrir laboratorio'}))
    expect(await screen.findByText('Conexión bloqueada')).toBeVisible()
    expect(screen.queryByRole('button',{name:'Probar confirmación'})).not.toBeInTheDocument()
  })
})
