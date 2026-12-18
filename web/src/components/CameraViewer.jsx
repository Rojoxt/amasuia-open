import { useContext, useEffect, useState } from 'react'
import { CitizenPortal } from '../lib/portalContext'
import { Expand, Flame, Share2, X } from 'lucide-react'
import toast from 'react-hot-toast'
import { vigilanciaAPI } from '../services/api'
import { isStaffToken } from '../lib/jwt'
import useStore from '../store/useStore'
import { useLiveStream } from '../hooks/useLiveStream'
import JutsuOverlay from './JutsuOverlay'
import GestureGuide from './GestureGuide'

export default function CameraViewer({ camera, preview, dialogRef, onClose }) {
  const [jutsu, setJutsu] = useState(false)
  const [element, setElement] = useState('fire')
  const [attempt, setAttempt] = useState(0)
  const { canvasRef, frameTime, live, error } = useLiveStream(camera.id, true, attempt)
  const { token } = useStore()
  const citizen = useContext(CitizenPortal)
  const isStaff = !citizen && isStaffToken(token)
  const [sharing, setSharing] = useState(false)

  // Live-link TTL 300s para autoridad sin cuenta (spec §3.7): copia
  // la URL firmada al portapapeles — descarga auditada, expira sola.
  async function shareLive() {
    setSharing(true)
    try {
      const { data } = await vigilanciaAPI.createLiveLink(camera.id)
      await navigator.clipboard.writeText(data.url)
      const wa = `https://wa.me/?text=${encodeURIComponent(`Cámara en vivo (vence en 5 min): ${data.url}`)}`
      toast.success('Enlace copiado — expira en 5 minutos', { duration: 5000 })
      if (window.confirm('¿Abrir WhatsApp para enviarlo a la autoridad?')) window.open(wa, '_blank')
    } catch {
      toast.error('No se pudo generar el enlace')
    } finally {
      setSharing(false)
    }
  }

  useEffect(() => {
    const dialog = dialogRef.current
    const exit = () => {
      if (!document.fullscreenElement && dialog.open) dialog.close()
    }
    document.addEventListener('fullscreenchange', exit)
    return () => document.removeEventListener('fullscreenchange', exit)
  }, [dialogRef])

  return (
    <dialog ref={dialogRef} aria-label={camera.name} onClose={onClose}
      className="fixed inset-0 m-0 h-dvh max-h-none w-screen max-w-none bg-slate-950 p-0 text-white backdrop:bg-black">
      <div className="flex h-full w-full flex-col bg-slate-950">
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 px-4 py-3">
          <h2 className="min-w-0 truncate font-semibold">{camera.name}</h2>
          <div className="flex items-center gap-2">
            <button type="button" aria-pressed={jutsu} onClick={() => setJutsu(!jutsu)}
              className="inline-flex items-center gap-2 rounded-full border border-white/20 px-3 py-2 text-sm aria-pressed:border-amber-400 aria-pressed:bg-amber-400/15 aria-pressed:text-amber-200">
              <Flame size={16} /> Jutsu
            </button>
            {isStaff && (
              <button type="button" disabled={sharing} onClick={shareLive}
                title="Generar enlace temporal (5 min) para una autoridad sin cuenta — acceso auditado"
                className="inline-flex items-center gap-2 rounded-full border border-primary-400/40 bg-primary-500/15 px-3 py-2 text-sm text-primary-100 disabled:opacity-50">
                <Share2 size={16} /> Compartir live
              </button>
            )}
            <button type="button" aria-label="Cerrar cámara" onClick={() => dialogRef.current.close()}
              className="rounded-full p-2 hover:bg-white/10"><X size={20} /></button>
          </div>
        </header>
        <div className="relative min-h-0 flex-1 overflow-hidden bg-black">
          <canvas ref={canvasRef} className="absolute inset-0 h-full w-full object-contain" />
          {!live && preview && <img src={preview} alt={`Última captura de ${camera.name}`} className="absolute inset-0 h-full w-full object-contain" />}
          {jutsu && <GestureGuide element={element} onSelect={setElement} />}
          {live && jutsu && <JutsuOverlay key={element} element={element} source={canvasRef} frameTime={frameTime} />}
          {!live && (
            <div role="status" className="absolute inset-x-0 bottom-0 flex flex-wrap items-center justify-center gap-3 bg-slate-950/90 p-3 text-center text-sm text-slate-200">
              {preview && 'Última captura · '}{error || 'Esperando la transmisión en vivo…'}
              {error && <button onClick={() => setAttempt(a => a + 1)} className="rounded-full bg-white/15 px-4 py-2">Reconectar</button>}
            </div>
          )}
        </div>
      </div>
    </dialog>
  )
}

export function OpenCamera({ name, onClick }) {
  return (
    <button type="button" aria-label={`Abrir ${name} a pantalla completa`} onClick={onClick}
      className="group absolute inset-0 h-full w-full cursor-zoom-in rounded-t-2xl focus-visible:outline-2 focus-visible:outline-offset-[-3px] focus-visible:outline-white">
      <span className="absolute bottom-2 right-2 rounded-lg border border-white/20 bg-black/65 p-2 text-white group-hover:bg-black/90"><Expand size={16} /></span>
    </button>
  )
}
