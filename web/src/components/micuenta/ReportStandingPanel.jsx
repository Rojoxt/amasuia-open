import { Flag } from 'lucide-react'
import { Link } from 'react-router-dom'

export default function ReportStandingPanel({ reportStanding }) {
  if (!reportStanding) return null

  const suspended = reportStanding.suspended && reportStanding.reports_suspended_until
  const until = suspended
    ? new Date(reportStanding.reports_suspended_until).toLocaleString('es-PE')
    : null

  return (
    <div className={`glass rounded-2xl p-5 border ${suspended ? 'border-red-500/30' : 'border-white/10'}`}>
      <div className="flex items-center gap-3">
        <Flag className={`w-5 h-5 ${suspended ? 'text-red-400' : 'text-primary-400'}`} />
        <div>
          <p className="font-medium">Estado de reportes</p>
          <p className={`text-xs ${suspended ? 'text-red-300' : 'text-gray-400'}`}>
            {suspended ? `Suspendido hasta ${until}` : 'Activo'}
          </p>
        </div>
      </div>
      <p className="text-xs text-gray-500 mt-3">
        {reportStanding.points} puntos vigentes · umbral de {reportStanding.threshold} puntos en {reportStanding.window_days} días.
      </p>
      {!!reportStanding.counted_verdicts?.length && (
        <ul className="mt-3 space-y-2 text-sm">
          {reportStanding.counted_verdicts.map(({ incident_id }) => (
            <li key={incident_id}>
              <Link to={`/mis-incidencias/${incident_id}#apelaciones`} className="text-primary-300 underline">
                Ver apelaciones del reporte #{incident_id}
              </Link>
            </li>
          ))}
        </ul>
      )}
      {suspended && (
        <div className="mt-3 text-sm">
          <p className="text-gray-300">Motivo: abuso confirmado en reportes previos.</p>
          <Link to="/soporte" className="inline-flex mt-2 text-primary-300 hover:text-white underline underline-offset-4">
            Pedir ayuda
          </Link>
        </div>
      )}
    </div>
  )
}
