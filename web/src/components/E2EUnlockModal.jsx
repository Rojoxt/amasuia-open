import { useEffect, useState } from 'react'
import { Lock, KeyRound, Loader2 } from 'lucide-react'

import useE2EUnlock from '../lib/e2eUnlockStore'

/** Modal global de passphrase E2E: la lib pide la passphrase para
 * descifrar evidencia (`mode: 'unlock'`) o para protegerla por primera
 * vez / tras importar (`mode: 'setup'`). Se monta una vez en App. */
export default function E2EUnlockModal() {
  const pending = useE2EUnlock(s => s.pending)
  const done = useE2EUnlock(s => s.done)
  const cancel = useE2EUnlock(s => s.cancel)
  const [pass, setPass] = useState('')
  const [confirm, setConfirm] = useState('')
  const [busy, setBusy] = useState(false)
  const setup = pending?.opts?.mode === 'setup'

  useEffect(() => {
    if (pending) { setPass(''); setConfirm(''); setBusy(false) }
  }, [pending])
  if (!pending) return null

  const submit = (e) => {
    e.preventDefault()
    if (setup && (pass.length < 8 || pass !== confirm)) return
    setBusy(true)
    done(pass)
  }

  return (
    <div className="fixed inset-0 z-100 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4">
      <form onSubmit={submit}
        className="w-full max-w-sm rounded-2xl border border-white/10 bg-surface max-h-[calc(100dvh-2rem)] overflow-y-auto p-6 shadow-2xl">
        <h3 className="font-semibold flex items-center gap-2 mb-1">
          {setup
            ? <KeyRound className="w-4 h-4 text-primary-300" />
            : <Lock className="w-4 h-4 text-primary-300" />}
          {setup ? 'Protege tu llave de cifrado' : 'Desbloquear evidencia cifrada'}
        </h3>
        <p className="text-xs text-gray-400 mb-4">
          {setup
            ? 'Elige una passphrase: cifra tu llave E2E en este navegador. Sin ella (y sin el respaldo) la evidencia queda ilegible para siempre.'
            : 'Tu llave E2E está cifrada en este navegador. Ingresa tu passphrase para descifrar la evidencia.'}
        </p>
        <input
          type="password" autoFocus required
          minLength={setup ? 8 : 1}
          value={pass} onChange={e => setPass(e.target.value)}
          placeholder={setup ? 'Passphrase (mín. 8 caracteres)' : 'Passphrase'}
          className="w-full rounded-lg bg-black/40 border border-white/10 px-3 py-2 text-sm text-gray-200 placeholder:text-gray-600 focus:border-primary-500 outline-none mb-2"
        />
        {setup && (
          <input
            type="password" required
            value={confirm} onChange={e => setConfirm(e.target.value)}
            placeholder="Repite la passphrase"
            className="w-full rounded-lg bg-black/40 border border-white/10 px-3 py-2 text-sm text-gray-200 placeholder:text-gray-600 focus:border-primary-500 outline-none mb-2"
          />
        )}
        {pending.opts?.error && (
          <p className="text-xs text-red-400 mb-2">{pending.opts.error}</p>
        )}
        {setup && pass && pass !== confirm && (
          <p className="text-xs text-amber-400 mb-2">Las passphrases no coinciden</p>
        )}
        <div className="flex items-center gap-2 mt-4">
          <button type="submit" disabled={busy || (setup && (pass.length < 8 || pass !== confirm))}
            className="flex-1 inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-full bg-linear-to-r from-primary-500 to-accent-500 text-white text-xs font-semibold disabled:opacity-50 transition">
            {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Lock className="w-3.5 h-3.5" />}
            {setup ? 'Guardar y proteger' : 'Desbloquear'}
          </button>
          <button type="button" onClick={cancel}
            className="text-xs text-gray-400 hover:text-white border border-white/10 px-3 py-2 rounded-full transition">
            Cancelar
          </button>
        </div>
      </form>
    </div>
  )
}
