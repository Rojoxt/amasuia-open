import { AlertTriangle, RotateCcw } from 'lucide-react'

export default function ErrorPage({
  code,
  title,
  message,
  onRetry = null,
  retryLabel = 'Reintentar',
  homeTo = '/',
}) {
  return (
    <div className="min-h-screen bg-slate-950 text-white flex items-center justify-center p-6">
      <div role="alert" className="glass rounded-2xl p-8 border border-white/10 max-w-sm w-full text-center">
        <AlertTriangle className="w-10 h-10 text-amber-400 mx-auto mb-3" />
        {code && <p className="text-xs font-semibold tracking-[0.3em] text-primary-400 mb-2">{code}</p>}
        <h1 className="text-lg font-semibold">{title}</h1>
        <p className="text-sm text-gray-400 mt-2">{message}</p>
        <div className="mt-5 flex gap-2">
          {onRetry && (
            <button type="button" onClick={onRetry}
              className="flex-1 inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-full bg-white/5 border border-white/10 text-sm text-gray-300 hover:bg-white/10 transition">
              <RotateCcw className="w-4 h-4" /> {retryLabel}
            </button>
          )}
          <a href={homeTo}
            className="flex-1 px-4 py-2.5 rounded-full bg-linear-to-r from-primary-500 to-accent-500 text-sm font-semibold text-center">
            Inicio
          </a>
        </div>
      </div>
    </div>
  )
}
