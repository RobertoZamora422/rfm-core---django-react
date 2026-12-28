import { NavLink, Outlet, useLocation, useNavigate } from 'react-router'
import { ArrowUpRight, LogOut, UserRound } from 'lucide-react'
import { useAuth } from '../hooks/useAuth'
import { areasPermitidas, roleLabel } from './roles'

export function OperationsLayout() {
  const { user, logout } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const fecha = new URLSearchParams(location.search).get('fecha')
  const search = fecha ? '?fecha='+encodeURIComponent(fecha) : ''
  const displayName = user?.nombre_completo || user?.username || 'Usuario'

  async function leave() {
    await logout()
    navigate('/operaciones/login', { replace: true })
  }

  return <div className="ops-shell">
    <a href="#contenido-operaciones" className="skip-link">Saltar al contenido</a>
    <header className="ops-header">
      <div className="ops-header__inner">
        <div className="ops-brand">
          <span className="ops-brand__mark" aria-hidden="true">RFM</span>
          <div><strong>Operaciones</strong><span>Rancho Flor María</span></div>
        </div>
        <div className="ops-account">
          {user?.is_staff && <a className="ops-core-link" href="/inicio">RFM CORE <ArrowUpRight size={15} aria-hidden="true" /></a>}
          <div className="ops-user"><UserRound size={18} aria-hidden="true"/><div><strong>{displayName}</strong><small>{roleLabel(user)}</small></div></div>
          <button className="ops-logout" type="button" aria-label="Cerrar sesión" title="Cerrar sesión" onClick={leave}><LogOut size={19} aria-hidden="true"/><span>Salir</span></button>
        </div>
      </div>
      {import.meta.env.MODE === 'ensayo' && <div className="ops-environment">Entorno de ensayo · Solo datos ficticios</div>}
    </header>
    <div className="ops-navigation">
      <nav aria-label="Áreas de Operaciones" className="ops-navigation__inner">
        {areasPermitidas(user).map(({ id, path, label, icon: Icon }) =>
          <NavLink key={id} to={{ pathname: path, search }} end
            className={({ isActive }) => 'ops-nav-link' + (isActive ? ' ops-nav-link--active' : '')}>
            <Icon aria-hidden="true" size={21}/><span>{label}</span>
          </NavLink>
        )}
      </nav>
    </div>
    <main id="contenido-operaciones" className="ops-content" tabIndex={-1}><Outlet /></main>
  </div>
}
