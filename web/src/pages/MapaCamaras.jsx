import { useEffect, useMemo, useState, useCallback, useRef } from 'react'
import { MapContainer, TileLayer, Marker, Polygon, useMap, useMapEvents } from 'react-leaflet'
import L from 'leaflet'
import { useSearchParams } from 'react-router-dom'
import IntranetNavbar from '../components/IntranetNavbar'
import { vigilanciaAPI } from '../services/api'
import {
  getMapStyle,
  setMapStyle,
  SATELLITE_TILE_URL,
  SATELLITE_ATTRIBUTION,
  GOOGLE_TILE_URL,
  GOOGLE_ATTRIBUTION,
} from '../lib/mapStyle'
import {
  GoogleMapControls,
  MapBadge,
  MapModeToggle,
} from '../components/map/GoogleChrome'

// Spec GEO-IA B2/B3: captura de orientación de cámaras sobre mapa
// satelital. A escala de cuadra el GPS del teléfono (±5-15m) es
// comparable a la distancia entre cámaras — la posición se ajusta
// arrastrando el pin sobre la imagen aérea, no con el GPS.

delete L.Icon.Default.prototype._getIconUrl
L.Icon.Default.mergeOptions({
  iconRetinaUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-icon-2x.png',
  iconUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-icon.png',
  shadowUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-shadow.png',
})

const LIMA = [-12.046373, -77.042754]

// mismas aproximaciones planas que el backend (_offset_m en tracking.py)
function offsetM(lat, lon, bearingDeg, distM) {
  const rad = (bearingDeg * Math.PI) / 180
  const dlat = (distM * Math.cos(rad)) / 111320
  const dlon = (distM * Math.sin(rad)) / (111320 * Math.cos((lat * Math.PI) / 180))
  return [lat + dlat, lon + dlon]
}

function bearingDeg(fromLat, fromLon, toLat, toLon) {
  const dlat = (toLat - fromLat) * 111320
  const dlon = (toLon - fromLon) * 111320 * Math.cos((fromLat * Math.PI) / 180)
  const deg = (Math.atan2(dlon, dlat) * 180) / Math.PI
  return (deg + 360) % 360
}

// polígono del cono de visión: centro + arco azimuth±fov/2 a coverage_m
function wedgePoints(lat, lon, azimuth, fov, coverage) {
  const pts = [[lat, lon]]
  const start = azimuth - fov / 2
  const steps = Math.max(4, Math.round(fov / 6))
  for (let i = 0; i <= steps; i++) {
    const a = start + (fov * i) / steps
    pts.push(offsetM(lat, lon, a, coverage))
  }
  pts.push([lat, lon])
  return pts
}

function RecenterOn({ position }) {
  const map = useMap()
  // position llega como array nuevo en cada render — comparar por
  // valor, si no cualquier re-render (toggle satélite/mapa, sliders)
  // dispara setView y la vista salta a la cámara.
  const last = useRef(null)
  useEffect(() => {
    if (!position) {
      last.current = null
      return
    }
    const [lat, lon] = position
    if (last.current && last.current[0] === lat && last.current[1] === lon) return
    last.current = [lat, lon]
    map.setView(position, Math.max(map.getZoom(), 18))
  }, [position, map])
  return null
}

// Click en el mapa reposiciona el pin mientras hay una cámara en
// edición — el gesto natural tras seleccionarla en la lista (issue
// #206.1: ubicación y cono se editan en el mismo lugar).
function ClickToPlace({ enabled, onPlace }) {
  useMapEvents({
    click(e) {
      if (enabled) onPlace(e.latlng.lat, e.latlng.lng)
    },
  })
  return null
}

const DEFAULTS = { azimuth_deg: 0, fov_deg: 90, coverage_m: 30, altitude_m: null }

