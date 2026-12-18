import { useState } from 'react'
import { X, FileDown, Package, Share2, CheckCircle, MessageCircle } from 'lucide-react'
import toast from 'react-hot-toast'

// Wizard de denuncia y entrega (spec POLICIA-INTERFAZ §3.4):
//   paso 1 — denuncia PDF (folio sha256 + cronología + watermark)
//   paso 2 — paquete de evidencia con enlaces firmados TTL
//   paso 3 — entregar: copiar o enviar por WhatsApp a fiscalía/autoridad
// Las acciones reales las ejecuta el padre (ya auditadas en backend).
export default function EntregaWizard({ open, onClose, apiBase, onComplaint, onPackage, pkgLinks }) {
  const [step, setStep] = useState(1)
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState({ pdf: false, pkg: false })

  if (!open) return null

  const run = async (key, fn, next) => {
    setBusy(true)
    const ok = await fn()
    setBusy(false)
    if (ok !== false) {
      setDone((d) => ({ ...d, [key]: true }))
      if (next) setStep(next)
    }
  }

  const waLink = (url) =>
    `https://wa.me/?text=${encodeURIComponent(`Evidencia firmada AmasuIA — enlace con caducidad automática:\n${apiBase}${url}`)}`

  const stepCls = (n) =>
    `w-6 h-6 rounded-full flex items-center justify-center text-[10px] font-bold border-2 ${
      step > n || (n === 1 && done.pdf) || (n === 2 && done.pkg)
        ? 'bg-green-500/20 border-green-500 text-green-400'
        : step === n ? 'border-primary-400 text-primary-300' : 'border-slate-600 text-slate-500'
    }`

  return (
    <div className="fixed inset-0 z-[100] [&>div]:max-h-[calc(100dvh-2rem)] [&>div]:overflow-y-auto flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm" onClick={onClose}>
      <div
        role="dialog" aria-modal="true" aria-label="Asistente de denuncia y entrega"
        className="w-full max-w-lg bg-slate-900 border border-white/10 rounded-2xl p-5 space-y-4"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between">
          <h2 className="font-bold text-white">Denuncia y entrega de evidencia</h2>
          <button onClick={onClose} className="p-1.5 rounded-lg hover:bg-white/10 text-gray-400" aria-label="Cerrar">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex items-center gap-2">
          {['Denuncia PDF', 'Paquete', 'Entregar'].map((label, i) => (
            <div key={label} className="flex items-center gap-2 flex-1 last:flex-none">
              <div className="flex flex-col items-center">
                <div className={stepCls(i + 1)}>{i + 1}</div>
                <span className="text-[10px] text-gray-400 mt-1 whitespace-nowrap">{label}</span>
              </div>
              {i < 2 && <div className="flex-1 h-0.5 bg-slate-700 mb-4" />}
            </div>
          ))}
        </div>

        {step === 1 && (
          <div className="space-y-3">
            <p className="text-sm text-gray-300">
              Genera la denuncia formal: cronología de eventos, cadena de custodia y
              folio sha256 recomputable con watermark. Es el documento que la
              fiscalía puede verificar sin confiar en nosotros.
            </p>
            <div className="flex gap-2">
              <button
                disabled={busy}
                onClick={() => run('pdf', onComplaint, 2)}
                className="flex-1 py-2.5 rounded-xl bg-accent-600 hover:bg-accent-700 text-white text-sm font-medium disabled:opacity-50 flex items-center justify-center gap-2"
              >
                <FileDown className="w-4 h-4" /> {done.pdf ? 'Regenerar PDF' : 'Generar denuncia PDF'}
              </button>
              <button onClick={() => setStep(2)} className="px-4 py-2.5 rounded-xl bg-white/5 text-gray-300 text-sm hover:bg-white/10">
                Omitir
              </button>
            </div>
          </div>
        )}

        {step === 2 && (
          <div className="space-y-3">
            <p className="text-sm text-gray-300">
              Empaqueta todos los binarios del incidente (snapshots y clips) en
              enlaces firmados individuales con caducidad automática.
            </p>
            <div className="flex gap-2">
              <button
                disabled={busy}
                onClick={() => run('pkg', onPackage, 3)}
                className="flex-1 py-2.5 rounded-xl bg-slate-700 hover:bg-slate-600 text-white text-sm font-medium disabled:opacity-50 flex items-center justify-center gap-2"
              >
                <Package className="w-4 h-4" /> {done.pkg ? 'Regenerar enlaces' : 'Generar paquete de evidencia'}
              </button>
              <button onClick={() => setStep(3)} className="px-4 py-2.5 rounded-xl bg-white/5 text-gray-300 text-sm hover:bg-white/10">
                Omitir
              </button>
            </div>
          </div>
        )}

        {step === 3 && (
          <div className="space-y-3">
            <p className="text-sm text-gray-300">
              Entrega los enlaces a la autoridad o fiscalía. Cada enlace caduca
              solo (TTL) y puede revocarse al instante desde la tabla de la ficha.
            </p>
            <p className="text-xs text-amber-300/90 bg-amber-500/10 border border-amber-500/30 rounded-lg px-3 py-2">
              Mientras un enlace esté vigente, la evidencia queda retenida aunque
              venza su ciclo de purga — la URL entregada nunca queda rota.
            </p>
            {pkgLinks?.length > 0 ? (
              <div className="space-y-1.5 max-h-56 overflow-y-auto">
                {pkgLinks.map((l) => (
                  <div key={l.delivery_id} className="flex items-center gap-2 text-xs border border-white/10 rounded-lg px-2.5 py-2">
                    <span className="text-gray-400 w-24 shrink-0">ev {l.event_id} · {l.kind}</span>
                    <button
                      onClick={() => { navigator.clipboard.writeText(`${apiBase}${l.url}`); toast.success('Enlace copiado') }}
                      className="text-accent-400 hover:underline font-mono truncate flex-1 text-left"
                      title="Copiar enlace"
                    >
                      {l.url}
                    </button>
                    <a
                      href={waLink(l.url)}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="shrink-0 p-1.5 rounded-md bg-green-500/15 text-green-400 hover:bg-green-500/25 transition"
                      title="Enviar por WhatsApp"
                    >
                      <MessageCircle className="w-3.5 h-3.5" />
                    </a>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-gray-500 flex items-center gap-2">
                <Share2 className="w-4 h-4" /> Genera el paquete en el paso anterior o usa los enlaces ya emitidos en la ficha.
              </p>
            )}
            <button
              onClick={onClose}
              className="w-full py-2.5 rounded-xl bg-green-600/80 hover:bg-green-600 text-white text-sm font-medium flex items-center justify-center gap-2"
            >
              <CheckCircle className="w-4 h-4" /> Listo — gestionar entregas en la ficha
            </button>
          </div>
        )}
      </div>
    </div>
  )
}
