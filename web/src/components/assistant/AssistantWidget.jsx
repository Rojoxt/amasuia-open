import { useEffect } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Bot, X } from 'lucide-react'
import useAssistant from './useAssistant'
import ChatView from './ChatView'

// Burbuja flotante global del asistente unificado. Montada una sola
// vez en App.jsx — visible en landing e intranet. El botón "abrir en
// página" lleva a /asistente (vista completa con historial).

export default function AssistantWidget() {
  const { open, setOpen, init, unavailable } = useAssistant()
  const location = useLocation()

  useEffect(() => {
    // Precarga la sesión en segundo plano para que el primer mensaje
    // no espere la creación de sesión.
    init()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // En /asistente el chat ya está en página completa — no duplicar.
  // `unavailable`: la API aún no tiene chat_api desplegado.
  if (['/asistente', '/soporte'].includes(location.pathname) || unavailable) return null

  return (
    <>
      {/* Panel */}
      {open && (
        <div className="assistant-panel fixed bottom-20 right-4 sm:right-6 z-[60] flex flex-col h-[min(42rem,calc(100dvh-6rem-var(--public-nav-height,0px)))] bg-canvas w-[calc(100vw-2rem)] max-w-md rounded-2xl overflow-hidden shadow-2xl border border-zinc-700">
          <ChatView />
          <div className="shrink-0 bg-canvas border-t border-zinc-800 px-3 py-1.5 flex justify-end">
            <Link
              to="/asistente"
              onClick={() => setOpen(false)}
              className="text-[11px] text-primary-400 hover:underline"
            >
              Abrir en página completa →
            </Link>
          </div>
        </div>
      )}

      {/* Burbuja */}
      <button
        onClick={() => setOpen(!open)}
        aria-label={open ? 'Cerrar asistente' : 'Abrir asistente'}
        className="fixed bottom-4 right-4 sm:right-6 z-[60] size-11 sm:size-14 rounded-full bg-primary-600 hover:bg-primary-500 text-white shadow-xl flex items-center justify-center transition-transform hover:scale-105"
      >
        {open ? <X className="w-6 h-6" /> : <Bot className="w-6 h-6" />}
      </button>
    </>
  )
}
