import { useState } from 'react'
import { KeyRound, Loader2, ShieldCheck, UserPlus } from 'lucide-react'
import toast from 'react-hot-toast'

import { vigilanciaAPI } from '../services/api'
import { wrapKeyForGrantee } from '../lib/e2e'

/** Compartir evidencia E2E con un oficial (T34 grant-UX).
 *
 * El oficial publica su pubkey X25519 (PATCH /me/profile/) y nos da
 * su `sub` + pubkey. Aquí desenvolvemos la content-key de cada evento
 * con la privkey local, la re-envolvemos a la suya y subimos el grant
 * — la API solo guarda el blob envuelto. */
export default function GrantPanel({ incidentId, events }) {
  const encEvents = (events || []).filter(e => e.enc_scheme && e.wrapped_keys?.citizen)
  const [open, setOpen] = useState(false)
  const [granteeSub, setGranteeSub] = useState('')
  const [pubkey, setPubkey] = useState('')
  const [busy, setBusy] = useState(false)
  const [grants, setGrants] = useState(null)

  if (encEvents.length === 0) return null

  const submit = async () => {
    if (!granteeSub.trim() || !/^[0-9a-fA-F]{64}$/.test(pubkey.trim())) {
      toast.error('Sub del oficial y pubkey (64 hex) requeridos')
      return
    }
    setBusy(true)
    try {
      const items = []
      for (const ev of encEvents) {
        const wrapped = await wrapKeyForGrantee(ev.wrapped_keys, pubkey.trim())
        if (wrapped) items.push({ event_id: ev.id, wrapped_key: wrapped })
      }
      if (!items.length) throw new Error('sin keys desenvueltas')
      const { data } = await vigilanciaAPI.createGrants(incidentId, {
        grantee_sub: granteeSub.trim(), items,
      })
      toast.success(`Acceso otorgado a ${data.granted} evento(s)`)
      setOpen(false); setGrants(data)
    } catch {
      toast.error('No se pudo otorgar el acceso (¿tu llave local cuadra?)')
    } finally { setBusy(false) }
  }

  return (
    <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
      <div className="flex items-center justify-between">
        <p className="text-sm flex items-center gap-2">
          <KeyRound className="w-4 h-4 text-primary-300" />
          Evidencia cifrada E2E — {encEvents.length} evento(s)
          {grants && <span className="text-green-300 flex items-center gap-1"><ShieldCheck className="w-3.5 h-3.5" /> acceso otorgado</span>}
        </p>
        <button type="button" onClick={() => setOpen(o => !o)}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-white/5 border border-white/10 text-xs text-primary-300 hover:bg-white/10 transition">
          <UserPlus className="w-3.5 h-3.5" /> Compartir cifrado
        </button>
      </div>
      {open && (
        <div className="mt-3 space-y-2">
          <input value={granteeSub} onChange={e => setGranteeSub(e.target.value)}
            placeholder="sub del oficial (uuid de su cuenta)"
            className="w-full bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-sm" />
          <input value={pubkey} onChange={e => setPubkey(e.target.value)}
            placeholder="pubkey X25519 del oficial (64 hex)"
            className="w-full bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-sm font-mono" />
          <button type="button" onClick={submit} disabled={busy}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-linear-to-r from-primary-500 to-accent-500 text-white text-xs font-semibold disabled:opacity-50">
            {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <KeyRound className="w-3.5 h-3.5" />}
            {busy ? 'Envolviendo claves…' : 'Otorgar acceso'}
          </button>
          <p className="text-[11px] text-gray-500">
            La clave se desenvuelve y re-envuelve en tu navegador — el servidor nunca la ve.
          </p>
        </div>
      )}
    </div>
  )
}
