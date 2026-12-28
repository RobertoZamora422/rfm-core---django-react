import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router'
import { AuthProvider } from '../hooks/AuthProvider'
import { OperationsApp } from './OperationsApp'
import '../index.css'
import './workspace.css'

createRoot(document.getElementById('root')).render(
  <StrictMode><BrowserRouter><AuthProvider><OperationsApp /></AuthProvider></BrowserRouter></StrictMode>,
)
