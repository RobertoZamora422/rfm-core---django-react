import {describe,it,expect} from 'vitest'
import {centavos,fechaISO,leerComprobante,leerTabla,sugerirColumnas,prepararCreditos} from './lecturaBanco'

describe('lectura de comprobantes',()=>{
  it('propone los datos etiquetados y conserva los ceros de referencia',()=>{
    const text='BANCO DE PRUEBA\nBanco receptor: Pichincha\nMonto transferido: $ 125,50\nNo. de transacción: 00013781\nFecha: 26/12/2026\nOrdenante: Ana Ejemplo\nCuenta destino: 123456789'
    expect(leerComprobante(text)).toEqual({cuenta:'Pichincha',valor:'125.50',referencia:'00013781',fecha:'2026-12-26',pagador:'Ana Ejemplo'})
  })
  it('no inventa banco receptor por encabezado ni usa saldo o cuenta',()=>{
    expect(leerComprobante('BANCO PICHINCHA\nSaldo disponible: USD 300,00\nCuenta: 123456789\nValor: 25,00')).toEqual({valor:'25.00'})
  })
  it('no elige entre referencias o montos contradictorios',()=>{
    expect(leerComprobante('Monto: 20,00\nValor: 21,00\nReferencia: SIM001\nComprobante: SIM002')).toEqual({})
  })
  it('interpreta importes sin redondeos ni formatos ambiguos',()=>{
    expect(centavos('1.234,56')).toBe(123456)
    expect(centavos('1,234.56')).toBe(123456)
    expect(centavos('1.234')).toBeNull()
    expect(centavos('-3,20',',')).toBe(-320)
    expect(centavos('0.01','.')).toBe(1)
    expect(centavos('1.2.3',',')).toBeNull()
  })
  it('valida fechas y preserva formatos de origen',()=>{
    expect(fechaISO('26/12/2026','DMY')).toBe('2026-12-26')
    expect(fechaISO('02/29/2024','MDY')).toBe('2024-02-29')
    expect(fechaISO('31/11/2026')).toBe('')
  })
})

describe('conciliación CSV',()=>{
  it('separa débitos y créditos por tipo con fechas y decimales',()=>{
    const t=leerTabla('Fecha;Referencia;Monto;Ordenante;Tipo\n26/12/2026;0001;125,50;"Ana; Ejemplo";CRÉDITO\n26/12/2026;0002;10,00;Otro;DÉBITO')
    const map=sugerirColumnas(t.headers)
    const x=prepararCreditos(t.rows,map,{decimal:',',formato:'DMY',modo:'tipo',tipos:'CRÉDITO'})
    expect(x.creditos).toEqual([{fecha:'2026-12-26',referencia:'0001',valor:12550,pagador:'Ana; Ejemplo'}])
    expect(x.omitidos).toBe(1)
    expect(x.errores).toEqual([])
  })
  it('separa importes negativos y rechaza filas sin referencia',()=>{
    const t=leerTabla('Fecha,Referencia,Monto\n2026-12-26,00001,50.00\n2026-12-26,0002,-20.00\n2026-12-26,,5.00')
    const x=prepararCreditos(t.rows,sugerirColumnas(t.headers),{decimal:'.',formato:'ISO',modo:'firmado'})
    expect(x.creditos.length).toBe(1)
    expect(x.omitidos).toBe(1)
    expect(x.errores.length).toBe(1)
  })
  it('rechaza CSV con un número de columnas desigual o mapeo repetido',()=>{
    expect(()=>leerTabla('Fecha,Referencia,Monto\n2026-12-26,001')).toThrow()
    expect(()=>prepararCreditos([['a','b','c']],{fecha:'0',referencia:'0',valor:'2'},{decimal:'.',modo:'firmado'})).toThrow()
  })
})
