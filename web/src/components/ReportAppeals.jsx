import { useEffect, useState } from 'react'
import { vigilanciaAPI } from '../services/api'

const STATUS = {
  pending: 'Pendiente de revisión',
  upheld: 'Veredicto ratificado',
  corrected: 'Veredicto corregido',
  superseded: 'Veredicto reemplazado por otra revisión',
}

export default function ReportAppeals({ incidentId }) {
  const [appeals, setAppeals] = useState(null)
  const [reviewId, setReviewId] = useState(null)
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [loadError, setLoadError] = useState(false)
  const [saving, setSaving] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [rejectedReviewId, setRejectedReviewId] = useState(null)

  useEffect(() => {
    const controller = new AbortController()
    vigilanciaAPI.getMyReportAppeals(incidentId, controller.signal).then(async ({ data }) => {
      if (controller.signal.aborted) return
      setAppeals(data)
      const eligibility = await vigilanciaAPI.getReportAppealEligibility(incidentId, controller.signal).catch(async err => {
        if (err.response?.status !== 404 || err.response?.data?.detail !== 'Not Found') throw err
        const standing = await vigilanciaAPI.getMyReportStanding()
        const verdict = standing.data.counted_verdicts?.find(row => row.incident_id === incidentId)
        return { data: { review_id: verdict?.review_id ?? null } }
      })
      if (!controller.signal.aborted) {
        setReviewId(eligibility.data.review_id)
      }
    }).catch(err => {
      if (!controller.signal.aborted && err.response?.status !== 404) {
        setLoadError(true)
      }
    })
    return () => controller.abort()
  }, [incidentId, attempt])

  useEffect(() => {
    if (appeals && window.location.hash === '#apelaciones') {
      document.getElementById('apelaciones')?.scrollIntoView()
    }
  }, [appeals])

  async function submit(event) {
    event.preventDefault()
    if (saving || !reviewId || !reason.trim()) return
    setSaving(true)
    setError('')
    try {
      const { data } = await vigilanciaAPI.submitReportAppeal(incidentId, {
        review_id: reviewId,
        reason: reason.trim(),
      })
      setAppeals(previous => [data, ...previous.filter(appeal => appeal.id !== data.id)])
      setReason('')
    } catch (err) {
      if (err.response?.status === 409) {
        setRejectedReviewId(reviewId)
        setAttempt(value => value + 1)
        setError('El veredicto cambió o ya tiene una apelación. Consulta el historial.')
      } else {
        setError('No se pudo enviar la apelación. Puedes volver a intentarlo.')
      }
    } finally {
      setSaving(false)
    }
  }

  if (!appeals && !loadError) return null
  const canAppeal = appeals && reviewId && reviewId !== rejectedReviewId
    && !appeals.some(appeal => appeal.review_id === reviewId)

  return (
    <section id="apelaciones" className="glass scroll-mt-32 rounded-2xl p-5 border border-white/10 mb-6 space-y-3">
      <h2 className="font-semibold">Apelaciones del reporte</h2>
      {!!appeals?.length && (
        <ul className="space-y-2 text-sm">
          {appeals.map(appeal => (
            <li key={appeal.id} className="rounded-lg bg-white/5 p-3">
              <p>{STATUS[appeal.status]}</p>
              <p className="text-gray-400 whitespace-pre-wrap break-words">{appeal.reason}</p>
            </li>
          ))}
        </ul>
      )}
      {canAppeal ? (
        <form onSubmit={submit} className="space-y-2">
          <label className="block text-sm">
            Motivo de la apelación
            <textarea value={reason} onChange={e => setReason(e.target.value)} rows={3}
              maxLength={500} required disabled={saving}
              className="block mt-1 w-full rounded-lg border border-slate-600 bg-slate-900 p-2" />
          </label>
          <button type="submit" disabled={saving || !reason.trim()}
            className="rounded-lg bg-primary-600 px-3 py-2 text-sm font-medium disabled:opacity-50">
            {saving ? 'Enviando…' : 'Enviar apelación'}
          </button>
        </form>
      ) : appeals?.length === 0 && <p className="text-sm text-gray-400">No hay apelaciones registradas.</p>}
      {error && <p role="alert" className="text-sm text-red-300">{error}</p>}
      {loadError && (
        <div className="space-y-2">
          <p role="alert" className="text-sm text-red-300">No se pudieron consultar las apelaciones o el veredicto vigente.</p>
          <button type="button" className="text-sm text-primary-300 underline" onClick={() => {
            setLoadError(false)
            setAttempt(value => value + 1)
          }}>Volver a consultar</button>
        </div>
      )}
    </section>
  )
}
