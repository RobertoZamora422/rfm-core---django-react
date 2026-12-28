import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'
import { AuthProvider } from './hooks/AuthProvider.jsx'
import './index.css'

// El HTML específico se sirve directamente en ensayo; el fallback SPA del
// hosting estático también puede abrir una ruta profunda de Operaciones.
if (/^\/operaciones(?:\/|$)/.test(window.location.pathname)) {
  void import('./operaciones/main.jsx')
} else {
  void import('./App.jsx').then(({ default: App }) => {
    createRoot(document.getElementById('root')).render(
      <StrictMode><BrowserRouter><AuthProvider><App /></AuthProvider></BrowserRouter></StrictMode>,
    )
  })
}
