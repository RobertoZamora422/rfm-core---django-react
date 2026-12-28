import {
  BarChart3,
  CalendarDays,
  BriefcaseBusiness,
  ClipboardList,
  FileBarChart,
  Home,
  Package,
  Receipt,
  Settings,
  Tags,
  Users,
  WalletCards,
} from 'lucide-react'

export const navigationSections = [
  {
    title: 'Principal',
    items: [
      { label: 'Inicio', path: '/inicio', icon: Home },
      { label: 'Operaciones', path: '/operaciones', icon: CalendarDays },
      { label: 'Dashboard financiero', path: '/dashboard-financiero', icon: BarChart3 },
    ],
  },
  {
    title: 'Comercial',
    items: [
      { label: 'Cotizaciones', path: '/cotizaciones', icon: ClipboardList },
      { label: 'Contratos', path: '/contratos', icon: BriefcaseBusiness },
      { label: 'Paquetes', path: '/paquetes', icon: Package },
      { label: 'Tipos de evento', path: '/tipos-evento', icon: Tags },
      { label: 'Personas', path: '/personas', icon: Users },
    ],
  },
  {
    title: 'Finanzas',
    items: [
      { label: 'Costos directos', path: '/costos-directos', icon: Receipt },
      { label: 'Gastos', path: '/gastos', icon: WalletCards },
      { label: 'Reportes', path: '/reportes', icon: FileBarChart },
    ],
  },
  {
    title: 'Sistema',
    items: [{ label: 'Configuración', path: '/configuracion', icon: Settings }],
  },
]
