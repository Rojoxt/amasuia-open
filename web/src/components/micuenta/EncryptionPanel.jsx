import { useEffect, useState } from 'react'
import { Lock, ShieldCheck, Download, AlertTriangle, Loader2, KeyRound } from 'lucide-react'
import toast from 'react-hot-toast'

import { vigilanciaAPI } from '../../services/api'
import EvidenceDevices from './EvidenceDevices'
import {
  downloadKeyBackup, importPrivateKey, peekPubkey, persistMaterial,
  pubkeyHex, requestPassphrase, setupPassphrase, storageStatus,
} from '../../lib/e2e'

/** Panel de cifrado E2E (T34): el ciudadano publica su pubkey X25519
 * en el sitio → el edge cifra la evidencia nueva. La privkey vive
 * cifrada bajo passphrase en este navegador + backup descargable. */
export default function EncryptionPanel({ site, onSiteUpdated }) {
  const [busy, setBusy] = useState(false)
  const [showImport, setShowImport] = useState(false)
  const [keyInput, setKeyInput] = useState('')
  const [showKey, setShowKey] = useState(false)
  const [keyMatches, setKeyMatches] = useState(null) // null | bool
  const enabled = Boolean(site?.evidence_pubkey)

  useEffect(() => {
    if (!enabled) return
    peekPubkey() // no interactivo: no abre el modal solo por entrar
      .then(p => setKeyMatches(p === null ? null : p === site.evidence_pubkey))
      .catch(() => setKeyMatches(null))
  }, [enabled, site?.evidence_pubkey])

  const activate = async () => {
    setBusy(true)
    try {
      let pub
      if (storageStatus() === 'none') {
        // Primera vez: el usuario elige la passphrase que cifrará la seed.
        const pass = await requestPassphrase({ mode: 'setup' })
        await setupPassphrase(pass)
        pub = await pubkeyHex()
      } else {
        // Ya hay llave local: desbloquea con su passphrase si hace falta.
        pub = await pubkeyHex()
      }
      if (!pub) return
      const { data } = await vigilanciaAPI.updateSite(site.id, {
        evidence_pubkey: pub,
      })
      toast.success('Cifrado E2E activado — la evidencia nueva solo la lees tú')
      onSiteUpdated?.(data)
      // La privkey es in-recuperable — forzar el backup ahora mismo.
      await downloadKeyBackup()
      toast('Guarda el kit de emergencia — si pierdes todos tus equipos, sin él la evidencia es irrecuperable', {
        icon: '🔑', duration: 6000,
      })
    } catch {
      toast.error('No se pudo activar el cifrado')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="rounded-2xl border border-white/10 bg-white/5 p-5">
      <h3 className="font-semibold flex items-center gap-2 mb-2">
        <Lock className="w-4 h-4 text-primary-300" /> Cifrado extremo a extremo
      </h3>
      {enabled ? (
        <>
          <p className="text-xs text-green-300 flex items-center gap-1.5 mb-3">
            <ShieldCheck className="w-3.5 h-3.5" /> Activo — la evidencia nueva
            viaja cifrada; ni la plataforma puede verla.
          </p>
          {keyMatches === false && (
            <p className="text-xs text-amber-300 flex items-start gap-1.5 mb-3">
              <AlertTriangle className="w-3.5 h-3.5 mt-0.5 shrink-0" />
              Para abrir evidencia anterior a la vinculación, importa el
              respaldo de la llave que la cifró.
            </p>
          )}
          <div className="flex items-center gap-2 flex-wrap">
            <button type="button" onClick={downloadKeyBackup}
              className="inline-flex items-center gap-1.5 text-xs text-primary-300 hover:text-white border border-white/10 px-3 py-1.5 rounded-full transition">
              <Download className="w-3.5 h-3.5" /> Guardar kit de emergencia
            </button>
            <button type="button" onClick={() => setShowImport(v => !v)}
              className="inline-flex items-center gap-1.5 text-xs text-gray-300 hover:text-white border border-white/10 px-3 py-1.5 rounded-full transition">
              <KeyRound className="w-3.5 h-3.5" /> Importar llave
            </button>
          </div>
        </>
      ) : (
        <>
          <p className="text-xs text-gray-400 mb-3">
            La evidencia se cifra en tu edge con tu llave y solo se descifra en
            tu navegador. <span className="text-amber-300">Si pierdes la llave,
            la evidencia es irrecuperable.</span>
          </p>
          <button type="button" onClick={activate} disabled={busy}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-linear-to-r from-primary-500 to-accent-500 text-white text-xs font-semibold disabled:opacity-50 transition">
            {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Lock className="w-3.5 h-3.5" />}
            {busy ? 'Generando llaves…' : 'Activar cifrado E2E'}
          </button>
          <p className="mt-3 text-[11px] text-amber-300/80 flex items-start gap-1.5">
            <AlertTriangle className="w-3.5 h-3.5 mt-0.5 shrink-0" />
            Se descargará el kit de emergencia — guárdalo fuera de este navegador.
          </p>
        </>
      )}
      {showImport && (
        <form
          className="mt-3 space-y-2"
          onSubmit={async (e) => {
            e.preventDefault()
            try {
              const pub = await importPrivateKey(keyInput)
              // Persistir la llave importada cifrada bajo passphrase.
              const pass = await requestPassphrase({ mode: 'setup' })
              await persistMaterial(pass)
              const matches = !enabled || pub === site.evidence_pubkey
              setKeyMatches(matches)
              setShowImport(false)
              setKeyInput('')
              if (matches) {
                toast.success('Llave importada — la evidencia cifrada ya se puede leer')
              } else {
                toast.error('Llave válida pero no coincide con la del sitio — no descifrará esta evidencia')
              }
            } catch {
              toast.error('Llave inválida — debe ser 64 caracteres hex')
            }
          }}
        >
          <div className="relative">
            <input
              type={showKey ? 'text' : 'password'}
              value={keyInput}
              onChange={e => setKeyInput(e.target.value)}
              placeholder="Pega tu privkey (64 caracteres hex)"
              className="w-full rounded-lg bg-black/30 border border-white/10 px-3 py-2 pr-14 text-xs font-mono text-gray-200 placeholder:text-gray-600"
            />
            <button
              type="button"
              onClick={() => setShowKey(v => !v)}
              className="absolute right-2 top-1/2 -translate-y-1/2 text-[10px] text-gray-500 hover:text-gray-300"
            >
              {showKey ? 'ocultar' : 'ver'}
            </button>
          </div>
          <button type="submit"
            className="text-xs text-primary-300 hover:text-white border border-white/10 px-3 py-1.5 rounded-full transition">
            Usar esta llave
          </button>
        </form>
      )}
      {enabled && <EvidenceDevices key={site.id} site={site} />}
    </div>
  )
}
