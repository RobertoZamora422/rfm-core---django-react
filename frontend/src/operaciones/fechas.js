export const hoyEcuador = () => new Intl.DateTimeFormat('en-CA', {
  timeZone: 'America/Guayaquil', year: 'numeric', month: '2-digit', day: '2-digit',
}).format(new Date())

export function fechaValida(value) {
  if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value) || value < '2000-01-01' || value > '2100-12-31') return false
  const date = new Date(value + 'T12:00:00Z')
  return !Number.isNaN(date.getTime()) && date.toISOString().slice(0, 10) === value
}

export const shift = (d, n) => {
  const value = new Date(Date.parse(d + 'T12:00:00Z') + 86400000 * n).toISOString().slice(0, 10)
  return fechaValida(value) ? value : d
}
export const dateLabel = (d, options = { weekday: 'long', day: 'numeric', month: 'long' }) =>
  new Intl.DateTimeFormat('es-EC', { timeZone: 'UTC', ...options }).format(new Date(d + 'T12:00:00Z'))
