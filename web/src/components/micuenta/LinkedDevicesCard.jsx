import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Smartphone, ShieldCheck, ShieldAlert } from 'lucide-react'

import { vigilanciaAPI } from '../../services/api'
import { parsePolicyDevices } from '../../lib/evidencePolicy'

/** Tarjeta compacta de equipos vinculados (spec E2E-MULTIDISPOSITIVO):
 * cuántos equipos pueden leer la evidencia del sitio y acceso directo
 * a la ceremonia de vinculación en /configuracion. Sin ella, una
 * cuenta nueva no descubre que puede (y debe) vincular su celular —
 * la ceremonia completa vive en /configuracion desde #131. */
export default function LinkedDevicesCard({ site }) {
  const [deviceCount, setDeviceCount] = useState(null)

  useEffect(() => {
    if (!site?.id || !site?.evidence_pubkey) return undefined
    const controller = new AbortController()
    vigilanciaAPI.getEvidencePolicy(site.id, { signal: controller.signal })
      .then(({ data: policy }) => {
        if (!controller.signal.aborted) {
          setDeviceCount(parsePolicyDevices(policy?.payload).length)
        }
      })
      .catch(() => { /* sitio no piloto o sin red — la tarjeta igual orienta */ })
    return () => controller.abort()
  }, [site?.id, site?.evidence_pubkey])

  if (!site) return null
  const enabled = Boolean(site.evidence_pubkey)

  return (
    <div className="glass rounded-2xl p-5 border border-white/10">
      <div className="flex items-center gap-3 mb-2">
        {enabled
          ? <ShieldCheck className="w-5 h-5 text-green-400 shrink-0" />
          : <ShieldAlert className="w-5 h-5 text-amber-400 shrink-0" />}
        <h3 className="font-medium">Equipos vinculados</h3>
      </div>
      {enabled ? (
        <p className="text-sm text-gray-400 mb-3">
          {deviceCount === null
            ? 'Tu evidencia se cifra de extremo a extremo.'
            : deviceCount === 1
              ? 'Solo 1 equipo puede leer tu evidencia — vincula tu celular como respaldo.'
              : `${deviceCount} equipos pueden leer tu evidencia.`}
        </p>
      ) : (
        <p className="text-sm text-gray-400 mb-3">
          Activa el cifrado extremo a extremo y vincula tu celular — la
          evidencia solo la lees tú, ni siquiera nosotros.
        </p>
      )}
      <Link to="/configuracion"
        className="inline-flex items-center gap-2 text-sm text-primary-400 hover:text-primary-300 transition">
        <Smartphone className="w-4 h-4" />
        {enabled ? 'Vincular celular' : 'Activar y vincular'}
      </Link>
    </div>
  )
}
