// Chrome estilo Google/Dentario para los mapas — spec MAPA-ESTILO-GOOGLE.md.
// GoogleMapControls debe montarse como hijo de <MapContainer> (usa useMap).

import { useEffect, useRef } from 'react'
import { useMap } from 'react-leaflet'
import L from 'leaflet'
import { Plus, Minus, Crosshair, X } from 'lucide-react'

const controlBtn =
  'p-2 hover:bg-white/10 text-gray-200 transition-colors cursor-pointer'

// Estos controles viven DENTRO del <MapContainer>: sin cortar la
// propagación, cada click/scroll en un botón llega al mapa de Leaflet
// (p. ej. click-to-place movía la cámara bajo el toggle satélite/mapa).
function useDomControl() {
  const ref = useRef(null)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    L.DomEvent.disableClickPropagation(el)
    L.DomEvent.disableScrollPropagation(el)
  }, [])
  return ref
}

export function GoogleMapControls({ fitPoints }) {
  const map = useMap()
  const canFit = Array.isArray(fitPoints) && fitPoints.length > 0
  const fitAll = () => {
    if (!canFit) return
    if (fitPoints.length === 1) {
      map.setView(fitPoints[0], Math.max(map.getZoom(), 15), { animate: true })
    } else {
      map.fitBounds(fitPoints, { padding: [48, 48], maxZoom: 15 })
    }
  }
  const ref = useDomControl()
  return (
    <div ref={ref} className="absolute top-3 right-3 z-[1000] flex flex-col gap-1.5">
      <div className="bg-slate-900/95 rounded-xl shadow-lg border border-white/10 overflow-hidden flex flex-col">
        <button
          type="button"
          onClick={() => map.zoomIn()}
          aria-label="Acercar mapa"
          className={`${controlBtn} border-b border-white/10`}
        >
          <Plus className="w-3.5 h-3.5" />
        </button>
        <button
          type="button"
          onClick={() => map.zoomOut()}
          aria-label="Alejar mapa"
          className={`${controlBtn} border-b border-white/10`}
        >
          <Minus className="w-3.5 h-3.5" />
        </button>
        {canFit && (
          <button
            type="button"
            onClick={fitAll}
            aria-label="Centrar en todos"
            title="Centrar en todos"
            className={controlBtn}
          >
            <Crosshair className="w-3.5 h-3.5" />
          </button>
        )}
      </div>
    </div>
  )
}

export function MapBadge({ children }) {
  const ref = useDomControl()
  return (
    <div ref={ref} className="absolute top-3 left-3 z-[1000]">
      <div className="bg-slate-900/95 px-3 py-1.5 rounded-xl shadow-lg border border-white/10 flex items-center gap-2 text-xs font-semibold text-gray-200">
        <span className="w-2 h-2 rounded-full bg-emerald-500" />
        {children}
      </div>
    </div>
  )
}

export function MapModeToggle({ options, value, onChange }) {
  const ref = useDomControl()
  return (
    <div ref={ref} className="absolute top-3 left-1/2 -translate-x-1/2 z-[1000] flex rounded-xl overflow-hidden border border-white/10 shadow-lg bg-slate-900/95">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          onClick={() => onChange(o.value)}
          aria-pressed={value === o.value}
          className={`px-3 py-1.5 text-xs font-semibold transition-colors cursor-pointer ${
            value === o.value
              ? 'bg-accent-600 text-white'
              : 'text-gray-300 hover:bg-white/10'
          }`}
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}

export function GooglePopupCard({ onClose, children }) {
  const ref = useDomControl()
  return (
    <div ref={ref} className="absolute bottom-3 left-3 right-3 md:left-auto md:right-3 md:w-80 z-[1000]">
      <div className="relative bg-slate-900/95 p-3.5 shadow-lg border border-white/10 rounded-xl">
        <button
          type="button"
          onClick={onClose}
          aria-label="Cerrar detalle"
          className="absolute top-2 right-2 p-1 rounded-md text-gray-400 hover:text-white hover:bg-white/10 transition-colors cursor-pointer"
        >
          <X className="w-3.5 h-3.5" />
        </button>
        {children}
      </div>
    </div>
  )
}
