import { CalendarDays, WalletCards, Utensils, DoorOpen, MessageCircle } from 'lucide-react'

export const BASE_OPERACIONES = '/operaciones'
export const isOperationsPath = (path) => path === BASE_OPERACIONES || path.startsWith(BASE_OPERACIONES + '/')

const areas = [
  { id: 'agenda', path: '/operaciones/agenda', label: 'Agenda', tab: 'Agenda', icon: CalendarDays, roles: ['administracion', 'caja', 'atencion'] },
  { id: 'caja', path: '/operaciones/caja', label: 'Caja', tab: 'Caja', icon: WalletCards, roles: ['administracion', 'caja'] },
  { id: 'mensajes', path: '/operaciones/mensajes', label: 'Mensajes', icon: MessageCircle, roles: ['administracion', 'caja', 'atencion'] },
  { id: 'servicio', path: '/operaciones/servicio', label: 'Cocina y montaje', tab: 'Servicio', icon: Utensils, roles: ['administracion', 'servicio'] },
  { id: 'puerta', path: '/operaciones/puerta', label: 'Recepción', tab: 'Puerta', icon: DoorOpen, roles: ['administracion', 'puerta'] },
]
export const rolUsuario = (user) => user?.operaciones_habilitado === true ? (user.rol_operaciones ?? null) : null
export const areasPermitidas = (user) => areas.filter(a => a.roles.includes(rolUsuario(user)))
export const roleLabel = (user) => ({
  administracion: 'Administración', caja: 'Caja', atencion: 'Atención', servicio: 'Cocina y montaje', puerta: 'Recepción',
})[rolUsuario(user)] ?? 'Sin acceso'
