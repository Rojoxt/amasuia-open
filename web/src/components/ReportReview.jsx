import { useEffect, useRef, useState } from 'react'
import { vigilanciaAPI } from '../services/api'

const VERDICTS = {
  pending: 'Pendiente de corroboración',
  corroborated: 'Corroborado',
  confirmed_abuse: 'Abuso confirmado',
}

export default function ReportReview({ incidentId }) {
  const [review, setReview] = useState(null)
  const [appeal, setAppeal] = useState(null)
  const [verdict, setVerdict] = useState('pending')
  const [reason, setReason] = useState('')
  const [saving, setSaving] = useState(false)
  const [conflict, setConflict] = useState(false)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const request = useRef(null)

  useEffect(() => {
    const controller = new AbortController()
    request.current = controller
    Promise.all([
      vigilanciaAPI.getReportReview(incidentId, controller.signal),
      vigilanciaAPI.getReportAppeals(incidentId, controller.signal),
    ]).then(([{ data }, { data: appeals }]) => {
      if (controller.signal.aborted) return
      setReview(data)
      setVerdict(data.verdict)
      setAppeal(appeals.find(item => item.status === 'pending' && item.review_id === data.review_id) ?? null)
    }).catch(err => {
      if (controller.signal.aborted || [401, 403, 404].includes(err.response?.status)) return
      setError('No se pudo consultar la revisión.')
    })
    return () => controller.abort()
  }, [incidentId, attempt])

  useEffect(() => {
    if (review && window.location.hash === '#revision-reporte') {
      document.getElementById('revision-reporte')?.scrollIntoView()
    }
  }, [review])

  function reload() {
    setError('')
    setConflict(false)
    setReview(null)
    setAttempt(value => value + 1)
  }

  async function save(event) {
    event.preventDefault()
    if (!review || saving || conflict || !reason.trim()) return
    const { signal } = request.current
    setSaving(true)
    setError('')
    try {
      const { data } = await vigilanciaAPI.saveReportReview(incidentId, {
        verdict,
        reason: reason.trim(),
        previous_review_id: review.review_id,
        ...(appeal && { appeal_id: appeal.id }),
      }, signal)
      if (signal.aborted) return
      setReview(data)
      setAppeal(null)
      setReason('')
    } catch (err) {
      if (signal.aborted) return
      const stale = err.response?.status === 409
      setConflict(stale)
      setError(stale ? 'Otra revisión cambió el reporte. Recarga antes de guardar.' : 'No se pudo guardar la revisión.')
    } finally {
      if (!signal.aborted) setSaving(false)
    }
  }

  if (!review && !error) return null
  const fieldClass = 'block w-full mt-1 rounded border border-slate-600 bg-slate-900 p-2 text-white'

  return (
    <section id="revision-reporte" className="scroll-mt-32 mt-5 border-t border-white/10 pt-4 text-sm">
      <h2 className="font-semibold text-white">Revisión del reporte ciudadano</h2>
      {review && (
        <form onSubmit={save} className="mt-2 space-y-3">
          <p role="status" className="text-gray-300">
            Estado actual · {VERDICTS[review.verdict]}
            {review.reason && <span className="block">{review.reason}</span>}
          </p>
          {appeal && (
            <div className="rounded-lg bg-white/5 p-3 text-gray-300">
              <p className="font-medium">Apelación pendiente #{appeal.id}</p>
              <p className="whitespace-pre-wrap break-words">{appeal.reason}</p>
            </div>
          )}
          <label className="block text-gray-300">
            Decisión
            <select value={verdict} onChange={e => setVerdict(e.target.value)} disabled={saving} className={fieldClass}>
              {Object.entries(VERDICTS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
          <label className="block text-gray-300">
            Motivo de la revisión
            <textarea value={reason} onChange={e => setReason(e.target.value)} required maxLength={500} rows={2} disabled={saving} className={fieldClass} />
          </label>
          <button type="submit" disabled={saving || conflict || !reason.trim()} className="rounded bg-primary-600 px-3 py-2 font-semibold text-white disabled:opacity-50">
            {saving ? 'Guardando…' : appeal ? 'Resolver apelación' : 'Guardar revisión'}
          </button>
        </form>
      )}
      {error && <p role="alert" className="mt-2 text-red-300">{error}</p>}
      {error && (!review || conflict) && (
        <button type="button" onClick={reload} className="mt-2 text-primary-300 underline">Recargar revisión</button>
      )}
    </section>
  )
}
