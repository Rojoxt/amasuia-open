import { useCallback } from 'react'
import { Camera, RefreshCw } from 'lucide-react'
import { vigilanciaAPI } from '../services/api'
import { useLiveFrame } from '../hooks/useLiveFrame'
import Spinner from './Spinner'
import useStore from '../store/useStore'

// T43 — live-view-lite: thumbnails del último frame que subió el edge
// por cámara (POST /edge/live-frame/ → GET /staff/cameras/{id}/live/).
// Police-only en backend; los 404 significan "sin frame publicado aún".
const REFRESH_MS = 30000

function LiveThumb({ camera }) {
  const fetchFrame = useCallback(() => vigilanciaAPI.getLiveFrame(camera.id), [camera.id])
  const { url, ageS, loading, failed, refresh } = useLiveFrame(fetchFrame, REFRESH_MS)

  const stale = ageS === null || ageS > 600

  return (
    <div className="rounded-lg overflow-hidden bg-gray-900 border border-white/10">
      <div className="relative aspect-video bg-gray-800 flex items-center justify-center">
        {url ? (
          <img
            src={url}
            alt={`Live ${camera.name}`}
            className="w-full h-full object-cover"
          />
        ) : (
          <div className="text-gray-400 text-xs flex flex-col items-center gap-1 p-3">
            <Camera className="w-5 h-5" />
            <span>{loading ? <Spinner inline size="xs" /> : 'Sin frame'}</span>
          </div>
        )}
        <span
          className={`absolute top-1.5 right-1.5 text-[10px] px-1.5 py-0.5 rounded font-medium ${
            !failed && ageS !== null && !stale
              ? 'bg-green-600/90 text-white'
              : 'bg-gray-700/90 text-gray-300'
          }`}
        >
          {failed || ageS === null ? 'sin datos' : stale ? 'desactualizado' : `hace ${ageS}s`}
        </span>
      </div>
      <div className="px-2 py-1.5 flex items-center justify-between">
        <span className="text-xs font-medium text-gray-200 truncate">
          {camera.name}
        </span>
        <button
          onClick={refresh}
          className="p-1 hover:bg-white/10 rounded"
          title="Actualizar frame"
        >
          <RefreshCw className={`w-3 h-3 text-gray-400 ${loading ? 'animate-spin' : ''}`} />
        </button>
      </div>
    </div>
  )
}

export default function LiveCameras() {
  const { cameras } = useStore()
  const active = (cameras || []).filter((c) => c.status === 'active')

  if (active.length === 0) {
    return (
      <div className="p-6 text-center text-sm text-gray-400 space-y-2">
        <Camera className="w-6 h-6 mx-auto text-gray-600" />
        <p>Sin cámaras federadas en tu jurisdicción</p>
        <p className="text-[11px] text-gray-500 leading-relaxed">
          Las cámaras privadas aparecen aquí cuando el propietario activa el
          consentimiento municipal <em>y</em> existe un convenio vigente para
          el distrito — nunca por el solo registro del equipo.
        </p>
      </div>
    )
  }

  return (
    <div className="p-3 grid grid-cols-1 gap-3 overflow-y-auto h-full">
      {active.map((c) => (
        <LiveThumb key={c.id} camera={c} />
      ))}
      <p className="text-[10px] text-gray-400 text-center">
        Frames del edge cada ~60s · refresco automático cada 30s · acceso auditado
      </p>
    </div>
  )
}
