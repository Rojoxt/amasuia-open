import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Check, ShieldCheck, X } from 'lucide-react'
import { groupPendingConsent, selectedConsentTargets } from '../../lib/consentTray'

const CLASS_LABEL = {
  dog: 'Perrito / perro',
  person: 'Persona',
  cat: 'Gato',
  car: 'Vehículo',
  '': 'Cualquier movimiento',
}

function fmtShort(iso) {
  if (!iso) return '—'
  return new Date(iso).toLocaleString([], {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function ConsentGroup({ targets, busy, decide }) {
  const [selection, setSelection] = useState(() => new Set())
  const search = targets[0]
  const selected = selectedConsentTargets(targets, selection)
  const allSelected = selected.length === targets.length

  function toggle(targetId, checked) {
    setSelection(current => {
      const next = new Set(current)
      if (checked) next.add(targetId)
      else next.delete(targetId)
      return next
    })
  }

  return (
    <details className="rounded-xl p-3 bg-white/5 border border-white/10 text-xs">
      <summary className="cursor-pointer font-semibold text-white">
        {CLASS_LABEL[search.class_hint || ''] || search.class_hint} · {targets.length} {targets.length === 1 ? 'cámara visible' : 'cámaras visibles'}
      </summary>
      <p className="text-gray-400 mt-1">{fmtShort(search.ts_from)} → {fmtShort(search.ts_to)}</p>
      {search.note && <p className="text-gray-300">“{search.note}”</p>}
      {targets.length > 1 && (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={() => setSelection(new Set(allSelected ? [] : targets.map(t => t.target_id)))}
            className="text-primary-300 underline disabled:opacity-50"
          >
            {allSelected ? 'Quitar selección' : 'Seleccionar todas las visibles'}
          </button>
          <button
            type="button"
            disabled={busy || selected.length === 0}
            onClick={() => decide(selected, true)}
            className="rounded-lg px-3 py-1.5 bg-emerald-700 font-semibold disabled:opacity-50"
          >
            Permitir selección ({selected.length})
          </button>
        </div>
      )}
      <ul className="divide-y divide-white/10 mt-2">
        {targets.map(target => (
          <li key={target.target_id} className="py-2 space-y-1">
            <div className="flex items-start gap-2">
              {targets.length > 1 && (
                <input
                  type="checkbox"
                  aria-label={`Seleccionar ${target.camera_name}`}
                  checked={selection.has(target.target_id)}
                  disabled={busy}
                  onChange={event => toggle(target.target_id, event.target.checked)}
                />
              )}
              <span className="font-medium break-all">{target.camera_name}</span>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => decide([target.target_id], true)}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-600/80 hover:bg-emerald-500 font-semibold disabled:opacity-50"
              >
                <Check className="w-3.5 h-3.5" /> Permitir
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={() => decide([target.target_id], false)}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-white/10 hover:bg-rose-500/30 font-semibold disabled:opacity-50"
              >
                <X className="w-3.5 h-3.5" /> Rechazar
              </button>
            </div>
          </li>
        ))}
      </ul>
    </details>
  )
}

export default function ConsentTray({ pendingConsent = [], onDecideConsent }) {
  const [busy, setBusy] = useState(false)
  const groups = groupPendingConsent(pendingConsent)

  const decide = async (targetIds, approve) => {
    setBusy(true)
    try {
      await onDecideConsent(targetIds, approve)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="glass rounded-2xl p-5 border border-white/10">
      <h3 className="font-semibold flex items-center gap-2">
        <ShieldCheck className="w-4.5 h-4.5 text-emerald-400" />
        Solicitudes de vecinos
      </h3>
      {groups.length > 0 && (
        <p className="text-xs text-gray-400 mt-2">
          {groups.length} {groups.length === 1 ? 'búsqueda visible' : 'búsquedas visibles'} · {pendingConsent.length} {pendingConsent.length === 1 ? 'orden pendiente visible' : 'órdenes pendientes visibles'}
        </p>
      )}
      {busy && <p role="status" className="text-xs text-gray-300 mt-2">Registrando decisiones…</p>}
      {pendingConsent.length === 0 ? (
        <p className="text-xs text-gray-500 mt-2">
          No tienes solicitudes pendientes de vecinos cercanos.
        </p>
      ) : (
        <div className="space-y-2 mt-3">
          {groups.map(group => (
            <ConsentGroup key={group.key} targets={group.targets} busy={busy} decide={decide} />
          ))}
        </div>
      )}
      <Link to="/red-vecinal"
        className="inline-block mt-3 text-xs text-primary-400 hover:underline">
        Buscar en la red vecinal →
      </Link>
    </div>
  )
}
