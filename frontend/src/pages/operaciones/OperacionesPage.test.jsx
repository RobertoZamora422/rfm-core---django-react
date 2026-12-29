import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter, useLocation } from 'react-router'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { AuthContext } from '../../hooks/AuthContext'
import { apiClient } from '../../services/apiClient'
import { OperationsApp } from '../../operaciones/OperationsApp'
import { fechaValida, hoyEcuador } from '../../operaciones/fechas'

vi.mock('../../services/apiClient',()=>({apiClient:{get:vi.fn(),post:vi.fn(),put:vi.fn()},DATA_CHANGED_EVENT:'test:op'}))
const fecha=hoyEcuador()
const grupo={id:1,grupo:'Coral',codigo:'grupo-prueba',personas:17,ingresados:0,hora:'19:30:00',activa:true,mesa:'3',version:1}
function CurrentLocation() {
  const location = useLocation()
  return <div data-testid="ruta">{location.pathname}{location.search}</div>
}
function renderPage(rol, initial='/operaciones/', authenticated=true, ocupacion=null, extras={}){
  apiClient.get.mockImplementation(async url=>({data:url.includes('/semana/')?{hoy:fecha,dias:[{fecha,grupos:1,personas:17}]}:url.includes('/movimientos/')?extras.movimientos??[]:url.includes('/extractos/')?[]:{
    fecha,configurada:true,umbral_alerta:250,ocupacion:ocupacion??{umbral:250,pico_previsto:17,pico_posible:17,estado:'normal',grupos_horario_incompleto:1},personas:17,edicion:'Navideña',
    grupos:[rol==='puerta'?grupo:{...grupo,responsable:'Responsable prueba',total:35700,pagado:15000,saldo:20700,tarifa:2100,menu:'Navideño',cobrables:17,avisos:[],faltantes:[],...extras.grupo}],
    ...extras.jornada,
  }}))
  return render(<AuthContext.Provider value={{isAuthenticated:authenticated,isCheckingSession:false,login:vi.fn(),logout:vi.fn(),user:authenticated?{username:'usuario-ensayo',operaciones_habilitado:extras.habilitado??true,rol_operaciones:rol,is_staff:rol==='administracion'}:null}}>
    <MemoryRouter initialEntries={[initial]}><OperationsApp/><CurrentLocation/></MemoryRouter>
  </AuthContext.Provider>)
}
describe('Aplicación independiente de Operaciones',()=>{
  beforeEach(()=>{vi.clearAllMocks();apiClient.post.mockResolvedValue({data:{resultado:'ingreso'}})})
  it('puerta registra tandas y nunca solicita caja incluso al intentar abrir Caja',async()=>{
    renderPage('puerta','/operaciones/caja')
    await screen.findByText('Coral')
    expect(screen.getByTestId('ruta')).toHaveTextContent('/operaciones/puerta')
    expect(screen.queryByRole('link',{name:'Caja'})).not.toBeInTheDocument()
    expect(screen.queryByRole('link',{name:'RFM CORE'})).not.toBeInTheDocument()
    expect(apiClient.get.mock.calls.every(([url])=>!url.includes('/movimientos/')&&!url.includes('/extractos/'))).toBe(true)
    fireEvent.click(screen.getByRole('button',{name:'Registrar entrada'}))
    fireEvent.change(screen.getByLabelText('Personas que ingresan ahora'),{target:{value:'7'}})
    fireEvent.click(screen.getByRole('button',{name:'Guardar'}))
    await waitFor(()=>expect(apiClient.post).toHaveBeenCalledWith(expect.stringContaining('/grupos/1/entrada/'),expect.objectContaining({cantidad:7,intento:expect.any(String)})))
    expect(await screen.findByRole('status')).toHaveTextContent('Operación guardada')
  })
  it('administración tiene sus cinco áreas y puede abrir CORE sin el menú de CORE',async()=>{
    renderPage('administracion','/operaciones/agenda?fecha='+fecha)
    await screen.findByText('Coral')
    expect(screen.getByRole('navigation',{name:'Áreas de Operaciones'})).toBeInTheDocument()
    expect(screen.queryByRole('navigation',{name:'Navegacion principal'})).not.toBeInTheDocument()
    expect(screen.getByRole('link',{name:'RFM CORE'})).toHaveAttribute('href','/inicio')
    expect(screen.getByRole('link',{name:'Cocina y montaje'})).toBeInTheDocument()
    expect(screen.getByRole('link',{name:'Mensajes'})).toBeInTheDocument()
    expect(screen.getByRole('button',{name:'Confirmar grupo'})).toBeDisabled()
    expect(apiClient.get.mock.calls.every(([url])=>!url.includes('/extractos/'))).toBe(true)
    fireEvent.click(screen.getByRole('link',{name:'Caja'}))
    expect(screen.getByTestId('ruta')).toHaveTextContent('/operaciones/caja?fecha='+fecha)
    expect(await screen.findByText('Comprobantes sin aplicar')).toBeInTheDocument()
    await waitFor(()=>expect(apiClient.get).toHaveBeenCalledWith('/operaciones/extractos/'))
    expect(screen.getAllByRole('button',{name:'Registrar comprobante'}).length).toBeGreaterThan(0)
  })
  it('cocina tiene acceso directo y ninguna consulta de movimientos o extractos',async()=>{
    renderPage('servicio','/operaciones/')
    await screen.findByText('Coral')
    expect(screen.getByTestId('ruta')).toHaveTextContent('/operaciones/servicio')
    expect(screen.getByRole('button',{name:'Cerrar cocina'})).toBeInTheDocument()
    expect(screen.queryByRole('link',{name:'Agenda'})).not.toBeInTheDocument()
    expect(screen.queryByText('Por cobrar')).not.toBeInTheDocument()
    expect(apiClient.get.mock.calls.every(([url])=>!url.includes('/movimientos/')&&!url.includes('/extractos/'))).toBe(true)
  })
  it('atención consulta alertas y ficha, no caja ni datos monetarios',async()=>{
    renderPage('atencion','/operaciones/caja')
    await screen.findByText('Coral')
    expect(screen.getByTestId('ruta')).toHaveTextContent('/operaciones/agenda')
    expect(screen.getByText('Ficha completa')).toBeInTheDocument()
    expect(screen.queryByText('Por cobrar')).not.toBeInTheDocument()
    expect(screen.queryByRole('link',{name:'Caja'})).not.toBeInTheDocument()
    expect(apiClient.get.mock.calls.every(([url])=>!url.includes('/movimientos/')&&!url.includes('/extractos/'))).toBe(true)
  })
  it('las rutas operativas privadas usan el propio acceso',async()=>{
    renderPage('administracion','/operaciones/caja?fecha='+fecha,false)
    expect(await screen.findByRole('heading',{name:'RFM Operaciones'})).toBeInTheDocument()
    expect(screen.getByTestId('ruta')).toHaveTextContent('/operaciones/login')
    expect(apiClient.get).not.toHaveBeenCalled()
  })
  it('no abre el módulo hasta que el servidor lo habilite, incluso para administración',async()=>{
    renderPage('administracion','/operaciones/agenda',true,null,{habilitado:false})
    expect(await screen.findByRole('heading',{name:'Acceso no habilitado'})).toBeInTheDocument()
    expect(screen.getByRole('link',{name:'Volver a RFM CORE'})).toHaveAttribute('href','/inicio')
    expect(apiClient.get).not.toHaveBeenCalled()
  })
  it('un usuario no asignado no accede a la operación',async()=>{
    renderPage(null)
    expect(await screen.findByRole('heading',{name:'Acceso no habilitado'})).toBeInTheDocument()
    expect(apiClient.get).not.toHaveBeenCalled()
  })
  it('filtra grupos por saldo sin alterar su identidad ni fecha',async()=>{
    renderPage('administracion','/operaciones/agenda')
    await screen.findByText('Coral')
    fireEvent.change(screen.getByLabelText('Filtrar grupos'),{target:{value:'vencidos'}})
    expect(screen.queryByText('Coral')).not.toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Filtrar grupos'),{target:{value:'saldo'}})
    expect(screen.getByText('Coral')).toBeInTheDocument()
  })
  it('despliega la advertencia simultánea y configura su referencia sin aforo',async()=>{
    renderPage('administracion','/operaciones/agenda',true,{umbral:250,pico_previsto:260,pico_posible:260,estado:'prevista',momento_previsto:'2026-12-28T20:00',grupos_horario_incompleto:0})
    await screen.findByText('Coral')
    expect(screen.getByRole('alert')).toHaveTextContent('260 personas previstas simultáneamente')
    expect(screen.getByRole('alert')).toHaveTextContent('no bloquea reservas')
    expect(screen.queryByText('Puestos libres')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button',{name:'Configurar'}))
    expect(screen.getByLabelText('Umbral de advertencia simultánea (personas)')).toHaveValue(250)
    expect(screen.queryByLabelText('Puestos disponibles')).not.toBeInTheDocument()
  })
  it('permite distinguir una coincidencia posible por falta de horarios',async()=>{
    renderPage('administracion','/operaciones/agenda',true,{umbral:250,pico_previsto:160,pico_posible:280,estado:'posible',momento_posible:'2026-12-28T20:00',grupos_horario_incompleto:2})
    await screen.findByText('Coral')
    expect(screen.getByRole('alert')).toHaveTextContent('280 personas podrían coincidir')
    expect(screen.getByText(/2 grupo\(s\) con horario incompleto/)).toBeInTheDocument()
  })
  it('impide usar un comprobante disputado y omite inclusión si ya existe un pago disputado',async()=>{
    renderPage('administracion','/operaciones/caja',true,null,{
      movimientos:[{id:2,verificado:true,discrepancia:true,aplicable:false,valor:15000,pagador:'Banco de ensayo',cuenta:'Pichincha',referencia:'PRUEBA',fecha}],
      grupo:{discrepancia_bancaria:true},
      jornada:{conciliada:false,motivo_revision:'discrepancia_bancaria',huella_revision:'a'.repeat(64),conflictos_aplicados:[{grupo:'Coral',movimiento_id:1,valor:15000,cuenta:'Pichincha',referencia:'PRUEBA-APLICADO'}]}
    })
    expect(await screen.findByText('Pago en revisión')).toBeInTheDocument()
    expect(screen.getByText('Discrepancia bancaria · no aplicable')).toBeInTheDocument()
    expect(screen.getByRole('button',{name:'Confirmar grupo'})).toBeDisabled()
    fireEvent.click(screen.getByRole('button',{name:'Revisar jornada'}))
    expect(screen.queryByRole('option',{name:'Sí, verifiqué que no duplica CORE'})).not.toBeInTheDocument()
  })
  it('envía la huella de los registros que la administración revisó',async()=>{
    const huella='b'.repeat(64)
    renderPage('administracion','/operaciones/caja',true,null,{jornada:{huella_revision:huella,conciliada:false}})
    fireEvent.click(await screen.findByRole('button',{name:'Revisar jornada'}))
    fireEvent.change(screen.getByLabelText('Incluir en el consolidado'),{target:{value:'true'}})
    fireEvent.change(screen.getByLabelText('Evidencia de revisión'),{target:{value:'Cotejo de prueba'}})
    fireEvent.click(screen.getByRole('button',{name:'Guardar'}))
    await waitFor(()=>expect(apiClient.post).toHaveBeenCalledWith(expect.stringContaining('/conciliar/'),{incluir:true,nota:'Cotejo de prueba',huella_revision:huella}))
  })
  it('rechaza fechas inexistentes o fuera de los límites del backend',()=>{
    expect(fechaValida('2026-02-30')).toBe(false)
    expect(fechaValida('2101-01-01')).toBe(false)
    expect(fechaValida('2000-02-29')).toBe(true)
  })
})
