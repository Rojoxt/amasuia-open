import { useEffect, useState } from 'react'
import { ImageOff, Lock, X } from 'lucide-react'

import { vigilanciaAPI } from '../../services/api'
import { fetchDecryptedRequestMedia } from '../../lib/e2e'

const MEDIA_ERRORS = {
  missing_snapshot: 'Sin captura',
  invalid_envelope: 'Datos de cifrado ausentes o inválidos',
  key_locked: 'Llave local sin desbloquear',
  key_mismatch: 'La llave local no abre esta captura',
  download_failed: 'No se pudo descargar la captura',
  invalid_ciphertext: 'No se pudo abrir el archivo cifrado',
}

/** Visor de matches de una búsqueda vecinal retro (R51).
 *
 * La evidencia llega sellada a la pubkey del reporter: el blob se
 * descarga cifrado y se desenvuelve/descifra aquí, client-side — la
 * nube nunca ve plaintext. No se muestra qué cámara ni qué vecino la
 * capturó (regla 12 del spec): solo la secuencia y la hora. */
export default function RetroResults({ requestId }) {
  const [items, setItems] = useState(null)
  const [media, setMedia] = useState({})
  const [loadError, setLoadError] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [lightbox, setLightbox] = useState(null)

  useEffect(() => {
    let alive = true
    vigilanciaAPI.getRequestEvidence(requestId)
      .then(r => { if (alive) setItems(r.data || []) })
      .catch(() => { if (alive) setLoadError(true) })
    return () => { alive = false }
  }, [requestId, attempt])

  useEffect(() => {
    if (!items) return
    let alive = true
    // objectURLs de plaintext descifrado — se revocan SIEMPRE en el
    // cleanup (desmontar o cambiar de búsqueda): la evidencia en claro
    // no debe quedar viva en memoria del navegador (auditoría 2026-12-01).
    const created = []
    let unlockCancelled = false
    // Descifrado lazy en serie — son pocos matches por búsqueda y la
    // passphrase se pide una sola vez por sesión (modal global).
    ;(async () => {
      for (const item of items) {
        if (!alive) break
        if (!item.has_snapshot || !item.enc_scheme) {
          setMedia(m => ({ ...m, [item.event_id]: { error: 'missing_snapshot' } }))
          continue
        }
        if (unlockCancelled) {
          setMedia(m => ({ ...m, [item.event_id]: { error: 'key_locked' } }))
          continue
        }
        try {
          const url = await fetchDecryptedRequestMedia(
            vigilanciaAPI, requestId, item, 'snapshot',
          )
          if (url) {
            created.push(url)
            // Si ya se desmontó mientras se descifraba, el cleanup ya
            // corrió — revocar aquí mismo (doble revoke es no-op).
            if (!alive) URL.revokeObjectURL(url)
          }
          if (alive) setMedia(m => ({ ...m, [item.event_id]: { url } }))
        } catch (error) {
          unlockCancelled = error.code === 'key_locked'
          if (alive) setMedia(m => ({ ...m, [item.event_id]: { error: error.code } }))
        }
      }
    })()
    return () => {
      alive = false
      for (const u of created) URL.revokeObjectURL(u)
    }
  }, [items, requestId])

  function retry() {
    setLightbox(null)
    setItems(null)
    setMedia({})
    setLoadError(false)
    setAttempt(value => value + 1)
  }

  const retryButton = (
    <button type="button" onClick={retry} className="text-xs text-primary-400 underline">
      Reintentar
    </button>
  )
  if (loadError) {
    return <p role="alert" className="text-xs py-2">No se pudieron cargar las coincidencias. {retryButton}</p>
  }
  if (items === null) {
    return <p className="text-xs text-gray-500 py-2">Cargando coincidencias…</p>
  }
  if (items.length === 0) {
    return <p className="text-xs text-gray-500 py-2">Sin coincidencias en esta búsqueda.</p>
  }

  return (
    <div className="pt-2">
      {Object.values(media).some(item => item.error === 'key_mismatch') && (
        <p className="text-xs text-gray-400 pb-2">
          Si tienes un respaldo de la llave privada que usaste al solicitar la búsqueda,
          puedes importarlo en Mi cuenta y volver a abrir las capturas.
        </p>
      )}
      {Object.values(media).some(item => ['key_locked', 'download_failed'].includes(item.error)) && retryButton}
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
        {items.map(item => {
          const state = media[item.event_id]
          const ts = item.ts ? new Date(item.ts).toLocaleString('es-PE') : ''
          return (
            <button
              key={item.event_id}
              type="button"
              disabled={!state?.url}
              onClick={() => setLightbox({ url: state.url, ts })}
              className="relative rounded-lg overflow-hidden bg-slate-900 border border-white/10 aspect-video flex items-center justify-center group"
            >
              {state?.url ? (
                <img src={state.url} alt={`Coincidencia ${item.seq}`} className="w-full h-full object-cover" />
              ) : state ? (
                <span className="flex flex-col items-center gap-1 text-gray-500">
                  {item.enc_scheme ? <Lock className="w-4 h-4" /> : <ImageOff className="w-4 h-4" />}
                  <span className="text-[10px]">{MEDIA_ERRORS[state.error] || 'No se pudo cargar la captura'}</span>
                </span>
              ) : (
                <span className="text-[10px] text-gray-500 animate-pulse">descifrando…</span>
              )}
              <span className="absolute bottom-0 inset-x-0 bg-black/60 text-[10px] text-gray-200 px-1.5 py-0.5 text-left">
                #{item.seq} · {ts}{item.signature_valid === false ? ' · firma inválida' : ''}
              </span>
            </button>
          )
        })}
      </div>
      <p className="text-[10px] text-gray-500 mt-2">
        Evidencia con cadena de custodia — descifrada solo en tu dispositivo. La cámara que la capturó permanece anónima.
      </p>

      {lightbox && (
        <div
          className="fixed inset-0 z-[100] bg-black/85 flex items-center justify-center p-4"
          onClick={() => setLightbox(null)}
        >
          <button type="button" className="absolute top-4 right-4 text-white/70 hover:text-white" aria-label="Cerrar">
            <X className="w-6 h-6" />
          </button>
          <img src={lightbox.url} alt="Coincidencia ampliada" className="max-w-full max-h-full rounded-lg object-contain" />
        </div>
      )}
    </div>
  )
}
