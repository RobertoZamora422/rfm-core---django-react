import {render,screen,fireEvent,waitFor} from '@testing-library/react'
import {describe,it,expect,vi,beforeEach} from 'vitest'
import {ValidarPase} from './ValidarPase'
import {apiClient} from '../../services/apiClient'
vi.mock('../../services/apiClient',()=>({apiClient:{post:vi.fn()}}))
const codigo='RF-ABCD-EFGH-JKLM'
const pase={estado:'vigente',grupo:'Coral',fecha:'2026-12-28',hora:'19:30:00',personas:17,ingresados:0,restantes:17,version:2,version_presentada:2}
function validar(value){
  fireEvent.change(screen.getByLabelText('Código del pase'),{target:{value}})
  fireEvent.click(screen.getByRole('button',{name:'Validar pase',exact:true}))
}
describe('Recepción con pases',()=>{
  beforeEach(()=>vi.clearAllMocks())
  it('escaneo valida sin registrar y una tanda explícita actualiza restantes',async()=>{
    apiClient.post.mockResolvedValueOnce({data:pase}).mockResolvedValueOnce({data:{resultado:'ingreso',pase:{...pase,ingresados:7,restantes:10}}})
    const despues=vi.fn()
    render(<ValidarPase despues={despues}/>)
    validar(codigo)
    expect(await screen.findByText('Pase vigente')).toBeVisible()
    expect(apiClient.post).toHaveBeenCalledTimes(1)
    fireEvent.change(screen.getByLabelText('Personas con pase que ingresan ahora'),{target:{value:'7'}})
    fireEvent.click(screen.getByRole('button',{name:'Registrar ingresos con pase'}))
    await waitFor(()=>expect(apiClient.post).toHaveBeenCalledWith('/operaciones/pases/entrada/',expect.objectContaining({cantidad:7,intento:expect.any(String)})))
    expect(await screen.findByText('Ingreso registrado correctamente.')).toBeVisible()
    expect(screen.getByText('10',{exact:true})).toBeVisible()
    expect(despues).toHaveBeenCalledOnce()
  })
  it('el pase sustituido no permite entradas y una URL no se envía a la API',async()=>{
    apiClient.post.mockResolvedValueOnce({data:{...pase,estado:'desactualizado',version_presentada:1}})
    render(<ValidarPase/>)
    validar('https://example.test/qr')
    expect(screen.getByRole('alert')).toBeVisible()
    expect(apiClient.post).not.toHaveBeenCalled()
    validar(codigo)
    expect(await screen.findByText('Pase sustituido: solicita la versión vigente')).toBeVisible()
    expect(screen.queryByRole('button',{name:'Registrar ingresos con pase'})).not.toBeInTheDocument()
  })
})
