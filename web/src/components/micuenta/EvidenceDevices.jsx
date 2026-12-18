import { useEffect, useRef, useState } from 'react'
import QRCode from 'react-qr-code'
import toast from 'react-hot-toast'

import {
  peekPubkey, pubkeyHex, requestPassphrase, setupPassphrase, signEvidencePolicy, storageStatus,
} from '../../lib/e2e'
import { deviceRole, encodeLink, parseLink, readPastedEvidenceLink, readScannedLink } from '../../lib/e2eLink'
import { vigilanciaAPI } from '../../services/api'
import QrScanner from './QrScanner'

export default function EvidenceDevices({ site }) {
  const [pilotEnabled, setPilotEnabled] = useState(false)
  const [incoming, setIncoming] = useState(() => window.location.hash)
  const [link, setLink] = useState('')
  const [accepting, setAccepting] = useState(false)
  const [pastedLink, setPastedLink] = useState('')
  const [published, setPublished] = useState(null)
  const [busy, setBusy] = useState(false)
  const [role, setRole] = useState(null) // 'anchor' | 'new-device' — guía de UX
  const request = parseLink(incoming, Number(site.id))

  // Rol de este navegador en la ceremonia — comparación de pubkeys sin
  // abrir el modal (no interactivo). Ojo: si la llave existe pero está
  // bloqueada, peekPubkey devuelve null — no podemos afirmar el rol y
  // sería erróneo mostrar «equipo nuevo» al que en realidad es el ancla,
  // así que ese caso queda sin banner hasta el primer desbloqueo.
  useEffect(() => {
    peekPubkey()
      .then(pub => {
        if (pub === null && storageStatus() !== 'none') {
          setRole(null) // llave bloqueada — rol indeterminado, sin banner
          return
        }
        setRole(deviceRole(pub, site.evidence_pubkey))
      })
      .catch(() => setRole(null))
  }, [site.evidence_pubkey])

  useEffect(() => {
    const controller = new AbortController()
    vigilanciaAPI.getEvidencePolicy(site.id, { signal: controller.signal })
      .then(() => {
        if (!controller.signal.aborted) setPilotEnabled(true)
      })
      .catch(() => {})
    return () => controller.abort()
  }, [site.id])

  useEffect(() => {
    const handleHash = () => setIncoming(window.location.hash)
    window.addEventListener('hashchange', handleHash)
    return () => window.removeEventListener('hashchange', handleHash)
  }, [])

  // Cierre de la ceremonia en el equipo NUEVO: ambos extremos son la
  // misma cuenta, así que puede sondear el manifiesto — cuando su
  // pubkey aparezca entre los autorizados, la vinculación terminó.
  // Se detiene al vencer la ventana de 5 minutos de la solicitud.
  useEffect(() => {
    if (!link) return undefined
    const parsed = parseLink(new URL(link).hash, Number(site.id))
    if (!parsed) return undefined
    let cancelled = false
    const timer = setInterval(async () => {
      try {
        const { data: policy } = await vigilanciaAPI.getEvidencePolicy(site.id)
        if (!policy?.payload) return
        const { devices } = JSON.parse(atob(policy.payload))
        if ((devices || []).some(d => d.pubkey === parsed.pubkey)) {
          clearInterval(timer)
          if (!cancelled) {
            setLink('')
            toast.success('Equipo vinculado — la evidencia nueva se podrá abrir aquí')
          }
        }
      } catch { /* reintenta en el próximo tick */ }
    }, 4000)
    const expire = setTimeout(() => clearInterval(timer), 310000)
    return () => {
      cancelled = true
      clearInterval(timer)
      clearTimeout(expire)
    }
  }, [link, site.id])

  const makeLink = async () => {
    setBusy(true)
    try {
      if (storageStatus() === 'none') {
        const passphrase = await requestPassphrase({ mode: 'setup' })
        if (!passphrase) return
        await setupPassphrase(passphrase)
      }
      const pubkey = await pubkeyHex()
      if (!pubkey) return
      if (pubkey === site.evidence_pubkey) {
        toast('Este equipo ya tiene la llave original — «Vincular este equipo» se usa en el equipo NUEVO que quieres autorizar.', { duration: 5000 })
        return
      }
      const fragment = encodeLink({
        siteId: Number(site.id), id: crypto.randomUUID(), pubkey, expires: Date.now() + 300000,
      })
      setLink(`${window.location.origin}/configuracion${fragment}`)
    } catch {
      toast.error('No se pudo generar la solicitud de vinculación.')
    } finally {
      setBusy(false)
    }
  }

  const reviewLink = event => {
    event.preventDefault()
    const hash = readPastedEvidenceLink(pastedLink, window.location.origin, Number(site.id))
    if (!hash) {
      setIncoming('')
      toast.error('El enlace venció o no corresponde a este sitio.')
      return
    }
    setIncoming(hash)
    setPastedLink('')
    setAccepting(false)
  }

  // Escaneo con cámara: validación idéntica al pegado. Los QR ajenos se
  // ignoran en silencio (la cámara lee ruido constantemente); solo se
  // avisa cuando el código PARECE de vinculación pero falló — throttled
  // para no repetir el toast en cada frame.
  const scanFeedbackRef = useRef(0)
  const handleScan = text => {
    const hash = readScannedLink(text, window.location.origin, Number(site.id))
    if (hash) {
      setIncoming(hash)
      setAccepting(false)
      toast.success('Solicitud detectada — confirma la huella antes de autorizar')
      return
    }
    if (text.includes('e2e-link') && Date.now() - scanFeedbackRef.current > 3000) {
      scanFeedbackRef.current = Date.now()
      toast.error('El código venció o no corresponde a este sitio.')
    }
  }

  const copyLink = async () => {
    try {
      await navigator.clipboard.writeText(link)
      toast.success('Enlace copiado')
    } catch {
      toast('Selecciona el enlace del campo y cópialo.')
    }
  }

  const publish = async change => {
    setBusy(true)
    try {
      const { data: previous } = await vigilanciaAPI.getEvidencePolicy(site.id)
      const signed = await signEvidencePolicy(site, previous, change)
      if (signed !== previous) await vigilanciaAPI.publishEvidencePolicy(site.id, signed)
      const { devices } = JSON.parse(atob(signed.payload))
      setPublished({ authority: signed.authority, devices })
      if (change?.add) {
        window.history.replaceState(window.history.state, '', window.location.pathname)
        setIncoming('')
      }
      if (signed !== previous) {
        toast.success('Autorización publicada. El Edge la aplicará en su próxima sincronización.')
      }
    } catch (error) {
      toast.error(error.response?.status === 409
        ? 'La autorización cambió. Vuelve a intentarlo desde el equipo titular.'
        : error.response
          ? 'No se pudo publicar la autorización de evidencia.'
          : error.message)
    } finally {
      setBusy(false)
    }
  }

  if (!pilotEnabled) return null

  return (
    <section className="mt-4 space-y-3 border-t border-white/10 pt-3 text-sm">
      <h4 className="font-semibold">Dispositivos de evidencia</h4>

      {/* Guía por rol: la ceremonia es asimétrica y confunde sin contexto
          — el QR solo aparece en el equipo NUEVO; el equipo con la llave
          original solo escanea. Sin este aviso el usuario busca el QR
          en el equipo equivocado. */}
      {role === 'anchor' && (
        <div className="rounded-xl bg-primary-500/10 border border-primary-500/20 px-3 py-2.5 text-xs text-gray-300 space-y-1">
          <p className="text-primary-200 font-medium">Este equipo tiene tu llave original — desde aquí autorizas los demás.</p>
          <ol className="list-decimal list-inside text-gray-400 space-y-0.5">
            <li>En el equipo nuevo (tu teléfono, por ejemplo): entra aquí mismo y pulsa «Vincular este equipo» — ahí aparece el QR.</li>
            <li>Vuelve a este equipo y escanéalo con «Autorizar equipo nuevo».</li>
            <li>Confirma que la huella coincida en ambas pantallas.</li>
          </ol>
        </div>
      )}
      {role === 'new-device' && (
        <div className="rounded-xl bg-amber-500/10 border border-amber-500/20 px-3 py-2.5 text-xs text-gray-300 space-y-1">
          <p className="text-amber-200 font-medium">Este equipo aún no puede abrir tu evidencia — empieza aquí.</p>
          <ol className="list-decimal list-inside text-gray-400 space-y-0.5">
            <li>Pulsa «Vincular este equipo» — aparecerá tu QR.</li>
            <li>Desde el equipo que ya tiene tu llave, escanéalo (allí: «Autorizar equipo nuevo»).</li>
            <li>La vinculación se confirma sola aquí en unos segundos.</li>
          </ol>
        </div>
      )}

      <div className="flex flex-wrap gap-3">
        {role !== 'anchor' && (
          <button type="button" disabled={busy} onClick={makeLink} className="text-primary-300">
            Vincular este equipo
          </button>
        )}
        {role !== 'new-device' && (
          <button type="button" disabled={busy} onClick={() => setAccepting(value => !value)}
            aria-expanded={accepting} className="text-primary-300">
            Autorizar equipo nuevo
          </button>
        )}
        {role === 'anchor' && (
          <button type="button" disabled={busy} onClick={() => publish()} className="text-primary-300">
            Preparar autorización del Edge
          </button>
        )}
      </div>
      {link && (
        <div className="space-y-3">
          <p className="text-gray-300">
            Escanea este código con la cámara del equipo que ya tiene tu
            llave (allí: «Vincular otro equipo»). La solicitud vence en 5 minutos.
          </p>
          <div className="flex items-start gap-4 flex-wrap">
            <div className="inline-block rounded-xl bg-white p-3">
              <QRCode value={link} size={180} role="img" aria-label="Solicitud de vinculación" />
            </div>
            <div className="min-w-40 flex-1 space-y-2">
              <p className="text-gray-300">
                Huella para confirmar en ambos equipos:{' '}
                <strong className="font-mono">
                  {parseLink(new URL(link).hash, Number(site.id))?.pubkey.slice(-12) || 'Código vencido'}
                </strong>
              </p>
              <input readOnly value={link} aria-label="Enlace de vinculación"
                className="w-full rounded bg-black/30 p-2 text-xs" onFocus={event => event.target.select()} />
              <button type="button" onClick={copyLink} className="text-primary-300">
                Copiar enlace (si no puedes escanear)
              </button>
            </div>
          </div>
        </div>
      )}
      {accepting && (
        <div className="space-y-3">
          <p className="text-gray-300">
            Apunta la cámara al QR que muestra el equipo nuevo. Si no hay
            cámara disponible, pega el enlace manualmente.
          </p>
          <QrScanner onScan={handleScan}
            onUnavailable={() => toast('Cámara no disponible — usa el pegado manual.', { icon: '📷' })} />
          <form className="space-y-2" onSubmit={reviewLink}>
            <label className="block">
              Enlace del otro equipo
              <input required value={pastedLink} onChange={event => setPastedLink(event.target.value)}
                className="mt-1 w-full rounded bg-black/30 p-2 text-xs" />
            </label>
            <button type="submit" disabled={busy} className="text-primary-300">
              Revisar solicitud
            </button>
          </form>
        </div>
      )}
      {request && (
        <div className="space-y-2">
          <p>Confirma el equipo con huella <strong>{request.pubkey.slice(-12)}</strong>.</p>
          <button type="button" disabled={busy}
            onClick={() => publish({ add: request })} className="text-primary-300">
            Autorizar este equipo
          </button>
        </div>
      )}
      {published && (
        <div className="space-y-2">
          <p>En el Edge, configura el sitio {site.id} y esta clave pública de autorización.</p>
          <input readOnly value={published.authority} aria-label="Clave pública de autorización"
            className="w-full rounded bg-black/30 p-2 font-mono text-xs"
            onFocus={event => event.target.select()} />
          {published.devices.length > 0 && (
            <ul className="space-y-2 text-xs">
              {published.devices.map(device => (
                <li key={device.id} className="flex gap-3">
                  <span>Equipo {device.pubkey.slice(-12)}</span>
                  <button type="button" disabled={busy} className="text-primary-300"
                    onClick={() => publish({ remove: device.id })}>
                    Revocar
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  )
}