export default function MapaCamaras() {
  const [searchParams] = useSearchParams()
  const [cameras, setCameras] = useState([])
  const [selectedId, setSelectedId] = useState(null)
  const [draft, setDraft] = useState(null) // {lat, lon, azimuth_deg, fov_deg, coverage_m, altitude_m}
  const [saving, setSaving] = useState(false)
  const [msg, setMsg] = useState(null)
  const [error, setError] = useState(null)
  const [mapMode, setMapModeState] = useState(() => getMapStyle('camaras'))
  const handleMapMode = (m) => {
    setMapStyle('camaras', m)
    setMapModeState(m)
  }
  const satellite = mapMode === 'satelite'

  useEffect(() => {
    vigilanciaAPI
      .getMyCameras()
      .then((r) => {
        const list = Array.isArray(r.data) ? r.data : r.data?.cameras || []
        setCameras(list)
        // Deep-link desde la tarjeta de /mi-cuenta («Editar en mapa»):
        // /mapa-camaras?cam=<id> abre la edición directa (issue #206).
        const camId = Number(searchParams.get('cam'))
        if (camId) {
          const target = list.find((c) => c.id === camId)
          if (target) selectCamRef.current(target)
        }
      })
      .catch(() => setError('No se pudieron cargar las cámaras'))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const located = useMemo(
    () => cameras.filter((c) => c.location?.coordinates),
    [cameras]
  )
  const selected = cameras.find((c) => c.id === selectedId)

  const selectCam = useCallback(
    (cam) => {
      setSelectedId(cam.id)
      setMsg(null)
      if (cam.location?.coordinates) {
        const [lon, lat] = cam.location.coordinates
        setDraft({
          lat,
          lon,
          azimuth_deg: cam.azimuth_deg ?? DEFAULTS.azimuth_deg,
          fov_deg: cam.fov_deg ?? DEFAULTS.fov_deg,
          coverage_m: cam.coverage_m ?? DEFAULTS.coverage_m,
          altitude_m: cam.altitude_m ?? null,
        })
      } else {
        const anchor = cameras.find((x) => x.location?.coordinates)
        const [alat, alon] = anchor
          ? [anchor.location.coordinates[1], anchor.location.coordinates[0]]
          : LIMA
        setDraft({
          lat: alat,
          lon: alon,
          azimuth_deg: cam.azimuth_deg ?? DEFAULTS.azimuth_deg,
          fov_deg: cam.fov_deg ?? DEFAULTS.fov_deg,
          coverage_m: cam.coverage_m ?? DEFAULTS.coverage_m,
          altitude_m: cam.altitude_m ?? null,
          unlocated: true,
        })
      }
    },
    [cameras]
  )
  const selectCamRef = useRef(selectCam)
  selectCamRef.current = selectCam

  const save = async () => {
    if (!selected || !draft) return
    setSaving(true)
    setMsg(null)
    try {
      await vigilanciaAPI.updateCamera(selected.id, {
        latitude: draft.lat,
        longitude: draft.lon,
        azimuth_deg: draft.azimuth_deg,
        fov_deg: draft.fov_deg,
        coverage_m: draft.coverage_m,
        altitude_m: draft.altitude_m,
      })
      setCameras((cs) =>
        cs.map((c) =>
          c.id === selected.id
            ? {
                ...c,
                location: { type: 'Point', coordinates: [draft.lon, draft.lat] },
                azimuth_deg: draft.azimuth_deg,
                fov_deg: draft.fov_deg,
                coverage_m: draft.coverage_m,
                altitude_m: draft.altitude_m,
              }
            : c
        )
      )
      setMsg('Ubicación y orientación guardadas')
    } catch {
      setMsg('Error al guardar — intenta de nuevo')
    } finally {
      setSaving(false)
    }
  }

  const center = useMemo(() => {
    if (located.length) {
      const [lon, lat] = located[0].location.coordinates
      return [lat, lon]
    }
    return LIMA
  }, [located])

  const sinGeo = cameras.filter((c) => !c.location?.coordinates)
  const sinAzimut = located.filter((c) => c.azimuth_deg == null)

  return (
    <div className="min-h-screen bg-gray-950 text-white pt-24 pb-8 px-4">
      <IntranetNavbar />
      <div className="max-w-7xl mx-auto">
        <h1 className="text-2xl font-bold mb-1">Mapa de cámaras</h1>
        <p className="text-sm text-gray-400 mb-4">
          Arrastra el pin a la posición exacta (el modo Satélite muestra la imagen
          aérea) y orienta el cono de visión con el control de dirección. El azimut
          alimenta el seguimiento de sospechosos entre cámaras vecinas.
        </p>
        <div className="flex gap-4 flex-col lg:flex-row">
          {/* lista */}
          <div className="lg:w-72 shrink-0 bg-gray-900 rounded-xl border border-white/10 p-3 max-h-[70vh] overflow-y-auto">
            <div className="text-xs text-gray-400 mb-2">
              {cameras.length} cámaras · {sinAzimut.length} sin orientación
              {sinGeo.length > 0 && ` · ${sinGeo.length} sin posición`}
            </div>
            {cameras.map((c) => (
              <button
                key={c.id}
                onClick={() => selectCam(c)}
                className={`w-full text-left px-2 py-1.5 rounded mb-1 text-sm truncate ${
                  c.id === selectedId
                    ? 'bg-accent-600/40 border border-accent-400/50'
                    : 'hover:bg-white/5 border border-transparent'
                }`}
              >
                <span className="mr-1.5 inline-block w-2 h-2 rounded-full"
                  style={{ background: c.azimuth_deg != null ? '#22c55e' : '#eab308' }}
                />
                {c.name}
                {c.zone_hint && <span className="text-gray-500 text-xs ml-1">{c.zone_hint}</span>}
              </button>
            ))}
            {!cameras.length && !error && <div className="text-gray-500 text-sm">Cargando…</div>}
            {error && <div className="text-red-400 text-sm">{error}</div>}
          </div>

          {/* mapa */}
          <div className="relative z-0 h-[70dvh] min-w-0 lg:flex-1 rounded-xl overflow-hidden border border-white/10">
            <MapContainer center={center} zoom={17} className="h-full w-full" scrollWheelZoom zoomControl={false}>
              <TileLayer
                attribution={satellite ? SATELLITE_ATTRIBUTION : GOOGLE_ATTRIBUTION}
                url={satellite ? SATELLITE_TILE_URL : GOOGLE_TILE_URL}
                maxZoom={satellite ? 20 : 19}
              />
              <MapModeToggle
                value={mapMode}
                onChange={handleMapMode}
                options={[
                  { value: 'satelite', label: 'Satélite' },
                  { value: 'mapa', label: 'Mapa' },
                ]}
              />
              {!satellite && <MapBadge>{cameras.length} cámaras en mapa</MapBadge>}
              <GoogleMapControls
                fitPoints={located.map((c) => [
                  c.location.coordinates[1],
                  c.location.coordinates[0],
                ])}
              />
              {draft && <RecenterOn position={[draft.lat, draft.lon]} />}
              <ClickToPlace
                enabled={Boolean(selectedId && draft)}
                onPlace={(la, lo) => setDraft((d) => d && ({ ...d, lat: la, lon: lo, unlocated: false }))}
              />
              {(selected && !selected.location?.coordinates && draft
                ? [...located, selected]
                : located
              ).map((c) => {
                const isSel = c.id === selectedId
                if (!c.location?.coordinates && !(isSel && draft)) return null
                const [lon, lat] = c.location?.coordinates || [draft.lon, draft.lat]
                const pos = isSel && draft ? [draft.lat, draft.lon] : [lat, lon]
                const az = isSel && draft ? draft.azimuth_deg : c.azimuth_deg
                const fov = isSel && draft ? draft.fov_deg : c.fov_deg ?? DEFAULTS.fov_deg
                const cov = isSel && draft ? draft.coverage_m : c.coverage_m ?? DEFAULTS.coverage_m
                return (
                  <span key={c.id}>
                    {az != null && (
                      <Polygon
                        positions={wedgePoints(pos[0], pos[1], az, fov, cov)}
                        pathOptions={{
                          color: isSel ? '#f97316' : '#22c55e',
                          fillOpacity: isSel ? 0.25 : 0.12,
                          weight: isSel ? 2 : 1,
                        }}
                      />
                    )}
                    <Marker
                      position={pos}
                      draggable={isSel}
                      eventHandlers={{
                        click: () => !isSel && selectCam(c),
                        dragend: (e) => {
                          if (!isSel) return
                          const ll = e.target.getLatLng()
                          setDraft((d) => ({ ...d, lat: ll.lat, lon: ll.lng }))
                        },
                      }}
                    />
                    {isSel && draft && (
                      <Marker
                        position={offsetM(draft.lat, draft.lon, draft.azimuth_deg, draft.coverage_m * 0.7)}
                        draggable
                        icon={L.divIcon({
                          className: '',
                          html: '<div style="width:18px;height:18px;border-radius:50%;background:#f97316;border:3px solid white;cursor:grab"></div>',
                          iconSize: [18, 18],
                          iconAnchor: [9, 9],
                        })}
                        eventHandlers={{
                          drag: (e) => {
                            const ll = e.target.getLatLng()
                            const b = bearingDeg(draft.lat, draft.lon, ll.lat, ll.lng)
                            setDraft((d) => ({ ...d, azimuth_deg: Math.round(b * 10) / 10 }))
                          },
                        }}
                      />
                    )}
                  </span>
                )
              })}
            </MapContainer>
          </div>

          {/* panel de control */}
          {selected && draft && (
            <div className="lg:w-72 shrink-0 bg-gray-900 rounded-xl border border-white/10 p-4">
              <h2 className="font-semibold text-sm mb-3 truncate">{selected.name}</h2>
              <label className="block text-xs text-gray-400 mb-1">
                Azimut: {Math.round(draft.azimuth_deg)}° (0=N, 90=E)
              </label>
              <input
                type="range" min="0" max="359" step="1"
                value={Math.round(draft.azimuth_deg)}
                onChange={(e) => setDraft((d) => ({ ...d, azimuth_deg: +e.target.value }))}
                className="w-full mb-3"
              />
              <label className="block text-xs text-gray-400 mb-1">
                Apertura (FOV): {Math.round(draft.fov_deg)}°
              </label>
              <input
                type="range" min="10" max="180" step="5"
                value={draft.fov_deg}
                onChange={(e) => setDraft((d) => ({ ...d, fov_deg: +e.target.value }))}
                className="w-full mb-3"
              />
              <label className="block text-xs text-gray-400 mb-1">
                Alcance: {Math.round(draft.coverage_m)} m
              </label>
              <input
                type="range" min="5" max="120" step="5"
                value={draft.coverage_m}
                onChange={(e) => setDraft((d) => ({ ...d, coverage_m: +e.target.value }))}
                className="w-full mb-3"
              />
              <label className="block text-xs text-gray-400 mb-1">Altura del montaje (m, opcional)</label>
              <input
                type="number" min="0" max="200" step="0.5"
                value={draft.altitude_m ?? ''}
                onChange={(e) =>
                  setDraft((d) => ({ ...d, altitude_m: e.target.value === '' ? null : +e.target.value }))
                }
                className="w-full mb-4 bg-gray-800 border border-white/10 rounded px-2 py-1 text-sm"
              />
              <button
                onClick={save}
                disabled={saving}
                className="w-full bg-accent-600 hover:bg-accent-500 disabled:opacity-50 rounded-lg py-2 text-sm font-semibold"
              >
                {saving ? 'Guardando…' : 'Guardar ubicación y orientación'}
              </button>
              {msg && <div className="text-xs mt-2 text-gray-300">{msg}</div>}
              {draft.unlocated && (
                <p className="text-[11px] text-amber-400/90 mt-3">
                  Esta cámara no tenía posición — arrastra el pin o haz clic en el mapa
                  donde está instalada y guarda.
                </p>
              )}
              <p className="text-[11px] text-gray-500 mt-3">
                Tip: el punto azul sobre el arco gira el azimut arrastrándolo; el pin grande
                mueve la posición de la cámara (o haz clic directo en el mapa).
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
