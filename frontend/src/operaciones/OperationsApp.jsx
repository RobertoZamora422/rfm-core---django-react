import { Navigate, Outlet, Route, Routes, useLocation, useSearchParams } from 'react-router'
import { useAuth } from '../hooks/useAuth'
import { LoadingState } from '../components/ui/LoadingState'
import { Button } from '../components/ui/Button'
import { LoginPage } from '../pages/LoginPage'
import { MensajesPage } from '../pages/operaciones/MensajesPage'
import { OperacionesPage } from '../pages/operaciones/OperacionesPage'
import { OperationsLayout } from './OperationsLayout'
import { areasPermitidas } from './roles'
import { fechaValida, hoyEcuador } from './fechas'

function AccessDenied() {
  const { logout, user } = useAuth()
  return <main className="route-loader">
    <div className="card">
      <h1>Acceso no habilitado</h1>
      <p>{user?.operaciones_habilitado !== true ? 'Operaciones todavía no está habilitado.' : 'Solicita a administración un rol de Operaciones para tu cuenta.'}</p>
      {user?.is_staff && <a className="button button--secondary" href="/inicio">Volver a RFM CORE</a>}
      <Button onClick={logout}>Cerrar sesión</Button>
    </div>
  </main>
}

function OperationsAccess() {
  const { isAuthenticated, isCheckingSession, user } = useAuth()
  const location = useLocation()
  if (isCheckingSession) return <main className="route-loader"><LoadingState label="Validando sesión" /></main>
  if (!isAuthenticated) return <Navigate replace state={{ from: location }} to="/operaciones/login" />
  if (!areasPermitidas(user).length) return <AccessDenied />
  return <Outlet />
}

function AreaRoute() {
  const { user } = useAuth()
  const location = useLocation()
  const [search, setSearch] = useSearchParams()
  const views = areasPermitidas(user)
  const cleanPath = location.pathname.replace(/\/$/, '')
  const area = views.find(v => v.path === cleanPath)
  if (!area) return <Navigate replace to={{ pathname: views[0].path, search: location.search }} />
  if (area.id === 'mensajes') return <MensajesPage />
  const requested = search.get('fecha')
  const fecha = fechaValida(requested) ? requested : hoyEcuador()
  return <OperacionesPage key={area.id} tab={area.tab} title={area.label} fecha={fecha}
    onFechaChange={(newDate) => { if (fechaValida(newDate)) setSearch({ fecha: newDate }) }} />
}

export function OperationsApp() {
  return <Routes>
    <Route path="/operaciones/login" element={<LoginPage workspace="operaciones" />} />
    <Route element={<OperationsAccess />}>
      <Route element={<OperationsLayout />}>
        <Route path="/operaciones/*" element={<AreaRoute />} />
      </Route>
    </Route>
    <Route path="*" element={<Navigate to="/operaciones/" replace />} />
  </Routes>
}
