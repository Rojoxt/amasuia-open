import { useEffect, useState } from 'react'
import { MapPin, Loader2 } from 'lucide-react'
import { vigilanciaAPI } from '../services/api'

// Muestra el distrito que el backend derivará del punto elegido —
// el mismo point-in-polygon que corre al crear el sitio (UBIGEO).
// Así el usuario confirma su jurisdicción ANTES de enviar el form.
export default function DistrictHint({ lat, lon }) {
  const [state, setState] = useState(null) // {label, matched} | 'loading'

  const la = parseFloat(lat)
  const lo = parseFloat(lon)
  const ok = Number.isFinite(la) && Number.isFinite(lo)

  useEffect(() => {
    if (!ok) {
      setState(null)
      return
    }
    setState('loading')
    const t = setTimeout(async () => {
      try {
        const { data } = await vigilanciaAPI.geoReverse(la, lo)
        setState(data?.matched
          ? { label: data.label }
          : { label: null })
      } catch {
        setState({ label: null, error: true })
      }
    }, 400) // debounce — el pin se arrastra
    return () => clearTimeout(t)
  }, [ok, la, lo])

  if (!ok || !state) return null

  return (
    <p className="mt-1.5 text-xs flex items-center gap-1.5">
      {state === 'loading' ? (
        <>
          <Loader2 className="w-3 h-3 animate-spin text-primary-400" />
          <span className="text-gray-400">Detectando distrito…</span>
        </>
      ) : state.label ? (
        <>
          <MapPin className="w-3 h-3 text-green-400" />
          <span className="text-green-300">Jurisdicción: {state.label}</span>
        </>
      ) : (
        <>
          <MapPin className="w-3 h-3 text-amber-400" />
          <span className="text-amber-300">
            {state.error
              ? 'No se pudo verificar el distrito'
              : 'Fuera del catálogo de distritos — el sitio quedará sin jurisdicción municipal'}
          </span>
        </>
      )}
    </p>
  )
}
