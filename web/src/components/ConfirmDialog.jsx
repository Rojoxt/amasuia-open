import { useEffect } from 'react'
import { AlertTriangle, Loader2 } from 'lucide-react'

// Modal de confirmación — reemplaza window.confirm nativo (rompe el
// tema oscuro y no permite texto rico ni estado busy).
export default function ConfirmDialog({
  open,
  title = '¿Confirmar?',
  message,
  confirmLabel = 'Confirmar',
  cancelLabel = 'Cancelar',
  busy = false,
  danger = true,
  onConfirm,
  onCancel,
}) {
  useEffect(() => {
    if (!open) return
    const onKey = (e) => { if (e.key === 'Escape' && !busy) onCancel?.() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, busy, onCancel])

  if (!open) return null

  return (
    <div className="fixed inset-0 z-[100] [&>div]:max-h-[calc(100dvh-2rem)] [&>div]:overflow-y-auto bg-black/70 flex items-center justify-center p-4"
      onClick={() => !busy && onCancel?.()}>
      <div className="bg-surface rounded-2xl p-6 border border-white/10 max-w-md w-full"
        onClick={e => e.stopPropagation()}
        role="alertdialog" aria-modal="true" aria-label={title}>
        <div className="flex items-start gap-3">
          <div className={`shrink-0 w-10 h-10 rounded-full flex items-center justify-center ${
            danger ? 'bg-red-500/15 text-red-400' : 'bg-primary-500/15 text-primary-300'}`}>
            <AlertTriangle className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <h3 className="text-lg font-semibold">{title}</h3>
            {message && <p className="text-sm text-gray-400 mt-1">{message}</p>}
          </div>
        </div>
        <div className="mt-6 flex gap-2">
          <button type="button" onClick={onCancel} disabled={busy}
            className="flex-1 px-4 py-2.5 rounded-full bg-white/5 border border-white/10 text-gray-300 hover:bg-white/10 transition disabled:opacity-50">
            {cancelLabel}
          </button>
          <button type="button" onClick={onConfirm} disabled={busy}
            className={`flex-1 inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-full font-semibold transition disabled:opacity-50 ${
              danger
                ? 'bg-red-600 hover:bg-red-500 text-white'
                : 'bg-linear-to-r from-primary-500 to-accent-500 text-white'}`}>
            {busy && <Loader2 className="w-4 h-4 animate-spin" />}
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  )
}
