import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { vigilanciaAPI } from '../services/api'
import Spinner from './Spinner'

const PAGE_SIZE = 20

export default function ReportAppealQueue() {
  const [cursor, setCursor] = useState(0)
  const [rows, setRows] = useState(null)
  const [error, setError] = useState(false)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    vigilanciaAPI.getReportAppealQueue({
      after_id: cursor,
      limit: PAGE_SIZE + 1,
    }, controller.signal).then(({ data }) => {
      if (!controller.signal.aborted) setRows(data)
    }).catch(() => {
      if (!controller.signal.aborted) setError(true)
    })
    return () => controller.abort()
  }, [cursor, attempt])

  function load(afterId) {
    setError(false)
    setRows(null)
    setCursor(afterId)
    setAttempt(value => value + 1)
  }

  const page = rows?.slice(0, PAGE_SIZE)
  return (
    <section aria-label="Apelaciones pendientes" className="space-y-3">
      {error ? <p role="alert" className="text-red-300">No se pudo cargar la bandeja de apelaciones.</p>
        : !page ? <Spinner />
        : page.length === 0 ? <p className="text-gray-400">{cursor ? 'No quedan más apelaciones en esta vista.' : 'No hay apelaciones pendientes.'}</p>
        : (
          <ul className="space-y-3">
            {page.map(appeal => (
              <li key={appeal.id} className="rounded-xl border border-white/10 p-4">
                <Link className="font-medium text-primary-300 underline" to={`/incidents/${appeal.incident_id}#revision-reporte`}>
                  Revisar apelación #{appeal.id} del reporte #{appeal.incident_id}
                </Link>
                <p className="mt-1 text-sm text-gray-300 whitespace-pre-wrap break-words">{appeal.reason}</p>
              </li>
            ))}
          </ul>
        )}
      <button className="text-sm text-primary-300 underline" onClick={() => load(0)} type="button">
        Actualizar bandeja
      </button>
      {rows?.length > PAGE_SIZE && (
        <button className="ml-4 text-sm text-primary-300 underline" onClick={() => load(page.at(-1).id)} type="button">
          Ver siguientes
        </button>
      )}
    </section>
  )
}
