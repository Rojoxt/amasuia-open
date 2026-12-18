import { PanelLeftOpen, PenSquare } from 'lucide-react'
import { useEffect, useState } from 'react'
import ChatSidebar from '../components/assistant/ChatSidebar'
import ChatView from '../components/assistant/ChatView'
import useAssistant from '../components/assistant/useAssistant'
import useStore from '../store/useStore'

// /soporte = la vista de chat a pantalla completa, clon estructural
// de ChatGPT: sidebar con historial agrupado + columna de
// conversación centrada. Sin navbar del portal — la navegación
// vive en el sidebar (como ChatGPT). Funciona anónimo vía
// device_id; al iniciar sesión las sesiones se reclaman a la
// cuenta. Los chips simulan quejas no típicas para mostrar cómo
// el router deriva al especialista correcto.
const DEMO_PROMPTS = [
  'Un vecino instaló una cámara que apunta a mi casa',
  'Escucho golpes y gritos de madrugada en mi cuadra',
  'Me llegó un mensaje de extorsión por WhatsApp',
  'Mi cámara graba pero los eventos no llegan',
]

export default function Soporte() {
  const [sidebarOpen, setSidebarOpen] = useState(
    () => typeof window === 'undefined' || window.innerWidth >= 1024
  )
  const { sessions, sessionId, refreshSessions, openSession, newSession, setOpen } =
    useAssistant()
  const user = useStore((s) => s.user)

  // El widget flotante no debe duplicar el chat en esta página.
  useEffect(() => {
    setOpen(false)
    refreshSessions()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const handleSelect = async (id) => {
    await openSession(id)
    if (window.innerWidth < 1024) setSidebarOpen(false)
  }

  const handleNew = async () => {
    await newSession()
    if (window.innerWidth < 1024) setSidebarOpen(false)
  }

  return (
    <div className="h-dvh flex bg-canvas text-white overflow-hidden">
      {sidebarOpen && (
        <>
          {/* Backdrop móvil */}
          <div
            className="fixed inset-0 bg-black/60 z-30 lg:hidden"
            onClick={() => setSidebarOpen(false)}
            onKeyDown={(e) => e.key === 'Escape' && setSidebarOpen(false)}
            role="button"
            tabIndex={-1}
            aria-label="Cerrar historial"
          />
          <aside className="fixed lg:static inset-y-0 left-0 z-40 w-72 lg:w-64 xl:w-72 shrink-0">
            <ChatSidebar
              sessions={sessions}
              activeId={sessionId}
              onSelect={handleSelect}
              onNew={handleNew}
              onClose={() => setSidebarOpen(false)}
              user={user}
            />
          </aside>
        </>
      )}

      <main className="flex-1 flex flex-col min-w-0">
        {/* Barra superior slim — toggle sidebar + acción de chat nuevo */}
        <header className="flex items-center gap-1 px-3 py-2.5 border-b border-zinc-800/80">
          {!sidebarOpen && (
            <>
              <button
                onClick={() => setSidebarOpen(true)}
                className="p-2 rounded-lg text-zinc-400 hover:text-white hover:bg-zinc-800 transition"
                title="Abrir historial"
              >
                <PanelLeftOpen className="w-4.5 h-4.5" />
              </button>
              <button
                onClick={handleNew}
                className="p-2 rounded-lg text-zinc-400 hover:text-white hover:bg-zinc-800 transition"
                title="Nuevo chat"
              >
                <PenSquare className="w-4.5 h-4.5" />
              </button>
            </>
          )}
          <span className="ml-1 text-sm font-semibold text-zinc-200">
            Asistente AmasuIA
          </span>
        </header>

        <div className="flex-1 min-h-0">
          <ChatView full bare quickPrompts={DEMO_PROMPTS} />
        </div>
      </main>
    </div>
  )
}
