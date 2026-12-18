import { TrendingUp, TrendingDown, Minus } from 'lucide-react'

// Clases estáticas — Tailwind no compila `text-${color}-600` dinámico.
const VALUE_COLORS = {
  blue: 'text-accent-400',
  green: 'text-green-400',
  orange: 'text-orange-400',
  purple: 'text-accent-400',
}
const BAR_COLORS = {
  blue: 'bg-accent-500',
  green: 'bg-green-500',
  orange: 'bg-orange-500',
  purple: 'bg-accent-500',
}

export default function StatsPanel({ stats }) {
  if (!stats) return null

  const metrics = [
    {
      label: 'Incidentes Hoy',
      value: stats.today_incidents ?? 0,
      change: stats.today_vs_yesterday,
      color: 'blue'
    },
    {
      label: 'Resueltos',
      value: stats.resolved_today ?? 0,
      percentage: stats.resolution_rate,
      color: 'green'
    },
    {
      label: 'Tiempo Promedio',
      // != null: 0s es un valor real, no "sin datos"
      value: stats.avg_response_time != null ? `${Math.round(stats.avg_response_time / 60)}m` : 'N/A',
      change: stats.response_time_change,
      color: 'orange'
    },
    {
      label: 'Tasa de Éxito',
      value: stats.success_rate != null ? `${Math.round(stats.success_rate)}%` : 'N/A',
      color: 'purple'
    }
  ]

  return (
    <div className="bg-slate-900/90 backdrop-blur rounded-lg shadow-lg border border-white/10 p-4">
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
        {metrics.map((metric, idx) => (
          <div key={idx} className="text-center">
            <p className="text-xs text-gray-300 mb-1">{metric.label}</p>
            <p className={`text-2xl font-bold ${VALUE_COLORS[metric.color]}`}>
              {metric.value}
            </p>
            {metric.change !== undefined && (
              <div className="flex items-center justify-center mt-1 text-xs">
                {metric.change > 0 ? (
                  <>
                    <TrendingUp className="w-3 h-3 text-red-500 mr-1" />
                    <span className="text-red-500">+{metric.change}%</span>
                  </>
                ) : metric.change < 0 ? (
                  <>
                    <TrendingDown className="w-3 h-3 text-green-500 mr-1" />
                    <span className="text-green-500">{metric.change}%</span>
                  </>
                ) : (
                  <>
                    <Minus className="w-3 h-3 text-gray-400 mr-1" />
                    <span className="text-gray-400">0%</span>
                  </>
                )}
              </div>
            )}
            {metric.percentage !== undefined && (
              <div className="mt-1">
                <div className="h-1 bg-white/10 rounded-full overflow-hidden">
                  <div 
                    className={`h-full ${BAR_COLORS[metric.color]} rounded-full transition-all`}
                    style={{ width: `${metric.percentage}%` }}
                  />
                </div>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
