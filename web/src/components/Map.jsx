import { useEffect, useState } from 'react'
import { MapContainer, TileLayer, Marker, Popup, Polyline, Circle, useMap } from 'react-leaflet'
import L from 'leaflet'

import useStore from '../store/useStore'
import { getSeverityColor, getIncidentTypeLabel, formatTime } from '../lib/utils'
import {
  OSM_TILE_URL,
  OSM_ATTRIBUTION,
  GOOGLE_TILE_URL,
  GOOGLE_ATTRIBUTION,
} from '../lib/mapStyle'
import {
  GoogleMapControls,
  MapBadge,
  MapModeToggle,
  GooglePopupCard,
} from './map/GoogleChrome'

// Fix for default markers
delete L.Icon.Default.prototype._getIconUrl
L.Icon.Default.mergeOptions({
  iconRetinaUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-icon-2x.png',
  iconUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-icon.png',
  shadowUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-shadow.png',
})

// Custom Icons
const createIncidentIcon = (severity) => {
  const colors = {
    critical: '#dc2626',
    high: '#ea580c',
    med: '#eab308',
    medium: '#eab308',
    low: '#3b82f6',
  }
  
  return L.divIcon({
    className: 'custom-marker-icon',
    html: `
      <div class="relative">
        <div class="w-8 h-8 rounded-full flex items-center justify-center ${severity === 'critical' ? 'pulse-red' : ''}" 
             style="background-color: ${colors[severity] || colors.low}; box-shadow: 0 0 20px ${colors[severity] || colors.low}80;">
          <svg class="w-5 h-5 text-white" fill="currentColor" viewBox="0 0 20 20">
            <path fill-rule="evenodd" d="M8.257 3.099c.765-1.36 2.722-1.36 3.486 0l5.58 9.92c.75 1.334-.213 2.98-1.742 2.98H4.42c-1.53 0-2.493-1.646-1.743-2.98l5.58-9.92zM11 13a1 1 0 11-2 0 1 1 0 012 0zm-1-8a1 1 0 00-1 1v3a1 1 0 002 0V6a1 1 0 00-1-1z" clip-rule="evenodd"></path>
          </svg>
        </div>
      </div>
    `,
    iconSize: [32, 32],
    iconAnchor: [16, 32],
  })
}

const cameraIcon = L.divIcon({
  className: 'custom-marker-icon',
  html: `
    <div class="w-6 h-6 rounded-full bg-accent-500 flex items-center justify-center shadow-lg">
      <svg class="w-4 h-4 text-white" fill="currentColor" viewBox="0 0 20 20">
        <path d="M2 6a2 2 0 012-2h6a2 2 0 012 2v8a2 2 0 01-2 2H4a2 2 0 01-2-2V6zM14.553 7.106A1 1 0 0014 8v4a1 1 0 00.553.894l2 1A1 1 0 0018 13V7a1 1 0 00-1.447-.894l-2 1z"></path>
      </svg>
    </div>
  `,
  iconSize: [24, 24],
  iconAnchor: [12, 12],
})

// Cámara offline (signal_lost del watchdog): gris apagado — el
// operador la ve, pero sabe que no puede tomar video de ella.
const offlineCamIcon = L.divIcon({
  className: 'custom-marker-icon',
  html: `
    <div class="w-6 h-6 rounded-full bg-gray-500 opacity-60 flex items-center justify-center shadow-lg">
      <svg class="w-4 h-4 text-white" fill="currentColor" viewBox="0 0 20 20">
        <path d="M2 6a2 2 0 012-2h6a2 2 0 012 2v8a2 2 0 01-2 2H4a2 2 0 01-2-2V6zM14.553 7.106A1 1 0 0014 8v4a1 1 0 00.553.894l2 1A1 1 0 0018 13V7a1 1 0 00-1.447-.894l-2 1z"></path>
      </svg>
    </div>
  `,
  iconSize: [24, 24],
  iconAnchor: [12, 12],
})

// Handoff de tracking: la cámara sugerida por el motor como próxima
// probable — anillo ámbar pulsante para que el operador la vigile.
const suggestedCamIcon = L.divIcon({
  className: 'custom-marker-icon',
  html: `
    <div class="relative w-7 h-7">
      <div class="absolute inset-0 rounded-full bg-amber-400/40 animate-ping"></div>
      <div class="relative w-7 h-7 rounded-full bg-amber-500 border-2 border-white flex items-center justify-center shadow-lg">
        <svg class="w-4 h-4 text-white" fill="currentColor" viewBox="0 0 20 20">
          <path d="M2 6a2 2 0 012-2h6a2 2 0 012 2v8a2 2 0 01-2 2H4a2 2 0 01-2-2V6zM14.553 7.106A1 1 0 0014 8v4a1 1 0 00.553.894l2 1A1 1 0 0018 13V7a1 1 0 00-1.447-.894l-2 1z"></path>
        </svg>
      </div>
    </div>
  `,
  iconSize: [28, 28],
  iconAnchor: [14, 14],
})

