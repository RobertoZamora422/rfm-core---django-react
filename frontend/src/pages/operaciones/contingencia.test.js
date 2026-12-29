import {describe,it,expect} from 'vitest'
import {listaContingencia} from './contingencia'
const grupo={id:5,activa:true,grupo:'Coral',codigo_pase:'RF-2345-6789-ABCD',mesa:'A',personas:17,ingresados:7,cobrables:19,menu:'Cena',pagado:12345,telefono_factura:'0990000000',identificacion:'1234567890'}
describe('Respaldo operativo de recepción y cocina',()=>{
  it('conserva información operativa y fecha del servidor, sin datos fiscales ni de pago',()=>{
    const txt=listaContingencia({tab:'Puerta',fecha:'2026-12-28',grupos:[grupo,{...grupo,id:6,activa:false}],generadoEn:'2026-12-29T00:00:00Z'})
    expect(txt).toContain('5 | Coral | RF-2345-6789-ABCD | A | 17 | 7 | 10')
    expect(txt).not.toContain('6 | Coral')
    expect(txt).not.toContain('0990000000')
    expect(txt).not.toContain('1234567890')
    expect(txt).not.toContain('12345')
    expect(txt).toContain('DUDOSA')
    expect(txt).toContain('Última consulta al servidor')
  })
  it('cocina recibe solo platos, menú y mesa con un registro manual de cambios',()=>{
    const txt=listaContingencia({tab:'Servicio',fecha:'2026-12-28',grupos:[grupo],generadoEn:'2026-12-28T20:00:00Z'})
    expect(txt).toContain('5 | Coral | Cena | A | 19')
    expect(txt).not.toContain(grupo.codigo_pase)
    expect(txt).toContain('CONTROL MANUAL DE CAMBIOS')
  })
})
