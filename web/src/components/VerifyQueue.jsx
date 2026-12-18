import { useState, useEffect } from 'react'
import { Link } from 'react-router-dom'
import { ShieldCheck, CheckCircle, XCircle, Clock, Camera } from 'lucide-react'
import toast from 'react-hot-toast'
import { vigilanciaAPI } from '../services/api'
import Spinner from './Spinner'
import { formatTime } from '../lib/utils'

// Cola de verificación humana (R26): eventos high/critical que el edge
// marcó para que un operador los confirme o descarte como falso positivo.
export default function VerifyQueue() {
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [deciding, setDeciding] = useState(null)

  useEffect(() => {
    loadQueue()
    const t = setInterval(loadQueue, 15000)
    return () => clearInterval(t)
  }, [])

  const loadQueue = async () => {
    try {
      const response = await vigilanciaAPI.getVerifyQueue()
      setItems(response.data || [])
    } catch {
      // fallo silencioso — el sidebar principal ya expone el estado de red
    } finally {
      setLoading(false)
    }
  }

  const decide = async (item, decision) => {
    setDeciding(item.id)
    try {
      await vigilanciaAPI.decideVerifyQueue(item.id, decision)
      toast.success(
        decision === 'confirmed' ? 'Evento confirmado' : 'Descartado como falso positivo'
      )
      setItems((prev) => prev.filter((i) => i.id !== item.id))
    } catch (error) {
      toast.error('Error al decidir')
    } finally {
      setDeciding(null)
    }
  }

  const severityStyle = (s) =>
    ({
      critical: 'text-red-300 bg-red-500/20 border-red-500/40',
      high: 'text-orange-300 bg-orange-500/20 border-orange-500/40',
      med: 'text-yellow-300 bg-yellow-500/20 border-yellow-500/40',
    })[s] || 'text-gray-300 bg-white/5 border-white/10'

  return (
    <div className="h-full flex flex-col">
      <div className="p-4 bg-white/5 border-b border-white/10">
        <h2 className="font-bold text-white flex items-center">
          <ShieldCheck className="w-5 h-5 mr-2 text-accent-400" />
          Verificación humana
          {items.length > 0 && (
            <span className="ml-2 text-xs bg-red-600 text-white rounded-full px-2 py-0.5">
              {items.length}
            </span>
          )}
        </h2>
        <p className="text-xs text-gray-400 mt-1">
          Eventos de severidad alta que requieren decisión del operador —{' '}
          <Link to="/verificacion" className="text-accent-400 hover:underline">
            abrir vista enfocada con evidencia →
          </Link>
        </p>
      </div>

      <div className="flex-1 overflow-y-auto custom-scrollbar">
        {loading ? (
          <div className="p-8 flex justify-center">
            <Spinner />
          </div>
        ) : items.length === 0 ? (
          <div className="p-8 text-center text-gray-400">
            <ShieldCheck className="w-12 h-12 mx-auto mb-3 text-gray-400" />
            <p className="text-sm">Cola vacía — nada por verificar</p>
          </div>
        ) : (
          <div className="divide-y divide-white/5">
            {items.map((item) => (
              <div key={item.id} className="p-4">
                <div className="flex items-center justify-between mb-1">
                  <span
                    className={`text-xs font-semibold px-2 py-0.5 rounded border ${severityStyle(item.severity)}`}
                  >
                    {(item.severity || 'med').toUpperCase()}
                  </span>
                  <span className="text-xs text-gray-400 flex items-center">
                    <Clock className="w-3 h-3 mr-1" />
                    {formatTime(item.ts)}
                  </span>
                </div>

                <div className="text-sm text-gray-200 flex items-center mb-1">
                  <Camera className="w-4 h-4 mr-1 text-gray-400" />
                  Cámara #{item.camera_id}
                  <span className="ml-2 text-xs text-gray-400">{item.source}</span>
                </div>

                {(item.objects?.length > 0 || item.audio_hits?.length > 0) && (
                  <div className="text-xs text-gray-400 mb-2">
                    {item.objects?.map((o) => o.class || o.label).filter(Boolean).join(', ')}
                    {item.audio_hits?.length > 0 &&
                      ` audio: ${item.audio_hits.map((a) => a.class).join(', ')}`}
                  </div>
                )}

                <div className="flex gap-2 mt-2">
                  <button
                    disabled={deciding === item.id}
                    onClick={() => decide(item, 'confirmed')}
                    className="flex-1 flex items-center justify-center gap-1 text-xs font-medium bg-green-600 text-white px-2 py-1.5 rounded hover:bg-green-700 disabled:opacity-50"
                  >
                    <CheckCircle className="w-3.5 h-3.5" /> Confirmar
                  </button>
                  <button
                    disabled={deciding === item.id}
                    onClick={() => decide(item, 'rejected')}
                    className="flex-1 flex items-center justify-center gap-1 text-xs font-medium bg-white/10 text-gray-200 px-2 py-1.5 rounded hover:bg-white/20 disabled:opacity-50"
                  >
                    <XCircle className="w-3.5 h-3.5" /> Falso positivo
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
