import { Bot, LayoutGrid, Search, PenSquare, X } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { isStaffToken } from '../../lib/jwt'
import useStore from '../../store/useStore'

// Sidebar del chat a pantalla completa — clon estructural de ChatGPT:
// marca + nuevo chat + buscador + historial agrupado por fecha +
// footer con acceso al portal y al usuario.

const AGENT_LABEL = {
  'amasuia.tecnico': 'Soporte técnico',
  'amasuia.install': 'Instalación',
  'amasuia.policia': 'Asistente vecinal',
  'amasuia.comercial': 'Asistente comercial',
  'amasuia.router': 'Asistente',
}

function sessionDate(s) {
  const d = new Date(s.updated_at || s.last_message_at || s.created_at || 0)
  return Number.isNaN(d.getTime()) ? null : d
}

function groupSessions(sessions) {
  const now = new Date()
  const startToday = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  const groups = { Hoy: [], Ayer: [], 'Últimos 7 días': [], Anteriores: [] }
  for (const s of sessions) {
    const d = sessionDate(s)
    const age = d ? startToday - d : Infinity
    if (d && age < 0) groups.Hoy.push(s)
    else if (age < 86400000) groups.Ayer.push(s)
    else if (age < 7 * 86400000) groups['Últimos 7 días'].push(s)
    else groups.Anteriores.push(s)
  }
  return Object.entries(groups).filter(([, items]) => items.length > 0)
}

export default function ChatSidebar({
  sessions = [],
  activeId,
  onSelect,
  onNew,
  onClose,
  user,
}) {
  const [query, setQuery] = useState('')
  const token = useStore((s) => s.token)
  // Mismo criterio que IntranetNavbar: staff → panel, ciudadano
  // registrado → portal, anónimo → landing.
  const homeTo = token ? (isStaffToken(token) ? '/dashboard' : '/mi-cuenta') : '/'

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return sessions
    return sessions.filter((s) =>
      (s.title || 'Conversación').toLowerCase().includes(q)
    )
  }, [sessions, query])

  const groups = useMemo(() => groupSessions(filtered), [filtered])

  return (
    <div className="flex flex-col h-full w-full bg-canvas border-r border-zinc-800">
      {/* Marca + cerrar */}
      <div className="flex items-center gap-2 px-4 py-4">
        <Link to={homeTo} title="Ir al inicio" className="flex items-center gap-2 flex-1 min-w-0 group">
          <Bot className="w-6 h-6 text-primary-400 shrink-0" />
          <div className="flex-1 min-w-0">
            <div className="text-base font-bold text-white leading-none group-hover:text-primary-300 transition">amasuIA</div>
            <div className="text-[10px] text-zinc-400 mt-0.5">Asistente ciudadano</div>
          </div>
        </Link>
        {onClose && (
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-zinc-400 hover:text-white hover:bg-zinc-800 lg:hidden"
            title="Cerrar historial"
          >
            <X className="w-4 h-4" />
          </button>
        )}
      </div>

      {/* Nuevo chat */}
      <div className="px-3 pb-2">
        <button
          onClick={onNew}
          className="w-full flex items-center gap-2.5 rounded-xl border border-zinc-700 hover:border-zinc-500 hover:bg-zinc-800/60 px-3 py-2.5 text-base text-zinc-200 transition"
        >
          <PenSquare className="w-4 h-4 text-primary-400" />
          Nuevo chat
        </button>
      </div>

      {/* Buscador */}
      <div className="px-3 pb-3">
        <div className="flex items-center gap-2 rounded-lg bg-canvas border border-zinc-800 px-2.5 py-1.5">
          <Search className="w-3.5 h-3.5 text-zinc-400 shrink-0" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Buscar chats"
            className="w-full bg-transparent text-sm text-zinc-200 placeholder-zinc-600 focus:outline-none"
          />
        </div>
      </div>

      {/* Historial */}
      <div className="flex-1 overflow-y-auto px-3 pb-3">
        {groups.length === 0 && (
          <p className="text-[11px] text-zinc-600 px-2 py-3">
            {query ? 'Sin resultados' : 'Tus conversaciones aparecerán aquí'}
          </p>
        )}
        {groups.map(([label, items]) => (
          <div key={label} className="mb-3">
            <div className="px-2 pb-1 text-[10px] font-semibold uppercase tracking-wider text-zinc-600">
              {label}
            </div>
            {items.map((s) => (
              <button
                key={s.id}
                onClick={() => onSelect(s.id)}
                className={`w-full text-left px-2.5 py-2 rounded-lg text-[13px] truncate transition ${
                  s.id === activeId
                    ? 'bg-zinc-800 text-white'
                    : 'text-zinc-400 hover:bg-zinc-800/60 hover:text-zinc-200'
                }`}
                title={s.title || 'Conversación'}
              >
                {s.title || 'Conversación'}
                {s.agent_target && AGENT_LABEL[s.agent_target] && (
                  <span className="text-zinc-600"> · {AGENT_LABEL[s.agent_target]}</span>
                )}
              </button>
            ))}
          </div>
        ))}
      </div>

      {/* Footer: portal + usuario */}
      <div className="border-t border-zinc-800 px-3 py-3 space-y-1">
        <Link
          to="/mi-cuenta"
          className="flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] text-zinc-400 hover:bg-zinc-800/60 hover:text-zinc-200 transition"
        >
          <LayoutGrid className="w-4 h-4" /> Volver al portal
        </Link>
        <div className="flex items-center gap-2.5 rounded-lg px-2.5 py-2">
          <span className="w-6 h-6 rounded-full bg-primary-600/30 text-primary-300 flex items-center justify-center text-[11px] font-bold shrink-0">
            {(user?.name || user?.email || 'U')[0].toUpperCase()}
          </span>
          <span className="text-[13px] text-zinc-300 truncate">
            {user?.name || user?.email || 'Invitado'}
          </span>
        </div>
      </div>
    </div>
  )
}
