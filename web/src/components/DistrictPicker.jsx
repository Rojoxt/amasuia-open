import { useEffect, useRef, useState } from 'react'
import { Search, ChevronDown, MapPin } from 'lucide-react'
import { vigilanciaAPI } from '../services/api'

// Buscador del catálogo UBIGEO (GET /vigilancia/geo/units/) —
// devuelve {code, label} del distrito elegido. El código de 6
// dígitos es lo que se persiste/filtra; el label es solo display.
export default function DistrictPicker({ value, onChange, placeholder = 'Buscar distrito…' }) {
  const [q, setQ] = useState('')
  const [open, setOpen] = useState(false)
  const [options, setOptions] = useState([])
  const box = useRef(null)

  useEffect(() => {
    if (!open) return undefined
    const t = setTimeout(async () => {
      try {
        const { data } = await vigilanciaAPI.geoUnits({ q: q || undefined, level: 3, limit: 12 })
        setOptions(data)
      } catch {
        setOptions([])
      }
    }, 250)
    return () => clearTimeout(t)
  }, [q, open])

  useEffect(() => {
    const close = (e) => { if (!box.current?.contains(e.target)) setOpen(false) }
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [])

  return (
    <div ref={box} className="relative">
      <button type="button" onClick={() => setOpen(o => !o)}
        className="w-full flex items-center justify-between px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-sm text-left hover:border-white/20 transition">
        <span className={value ? 'text-white' : 'text-gray-500'}>
          {value?.label || placeholder}
        </span>
        <ChevronDown className="w-4 h-4 text-gray-400 shrink-0" />
      </button>
      {open && (
        <div className="absolute z-30 mt-1 w-full rounded-lg bg-slate-900 border border-white/10 shadow-xl overflow-hidden">
          <div className="flex items-center gap-2 px-3 py-2 border-b border-white/10">
            <Search className="w-3.5 h-3.5 text-gray-500" />
            <input autoFocus value={q} onChange={e => setQ(e.target.value)}
              placeholder="Nombre del distrito…"
              className="w-full bg-transparent text-sm text-white placeholder-gray-500 outline-none focusable" />
          </div>
          <ul className="max-h-52 overflow-y-auto custom-scrollbar">
            {options.length === 0 && (
              <li className="px-3 py-2 text-xs text-gray-500">Sin resultados</li>
            )}
            {options.map(u => (
              <li key={u.code}>
                <button type="button"
                  onClick={() => { onChange({ code: u.code, label: u.label }); setOpen(false); setQ('') }}
                  className="w-full px-3 py-2 text-left text-sm hover:bg-white/5 flex items-center gap-2">
                  <MapPin className="w-3.5 h-3.5 text-primary-400 shrink-0" />
                  <span className="text-gray-200">{u.label}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
