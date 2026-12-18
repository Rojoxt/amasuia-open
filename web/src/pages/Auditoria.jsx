import { useEffect, useState } from 'react'
import { ScrollText } from 'lucide-react'
import toast from 'react-hot-toast'

import IntranetNavbar from '../components/IntranetNavbar'
import Spinner from '../components/Spinner'
import EmptyState from '../components/EmptyState'
import { vigilanciaAPI } from '../services/api'

function fmtTs(iso) {
  if (!iso) return '—'
  const d = new Date(iso)
  return d.toLocaleString('es-PE', { dateStyle: 'short', timeStyle: 'medium' })
}

export default function Auditoria() {
  const [rows, setRows] = useState(null)
  const [limit, setLimit] = useState(100)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    setLoading(true)
    vigilanciaAPI.getAuditLog(limit)
      .then(r => setRows(r.data))
      .catch(() => toast.error('No se pudo cargar la bitácora'))
      .finally(() => setLoading(false))
  }, [limit])

  return (
    <div className="min-h-screen bg-linear-to-br from-slate-950 via-slate-900 to-slate-950 text-white">
      <IntranetNavbar />
      <div className="max-w-5xl mx-auto px-4 pt-32 pb-20">
        <h1 className="text-3xl font-bold mb-2 flex items-center gap-3">
          <ScrollText className="w-7 h-7 text-primary-400" /> Bitácora de auditoría
        </h1>
        <p className="text-sm text-gray-400 mb-6">
          Quién accedió a qué evidencia, cuándo y desde qué rol — la transparencia que el sistema promete, hecha visible.
        </p>
        {loading ? (
          <Spinner className="py-10" />
        ) : !rows?.length ? (
          <EmptyState icon={ScrollText} title="Bitácora vacía" hint="Aún no hay acciones sensibles registradas." />
        ) : (
          <>
            <div className="glass rounded-2xl border border-white/10 overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-xs text-gray-400 border-b border-white/10">
                    <th className="px-4 py-3">Fecha</th>
                    <th className="px-4 py-3">Actor</th>
                    <th className="px-4 py-3">Acción</th>
                    <th className="px-4 py-3">Recurso</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map(r => (
                    <tr key={r.id} className="border-b border-white/5 last:border-0">
                      <td className="px-4 py-2.5 font-mono text-xs text-gray-300 whitespace-nowrap">{fmtTs(r.ts)}</td>
                      <td className="px-4 py-2.5">usuario #{r.actor}</td>
                      <td className="px-4 py-2.5 font-medium">{r.action}</td>
                      <td className="px-4 py-2.5 text-gray-400">{r.resource}{r.resource_id != null ? ` #${r.resource_id}` : ''}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {rows.length >= limit && (
              <button onClick={() => setLimit(l => l + 100)}
                className="mt-4 px-4 py-2 rounded-full bg-white/5 hover:bg-white/10 text-sm">
                Cargar más
              </button>
            )}
          </>
        )}
      </div>
    </div>
  )
}
