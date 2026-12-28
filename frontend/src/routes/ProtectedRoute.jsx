import { useEffect } from 'react'
import { Navigate, Outlet, useLocation } from 'react-router'
import { LoadingState } from '../components/ui/LoadingState'
import { useAuth } from '../hooks/useAuth'

// Una transición entre aplicaciones carga su punto de entrada independiente.
export function OpenOperations({ entry = false }) {
  const location = useLocation()
  const target = entry ? '/operaciones/' : location.pathname + location.search
  useEffect(() => { window.location.replace(target) }, [target])
  return <main className="route-loader"><p>Abriendo RFM Operaciones…</p><a className="button button--secondary" href={target}>Continuar a Operaciones</a></main>
}

export function ProtectedRoute() {
  const { isAuthenticated, isCheckingSession, user } = useAuth()
  const location = useLocation()

  if (isCheckingSession) {
    return (
      <main className="route-loader">
        <LoadingState label="Validando sesion" />
      </main>
    )
  }

  if (!isAuthenticated) {
    return <Navigate replace state={{ from: location }} to="/login" />
  }

  if (user?.is_staff === false) {
    return <OpenOperations entry />
  }
  return <Outlet />
}
