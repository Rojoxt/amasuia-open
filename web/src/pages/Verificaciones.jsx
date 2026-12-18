import { useEffect, useState } from 'react'
import { UserCheck, Check, X } from 'lucide-react'
import toast from 'react-hot-toast'

import IntranetNavbar from '../components/IntranetNavbar'
import Spinner from '../components/Spinner'
import EmptyState from '../components/EmptyState'
import { roleChipCls, roleChips } from '../lib/roleLabels'
import { vigilanciaAPI } from '../services/api'

function fmtTs(iso) {
  if (!iso) return '—'
  return new Date(iso).toLocaleString('es-PE', { dateStyle: 'short', timeStyle: 'short' })
}

const KIND_LABEL = { phone: 'Teléfono', document: 'Documento' }
const STATUS_CLS = {
  approved: 'bg-emerald-500/20 text-emerald-300',
  rejected: 'bg-red-500/20 text-red-300',
  expired: 'bg-white/10 text-gray-400',
  pending: 'bg-amber-500/20 text-amber-300',
}

function Row({ v, onReviewed }) {
  const [busy, setBusy] = useState(false)

  async function review(decision) {
    const note = decision === 'reject'
      ? window.prompt('Motivo del rechazo (visible para el usuario):')?.trim()
      : null
    if (decision === 'reject' && note == null) return
    setBusy(true)
    try {
      await vigilanciaAPI.reviewVerification(v.id, { decision, note: note || null })
      toast.success(decision === 'approve' ? 'Verificación aprobada' : 'Verificación rechazada')
      onReviewed()
    } catch {
      toast.error('No se pudo registrar la decisión')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="glass rounded-2xl border border-white/10 p-4 flex flex-wrap items-center gap-4">
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-semibold">{KIND_LABEL[v.kind] || v.kind}</span>
          <span className={`text-xs px-2 py-0.5 rounded-full ${STATUS_CLS[v.status] || STATUS_CLS.pending}`}>{v.status}</span>
          <span className="text-xs text-gray-300" title={v.user_sub}>
            {v.user?.display_name || v.user?.email || `usuario ${v.user_sub}`}
          </span>
          {v.user?.display_name && v.user?.email && (
            <span className="text-xs text-gray-500">{v.user.email}</span>
          )}
          {roleChips(v.user?.organizations).map(c => (
            <span key={`${c.role}|${c.org || ''}`} title={c.org ? `${c.label} en ${c.org}` : c.label}
              className={`text-[10px] px-2 py-0.5 rounded-full border ${roleChipCls(c.role)}`}>
              {c.label}{c.org ? ` · ${c.org}` : ''}
            </span>
          ))}
        </div>
        <p className="text-xs text-gray-400 mt-1">
          solicitada {fmtTs(v.requested_at)}
          {v.expires_at && ` · vence ${fmtTs(v.expires_at)}`}
          {v.reviewed_at && ` · revisada ${fmtTs(v.reviewed_at)} por ${v.reviewed_by || 'staff'}`}
        </p>
        {v.payload && Object.keys(v.payload).length > 0 && (
          <p className="mt-1 text-xs font-mono text-gray-500 truncate">
            {Object.entries(v.payload).map(([k, val]) => `${k}: ${val}`).join(' · ')}
          </p>
        )}
        {v.review_note && <p className="mt-1 text-xs text-gray-500">nota: {v.review_note}</p>}
      </div>
      {v.status === 'pending' && (
        <div className="flex flex-wrap items-center gap-2">
          <button disabled={busy} onClick={() => review('approve')}
            className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/20 px-3 py-1.5 text-sm text-emerald-200 hover:bg-emerald-500/30 disabled:opacity-50">
            <Check size={14} /> Aprobar
          </button>
          <button disabled={busy} onClick={() => review('reject')}
            className="inline-flex items-center gap-1.5 rounded-full bg-red-500/20 px-3 py-1.5 text-sm text-red-200 hover:bg-red-500/30 disabled:opacity-50">
            <X size={14} /> Rechazar
          </button>
        </div>
      )}
    </div>
  )
}

export default function Verificaciones() {
  const [rows, setRows] = useState(null)
  const [filter, setFilter] = useState('pending')
  const [loading, setLoading] = useState(true)

  function load() {
    setLoading(true)
    vigilanciaAPI.getVerifications({ status: filter })
      .then(r => setRows(r.data))
      .catch(() => toast.error('No se pudo cargar la cola'))
      .finally(() => setLoading(false))
  }
  useEffect(load, [filter])

  return (
    <div className="min-h-screen bg-linear-to-br from-slate-950 via-slate-900 to-slate-950 text-white">
      <IntranetNavbar />
      <div className="max-w-4xl mx-auto px-4 pt-32 pb-20">
        <h1 className="text-3xl font-bold mb-2 flex items-center gap-3">
          <UserCheck className="w-7 h-7 text-primary-400" /> Verificación de usuarios
        </h1>
        <p className="text-sm text-gray-400 mb-6">
          Quien opera funciones sensibles debe estar verificado — teléfono y documento, revisión humana.
        </p>
        <div className="flex flex-wrap gap-2 mb-6">
          {['pending', 'approved', 'rejected', 'all'].map(f => (
            <button key={f} onClick={() => setFilter(f)}
              className={`px-4 py-1.5 rounded-full text-sm ${filter === f ? 'bg-primary-500/40 text-primary-100' : 'bg-white/5 text-gray-400 hover:bg-white/10'}`}>
              {{ pending: 'Pendientes', approved: 'Aprobadas', rejected: 'Rechazadas', all: 'Todas' }[f]}
            </button>
          ))}
        </div>
        {loading ? (
          <Spinner className="py-10" />
        ) : !rows?.length ? (
          <EmptyState icon={UserCheck} title="Cola vacía"
            hint={filter === 'pending' ? 'No hay verificaciones esperando revisión.' : 'Sin registros en este estado.'} />
        ) : (
          <div className="space-y-3">
            {rows.map(v => <Row key={v.id} v={v} onReviewed={load} />)}
          </div>
        )}
      </div>
    </div>
  )
}
