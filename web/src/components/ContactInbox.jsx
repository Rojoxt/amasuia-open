import { useEffect, useState } from 'react'
import { vigilanciaAPI } from '../services/api'
import { contactPreview, matchingContacts } from '../lib/contactInbox'

export default function ContactInbox() {
  const [rows, setRows] = useState(null)
  const [error, setError] = useState(false)
  const [query, setQuery] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    vigilanciaAPI.getPlatformContacts(controller.signal).then(({ data }) => {
      if (!Array.isArray(data)) throw new Error()
      if (!controller.signal.aborted) setRows(data)
    }).catch(() => {
      if (!controller.signal.aborted) setError(true)
    })
    return () => controller.abort()
  }, [])
  if (error) return <p role="alert">No se pudo consultar la bandeja. Recarga para reintentar.</p>
  if (!rows) return <p role="status">Consultando contactos…</p>
  const matches = matchingContacts(rows, query)
  return <section className="space-y-3">
    <p className="text-sm text-gray-300">Últimos 200 contactos y tickets registrados. Los chats sin ticket no aparecen aquí.</p>
    <input type="search" aria-label="Buscar por número de ticket o texto" placeholder="Número de ticket o texto"
      className="w-full bg-slate-900 rounded-lg p-3" value={query} onChange={e => setQuery(e.target.value)} />
    {!matches.length && <p role="status">Sin resultados en esta bandeja.</p>}
    {matches.map(row => <details key={row.id} className="rounded-lg border border-white/10 p-3">
      <summary className="cursor-pointer break-words">#{row.id} · {row.status === 'new' ? 'Nuevo' : row.status} · {row.created_at && new Date(row.created_at).toLocaleString('es-PE', { timeZone: 'America/Lima' })} · {row.organizacion || 'Contacto'}</summary>
      <p className="whitespace-pre-wrap break-words mt-3">{contactPreview(row)}</p>
    </details>)}
  </section>
}
