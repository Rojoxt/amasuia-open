import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertTriangle, X, Download } from 'lucide-react'
import toast from 'react-hot-toast'

import { vigilanciaAPI } from '../../services/api'
import { downloadKeyBackup, peekPubkey } from '../../lib/e2e'
import { assessFragility } from '../../lib/emergencyKit'

const KIT_FLAG = 'amasuia_e2e_kit_downloaded'
const DISMISS_FLAG = 'amasuia_e2e_fragility_dismissed'

/** Aviso de fragilidad de la llave E2E (spec E2E-MULTIDISPOSITIVO):
 * una sola vez, discreto, solo cuando la llave que cifra la evidencia
 * existe únicamente en este navegador — sin kit de emergencia
 * confirmado ni segundo dispositivo autorizado. La acción de un clic
 * está en el propio aviso; descartar lo silencia para siempre en este
 * navegador (el usuario ya fue informado — insistir enseña a ignorar). */
export default function FragilityNotice({ site }) {
  const [fragile, setFragile] = useState(false)

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        if (!site?.evidence_pubkey) return
        if (localStorage.getItem(DISMISS_FLAG)) return
        const pub = await peekPubkey() // no interactivo — nunca abre modal
        const keyMatches = pub === null ? null : pub === site.evidence_pubkey
        // Segundo dispositivo: los manifiestos firmados (piloto) listan
        // equipos autorizados distintos de este navegador. Best-effort —
        // si el sitio no es piloto o la llamada falla, cuenta como cero.
        let otherDevices = 0
        try {
          const { data: policy } = await vigilanciaAPI.getEvidencePolicy(site.id)
          if (policy?.payload) {
            const { devices } = JSON.parse(atob(policy.payload))
            otherDevices = (devices || []).filter((d) => d.pubkey !== pub).length
          }
        } catch { /* no piloto o sin red — no acusa fragilidad extra */ }
        const r = assessFragility({
          siteHasE2E: true,
          keyMatches,
          kitDownloaded: Boolean(localStorage.getItem(KIT_FLAG)),
          otherDevices,
        })
        if (!cancelled) setFragile(r.fragile)
      } catch { /* ante la duda no se muestra — un aviso falso enseña a ignorar */ }
    })()
    return () => { cancelled = true }
  }, [site?.id, site?.evidence_pubkey])

  if (!fragile) return null

  const dismiss = () => {
    try { localStorage.setItem(DISMISS_FLAG, '1') } catch { /* modo privado */ }
    setFragile(false)
  }

  const saveKit = async () => {
    await downloadKeyBackup() // marca KIT_FLAG al completarse
    if (localStorage.getItem(KIT_FLAG)) {
      toast.success('Kit descargado — guárdalo fuera de este navegador')
      setFragile(false)
    }
  }

  return (
    <div className="rounded-2xl border border-amber-500/20 bg-amber-500/5 px-4 py-3 flex items-start gap-3">
      <AlertTriangle className="w-4 h-4 text-amber-300 mt-0.5 shrink-0" />
      <div className="min-w-0 flex-1">
        <p className="text-xs text-amber-200">
          Tu llave de evidencia solo existe en este navegador. Si pierdes
          todos tus equipos a la vez, la evidencia cifrada será irrecuperable.
        </p>
        <div className="mt-2 flex items-center gap-3 flex-wrap">
          <button type="button" onClick={saveKit}
            className="inline-flex items-center gap-1 text-[11px] text-amber-200 hover:text-white transition">
            <Download className="w-3 h-3" /> Guardar kit de emergencia
          </button>
          <Link to="/configuracion"
            className="text-[11px] text-primary-300 hover:text-white transition">
            Vincular otro equipo
          </Link>
        </div>
      </div>
      <button type="button" onClick={dismiss} aria-label="Descartar aviso"
        className="text-gray-500 hover:text-white transition shrink-0">
        <X className="w-4 h-4" />
      </button>
    </div>
  )
}
