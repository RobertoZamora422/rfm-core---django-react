/**
 * Preparación de la API antes y durante el horario de servicio.
 * El endpoint health no consulta PostgreSQL.
 * No publicar este Worker hasta comprobar las cuotas del plan gratuito.
 */
export default {
  async scheduled(_controller, env) {
    const url = new URL('/api/health/', env.RFM_API_ORIGIN)
    if (url.protocol !== 'https:') throw new Error('Se requiere una API HTTPS.')
    const response = await fetch(url, {method: 'GET', cache: 'no-store', redirect: 'error',
      signal: AbortSignal.timeout(90000)})
    if (!response.ok) throw new Error('API no disponible: HTTP '+response.status)
    const body = await response.json()
    if (body.status !== 'ok' || body.service !== 'rfm-core-backend') {
      throw new Error('Respuesta de salud inesperada.')
    }
  },
}