const lastSeenIcon = L.divIcon({
  className: 'custom-marker-icon',
  html: `
    <div class="w-5 h-5 rounded-full bg-orange-500 border-2 border-white shadow-lg flex items-center justify-center">
      <div class="w-1.5 h-1.5 rounded-full bg-white"></div>
    </div>
  `,
  iconSize: [20, 20],
  iconAnchor: [10, 10],
})

// Map controller component
function MapController() {
  const map = useMap()
  const { mapCenter, mapZoom } = useStore()

  useEffect(() => {
    map.setView(mapCenter, mapZoom)
  }, [mapCenter, mapZoom, map])

  return null
}

export default function Map({ onIncidentClick, mode = 'actual', onModeChange }) {
  const { incidents, cameras, trackingSessions } = useStore()
  const [activeItem, setActiveItem] = useState(null) // {type:'incident'|'camera', data}
  const googleMode = mode === 'google'

  const fitPoints = [
    ...incidents
      .filter((i) => i.location?.coordinates)
      .map((i) => [i.location.coordinates[1], i.location.coordinates[0]]),
    ...cameras
      .filter((c) => c.location?.coordinates)
      .map((c) => [c.location.coordinates[1], c.location.coordinates[0]]),
  ]

  return (
    <MapContainer
      center={[-12.046373, -77.042754]}
      zoom={13}
      className="h-full w-full"
      zoomControl={false}
    >
      <MapController />

      <TileLayer
        attribution={googleMode ? GOOGLE_ATTRIBUTION : OSM_ATTRIBUTION}
        url={googleMode ? GOOGLE_TILE_URL : OSM_TILE_URL}
        maxZoom={19}
      />

      <MapModeToggle
        value={mode}
        onChange={(m) => onModeChange && onModeChange(m)}
        options={[
          { value: 'actual', label: 'Mapa' },
          { value: 'google', label: 'Google' },
        ]}
      />
      {googleMode && (
        <>
          <MapBadge>
            {incidents.length} incidentes · {cameras.length} cámaras
          </MapBadge>
          <GoogleMapControls fitPoints={fitPoints} />
        </>
      )}

      {/* Incidents */}
      {incidents.filter((i) => i.location?.coordinates).map((incident) => (
        <Marker
          key={`incident-${incident.id}`}
          position={[incident.location.coordinates[1], incident.location.coordinates[0]]}
          icon={createIncidentIcon(incident.severity)}
          eventHandlers={{
            click: () => {
              if (googleMode) setActiveItem({ type: 'incident', data: incident })
              else if (onIncidentClick) onIncidentClick(incident)
            }
          }}
        >
          {!googleMode && <Popup>
            <div className="p-2 min-w-[200px]">
              <div className="flex items-center justify-between mb-2">
                <span className={`px-2 py-1 rounded text-xs font-medium ${getSeverityColor(incident.severity)}`}>
                  {incident.severity.toUpperCase()}
                </span>
                <span className="text-xs text-gray-500">{formatTime(incident.opened_at)}</span>
              </div>
              <h3 className="font-bold text-gray-900 mb-1">{getIncidentTypeLabel(incident.kind)}</h3>
              <p className="text-sm text-gray-600 mb-2">{incident.description || 'Sin descripción'}</p>
              <div className="text-xs text-gray-500">
                <p>Cámara: {incident.detection_camera_name || `#${incident.detection_camera}`}</p>
                <p>Confianza: {((incident.confidence_score ?? 0) * 100).toFixed(0)}%</p>
              </div>
            </div>
          </Popup>}
        </Marker>
      ))}

      {/* Cameras — las sugeridas por una sesión activa llevan anillo ámbar */}
      {(() => {
        const suggested = new Set(
          trackingSessions
            .filter(s => s.status === 'active')
            .flatMap(s => s.suggested_cams || []))
        return cameras.filter((c) => c.location?.coordinates).map((camera) => (
        <Marker
          key={`camera-${camera.id}`}
          position={[camera.location.coordinates[1], camera.location.coordinates[0]]}
          icon={suggested.has(camera.id)
            ? suggestedCamIcon
            : camera.status === 'offline' ? offlineCamIcon : cameraIcon}
          eventHandlers={{
            click: () => {
              if (googleMode) setActiveItem({ type: 'camera', data: camera })
            }
          }}
        >
          {!googleMode && <Popup>
            <div className="p-2">
              <h3 className="font-bold text-gray-900 mb-1">{camera.name}</h3>
              <div className="text-sm text-gray-600 space-y-1">
                <p>Estado: <span className={camera.status === 'active' ? 'text-green-600' : 'text-gray-500'}>
                  {camera.status}
                </span></p>
                <p>Tipo: {camera.type}</p>
                {camera.has_audio && <p className="text-accent-600">🎤 Audio habilitado</p>}
              </div>
            </div>
          </Popup>}
        </Marker>
      ))
      })()}

      {/* Tracking activo: ruta confirmada + último punto + radio alcanzable */}
      {trackingSessions.filter(s => s.status === 'active').map((session) => (
        <span key={`track-${session.id}`}>
          {session.escape_route?.coordinates && (
            <Polyline
              positions={session.escape_route.coordinates.map(c => [c[1], c[0]])}
              color="#ef4444"
              weight={4}
              opacity={0.7}
              dashArray="10, 10"
            />
          )}
          {session.last_seen?.coordinates && (
            <Marker
              position={[session.last_seen.coordinates[1], session.last_seen.coordinates[0]]}
              icon={lastSeenIcon}
            >
              <Popup>
                <div className="text-sm">
                  <p className="font-semibold">Última detección</p>
                  <p>Incidente #{session.incident_id} · sesión #{session.id}</p>
                  {session.last_seen_at && <p>{formatTime(session.last_seen_at)}</p>}
                  {session.speed_mps != null && (
                    <p>{(session.speed_mps * 3.6).toFixed(1)} km/h</p>
                  )}
                </div>
              </Popup>
            </Marker>
          )}
          {session.last_seen?.coordinates && session.reachable_radius_m > 0 && (
            <Circle
              center={[session.last_seen.coordinates[1], session.last_seen.coordinates[0]]}
              radius={session.reachable_radius_m}
              pathOptions={{ color: '#f59e0b', weight: 1.5, dashArray: '4 6', fillOpacity: 0.08 }}
            />
          )}
        </span>
      ))}

      {googleMode && activeItem && (
        <GooglePopupCard onClose={() => setActiveItem(null)}>
          {activeItem.type === 'incident' ? (
            <div className="space-y-2 pr-5">
              <div className="flex items-center gap-2">
                <span className={`px-2 py-0.5 rounded text-[11px] font-medium ${getSeverityColor(activeItem.data.severity)}`}>
                  {activeItem.data.severity.toUpperCase()}
                </span>
                <span className="text-[11px] text-gray-400">{formatTime(activeItem.data.opened_at)}</span>
              </div>
              <h3 className="text-sm font-bold text-white">{getIncidentTypeLabel(activeItem.data.kind)}</h3>
              <p className="text-xs text-gray-300">{activeItem.data.description || 'Sin descripción'}</p>
              <div className="text-[11px] text-gray-400">
                <p>Cámara: {activeItem.data.detection_camera_name || `#${activeItem.data.detection_camera}`}</p>
                <p>Confianza: {((activeItem.data.confidence_score ?? 0) * 100).toFixed(0)}%</p>
              </div>
              <button
                type="button"
                onClick={() => onIncidentClick && onIncidentClick(activeItem.data)}
                className="w-full py-1.5 px-3 rounded-lg text-xs font-semibold bg-accent-600 hover:bg-accent-500 text-white transition-colors"
              >
                Ver incidente
              </button>
            </div>
          ) : (
            <div className="space-y-1.5 pr-5">
              <h3 className="text-sm font-bold text-white">{activeItem.data.name}</h3>
              <div className="text-xs text-gray-300 space-y-1">
                <p>
                  Estado:{' '}
                  <span className={activeItem.data.status === 'active' ? 'text-emerald-400' : 'text-gray-400'}>
                    {activeItem.data.status}
                  </span>
                </p>
                <p>Tipo: {activeItem.data.type}</p>
                {activeItem.data.has_audio && <p className="text-accent-400">Audio habilitado</p>}
              </div>
            </div>
          )}
        </GooglePopupCard>
      )}
    </MapContainer>
  )
}
