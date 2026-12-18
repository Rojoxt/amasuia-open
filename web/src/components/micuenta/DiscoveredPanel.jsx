import { useState } from 'react'
import { Radar, Camera, ChevronDown, ChevronUp, Webcam, Server } from 'lucide-react'

// Cámaras detectadas en la LAN por el edge (discovery). El edge marca
// `configured` según cameras.yaml — es la única fuente fiable de
// "ya registrada"; las credenciales nunca suben.
//
// Qué es cada dispositivo: el escaneo solo ve IP/puertos/marca, pero
// un grabador (XVR/NVR) se delata porque varias cámaras registradas
// cuelgan de la misma IP (una por canal). Con esa inferencia el
// ciudadano entiende qué es cada equipo sin leer números ni siglas.

const BRAND_LABEL = {
  generic_rtsp: 'RTSP genérica',
  onvif: 'ONVIF genérica',
}

function brandLabel(brand) {
  if (!brand) return 'desconocida'
  return BRAND_LABEL[brand] || brand.charAt(0).toUpperCase() + brand.slice(1)
}

// Cámaras registradas que cuelgan de esta IP — por zone_hint (el
// registro masivo guarda ahí la IP del dispositivo) o, en registros
// antiguos, por el nombre auto-generado que la lleva impresa.
function camerasOnIp(cameras, ip) {
  if (!ip) return []
  return (cameras || []).filter(c =>
    (c.zone_hint && c.zone_hint.includes(ip))
    || (c.name && c.name.includes(ip)))
}

function deviceLabel(cameras, d) {
  const mine = camerasOnIp(cameras, d.ip)
  if (mine.length > 1) {
    return {
      icon: Server,
      kind: 'Grabador XVR/NVR',
      detail: `${mine.length} canales registrados`,
    }
  }
  if (mine.length === 1) {
    return { icon: Webcam, kind: 'Cámara IP o grabador', detail: '1 canal registrado' }
  }
  return {
    icon: Webcam,
    kind: d.onvif ? 'Cámara IP / grabador ONVIF' : 'Cámara IP / grabador',
    detail: null,
  }
}

export default function DiscoveredPanel({ agents, site, cameras, registeringBulk, onRegisterAll, onPrefill }) {
  const [expanded, setExpanded] = useState(false)
  if (agents.length === 0) return null
  const discovered = agents.flatMap(a =>
    (a.caps?.discovered || []).map(d => ({ ...d, agent_id: a.id })))
  const pendientes = discovered.filter(d => !d.configured)

  // Todo registrado → la lista es ruido: queda un resumen compacto
  // expandible por curiosidad, no una pared de IPs.
  if (discovered.length > 0 && pendientes.length === 0 && !expanded) {
    return (
      <button type="button" onClick={() => setExpanded(true)}
        className="w-full glass rounded-2xl px-5 py-4 border border-white/10 flex items-center justify-between hover:border-primary-500/40 transition group">
        <span className="flex items-center gap-2.5 text-sm text-gray-300">
          <Radar className="w-4.5 h-4.5 text-primary-400" />
          {discovered.length} dispositivos detectados en tu red — todos registrados
        </span>
        <ChevronDown className="w-4 h-4 text-gray-500 group-hover:text-white transition" />
      </button>
    )
  }

  return (
    <div className="glass rounded-2xl p-6 border border-primary-500/30">
      <div className="flex items-center justify-between mb-1 flex-wrap gap-3">
        <h2 className="text-xl font-semibold flex items-center gap-2">
          <Radar className="w-5 h-5 text-primary-400" />
          Detectadas en tu red{discovered.length > 0 && ` (${discovered.length})`}
        </h2>
        <span className="flex items-center gap-2">
          {pendientes.length > 1 && site && (
            <button
              onClick={() => onRegisterAll(pendientes)}
              disabled={registeringBulk}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-linear-to-r from-primary-500 to-accent-500 text-sm font-medium disabled:opacity-50">
              <Camera className="w-4 h-4" />
              {registeringBulk ? 'Registrando…' : `Registrar las ${pendientes.length}`}
            </button>
          )}
          {pendientes.length === 0 && discovered.length > 0 && (
            <button type="button" onClick={() => setExpanded(false)}
              className="text-xs text-gray-500 hover:text-white flex items-center gap-1 px-2 py-1 rounded-lg transition">
              <ChevronUp className="w-3.5 h-3.5" /> Colapsar
            </button>
          )}
        </span>
      </div>
      {discovered.length === 0 ? (
        <p className="text-sm text-gray-400">
          Tu edge aún no reporta dispositivos — el escaneo de la red
          corre periódicamente; aparecerán aquí cuando los encuentre.
        </p>
      ) : (
        <>
          <p className="text-sm text-gray-400 mb-4">
            {pendientes.length > 0
              ? <>Tu edge encontró estos dispositivos. Regístralos y agrega sus credenciales al <code className="text-xs">cameras.yaml</code> del edge.</>
              : 'Todos los dispositivos detectados ya están registrados.'}
          </p>
          <div className="grid sm:grid-cols-2 gap-2">
            {discovered.map((d, i) => {
              const label = deviceLabel(cameras, d)
              const Icon = label.icon
              return (
              <div key={d.ip + i} className="flex items-center justify-between gap-2 rounded-lg p-3 bg-white/5 border border-white/10">
                <div className="flex items-start gap-2.5 min-w-0">
                  <Icon className="w-4.5 h-4.5 text-primary-400 shrink-0 mt-0.5" />
                  <div className="min-w-0">
                    <p className="font-medium text-sm truncate">
                      {label.kind}
                      <span className="ml-2 text-xs font-normal text-gray-400">{d.ip}</span>
                    </p>
                    <p className="text-xs text-gray-500 truncate">
                      {brandLabel(d.brand)}{d.model ? ` · ${d.model}` : ''}
                      {label.detail ? ` · ${label.detail}` : ''}
                    </p>
                  </div>
                </div>
                {d.configured ? (
                  <span className="text-xs text-green-300 border border-green-500/30 px-3 py-1.5 rounded-full shrink-0">
                    Registrada
                  </span>
                ) : (
                  <button
                    onClick={() => onPrefill(d)}
                    className="text-sm text-primary-400 hover:bg-white/10 px-3 py-1.5 rounded-lg transition shrink-0">
                    Registrar
                  </button>
                )}
              </div>
              )
            })}
          </div>
        </>
      )}
    </div>
  )
}
