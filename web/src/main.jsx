import React from 'react'
import ReactDOM from 'react-dom/client'
import { MotionConfig } from 'framer-motion'
import App from './App.jsx'
import './index.css'

// Chunks lazy de un deploy anterior desaparecen cuando S3 hace
// `--delete` (index viejo en memoria → import() falla). Vite emite
// `vite:preloadError` justo antes de rechazar el import: un reload
// trae el index.html nuevo y sus chunks. El flag en sessionStorage
// evita un bucle de reloads si la red está realmente caída.
window.addEventListener('vite:preloadError', (event) => {
  event.preventDefault()
  const last = Number(sessionStorage.getItem('chunk_reload_at') || 0)
  if (Date.now() - last > 30_000) {
    sessionStorage.setItem('chunk_reload_at', String(Date.now()))
    window.location.reload()
  }
})

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    {/* reducedMotion="user": respeta prefers-reduced-motion en todas
        las animaciones framer-motion del sitio — los transforms se
        degradan a fades de opacidad (transversal, un solo punto) */}
    <MotionConfig reducedMotion="user">
      <App />
    </MotionConfig>
  </React.StrictMode>,
)
