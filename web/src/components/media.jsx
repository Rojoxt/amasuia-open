import { useEffect, useRef, useState } from 'react'
import { X, ImageOff, ShieldCheck, ShieldAlert, Loader2, Lock } from 'lucide-react'

import { vigilanciaAPI } from '../services/api'
import { fetchDecryptedMedia } from '../lib/e2e'
import Spinner from './Spinner'

// D8: fetch de media de evento unificado — antes Thumb y MediaModal
// duplicaban la rama enc_scheme/getEventMedia. Devuelve objectURL
// (el caller lo revoca) o null si el unwrap E2E no encuentra llave.
// T34: el blob es ciphertext — desenvolver content-key con la privkey
// local y descifrar en el navegador; la nube no tiene el plaintext.
async function fetchEventMediaUrl(event, kind) {
  if (event.enc_scheme) {
    return fetchDecryptedMedia(vigilanciaAPI, event, kind === 'clip_web' ? 'clip' : kind)
  }
  const r = await vigilanciaAPI.getEventMedia(event.id, kind)
  return URL.createObjectURL(r.data)
}

export function MediaModal({ event, kind, onClose }) {
  const [url, setUrl] = useState(null)
  const [failed, setFailed] = useState(false)
  const [verify, setVerify] = useState(null) // null | 'loading' | result
  const objUrl = useRef(null)

  const runVerify = async () => {
    setVerify('loading')
    try {
      const { data } = await vigilanciaAPI.verifyMyEvent(event.id)
      setVerify(data)
    } catch {
      setVerify({ error: true })
    }
  }

  useEffect(() => {
    let alive = true
    fetchEventMediaUrl(event, kind)
      .then(u => {
        objUrl.current = u
        if (alive) u ? setUrl(u) : setFailed(true)
      })
      .catch(() => alive && setFailed(true))
    return () => { alive = false; if (objUrl.current) URL.revokeObjectURL(objUrl.current) }
  }, [event, kind])

  return (
    <div className="fixed inset-0 z-[100] bg-black/80 flex items-center justify-center p-4" onClick={onClose}>
      <div className="max-w-3xl w-full" onClick={e => e.stopPropagation()}>
        <div className="flex justify-end mb-2">
          <button type="button" onClick={onClose} aria-label="Cerrar" className="text-gray-400 hover:text-white"><X className="w-6 h-6" /></button>
        </div>
        <div className="rounded-2xl overflow-hidden bg-slate-950 border border-white/10">
          {failed ? (
            <div className="aspect-video flex flex-col items-center justify-center text-gray-500 gap-2">
              <p className="font-medium">Evidencia no disponible</p>
              <p className="text-xs">El registro existe pero el archivo ya no está en el almacén</p>
            </div>
          ) : !url ? (
            <div className="aspect-video flex items-center justify-center text-gray-500"><Spinner /></div>
          ) : kind === 'clip' || kind === 'clip_web' ? (
            <video src={url} controls autoPlay className="w-full" />
          ) : (
            <img src={url} alt="snapshot" className="w-full" />
          )}
        </div>
        <p className="text-xs text-gray-500 mt-2 text-center">
          Evento #{event.id} · {event.camera_name} · {new Date(event.ts).toLocaleString('es-PE')} — evidencia firmada (Ed25519 + hash-chain)
        </p>
        <div className="mt-2 flex justify-center">
          {verify === null && (
            <button type="button" onClick={runVerify}
              className="inline-flex items-center gap-1.5 text-xs text-primary-300 hover:text-white border border-white/10 hover:border-primary-500/40 px-3 py-1.5 rounded-full transition">
              <ShieldCheck className="w-3.5 h-3.5" /> Verificar cadena de custodia
            </button>
          )}
          {verify === 'loading' && (
            <span className="inline-flex items-center gap-1.5 text-xs text-gray-400">
              <Loader2 className="w-3.5 h-3.5 animate-spin" /> Recalculando hashes y firma…
            </span>
          )}
          {verify && verify !== 'loading' && (
            <div className={`w-full rounded-lg border px-3 py-2 text-xs ${
              verify.error
                ? 'border-amber-500/30 bg-amber-500/10 text-amber-300'
                : verify.tamper_evident
                  ? 'border-green-500/30 bg-green-500/10 text-green-300'
                  : 'border-red-500/30 bg-red-500/10 text-red-300'}`}>
              <p className="font-semibold flex items-center gap-1.5">
                {verify.error
                  ? <><ShieldAlert className="w-3.5 h-3.5" /> No se pudo verificar — inténtalo de nuevo</>
                  : verify.tamper_evident
                    ? <><ShieldCheck className="w-3.5 h-3.5" /> Cadena íntegra — evidencia sin alteraciones</>
                    : <><ShieldAlert className="w-3.5 h-3.5" /> Verificación incompleta</>}
              </p>
              {!verify.error && (
                <ul className="mt-1.5 space-y-0.5 text-[11px] opacity-90">
                  <li>{verify.content_integrity ? '✓' : '✗'} Contenido coincide con el hash registrado</li>
                  <li>{verify.signature_valid == null ? '—' : verify.signature_valid ? '✓' : '✗'} Firma Ed25519 del edge{verify.signature_valid == null ? ' (no firmado)' : ''}</li>
                  <li>{verify.chain_ok ? '✓' : '✗'} Eslabón de la cadena de hash</li>
                  <li>{verify.chain_forward_ok ? '✓' : '✗'} Sin cortes posteriores en la cadena</li>
                </ul>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

// T34: para evidencia cifrada se descifra el snapshot en el navegador.
// T62: thumb y poster se generan solo para evidencia sin cifrar.
export function Thumb({ event }) {
  const [url, setUrl] = useState(null)
  const [failed, setFailed] = useState(false)
  // 'locked' = hay evidencia cifrada pero la llave local no desenvuelve
  // — distinto de "no hay evidencia": merece un hint accionable.
  const [locked, setLocked] = useState(false)
  const objUrl = useRef(null)

  useEffect(() => {
    const kinds = []
    if (event.has_snapshot) {
      if (!event.enc_scheme) kinds.push('thumb')
      kinds.push('snapshot')
    }
    if (event.has_clip && !event.enc_scheme) kinds.push('poster')
    if (kinds.length === 0) { setFailed(true); return undefined }

    let alive = true
    const load = async () => {
      let unwrapFailed = false
      for (const kind of kinds) {
        try {
          // Sin llave local que matchee la pubkey del sitio el unwrap
          // devuelve null → probamos el siguiente derivado.
          const u = await fetchEventMediaUrl(event, kind)
          if (!u) { unwrapFailed = true; continue }
          objUrl.current = u
          if (alive) setUrl(u)
          return
        } catch { /* siguiente derivado */ }
      }
      if (alive) {
        if (unwrapFailed && event.enc_scheme) setLocked(true)
        else setFailed(true)
      }
    }
    load()
    return () => { alive = false; if (objUrl.current) URL.revokeObjectURL(objUrl.current) }
  }, [event])

  if (locked) {
    return (
      <div className="aspect-video w-full flex flex-col items-center justify-center bg-white/5 text-gray-500 gap-1.5 px-3">
        <Lock className="w-7 h-7 text-amber-400/80" />
        <p className="text-[11px] text-center text-amber-300/80">
          Cifrada. Importa tu llave en Configuración.
        </p>
      </div>
    )
  }
  if (failed) {
    return (
      <div className="aspect-video w-full flex items-center justify-center bg-white/5 text-gray-600">
        <ImageOff className="w-8 h-8" />
      </div>
    )
  }
  if (!url) {
    return <div className="aspect-video w-full bg-white/5 animate-pulse" />
  }
  return <img src={url} alt={`Evento ${event.id}`} className="aspect-video w-full object-cover" loading="lazy" />
}
