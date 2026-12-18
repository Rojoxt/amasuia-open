import { useMemo } from 'react'
import { MapContainer, TileLayer, Marker, useMapEvents } from 'react-leaflet'
import L from 'leaflet'

// Fix de iconos por defecto (idempotente — Map.jsx hace lo mismo)
delete L.Icon.Default.prototype._getIconUrl
L.Icon.Default.mergeOptions({
  iconRetinaUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-icon-2x.png',
  iconUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-icon.png',
  shadowUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-shadow.png',
})

const LIMA = [-12.046373, -77.042754]

function ClickToMove({ onChange }) {
  useMapEvents({
    click: (e) => onChange(e.latlng.lat, e.latlng.lng),
  })
  return null
}

// Mini-mapa para fijar la ubicación de una cámara/sitio: arrastra el
// pin o haz clic donde esté el equipo. onChange(lat, lon) con 6 dec.
export default function LocationPicker({ lat, lon, onChange, height = 200 }) {
  const pos = useMemo(() => {
    const la = parseFloat(lat)
    const lo = parseFloat(lon)
    return Number.isFinite(la) && Number.isFinite(lo) ? [la, lo] : null
  }, [lat, lon])

  return (
    <div className="rounded-lg overflow-hidden border border-white/10" style={{ height }}>
      <MapContainer
        center={pos || LIMA}
        zoom={pos ? 17 : 12}
        className="h-full w-full"
        scrollWheelZoom
      >
        <TileLayer
          attribution='&copy; OpenStreetMap'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <ClickToMove onChange={onChange} />
        {pos && (
          <Marker
            position={pos}
            draggable
            eventHandlers={{
              dragend: (e) => {
                const ll = e.target.getLatLng()
                onChange(ll.lat, ll.lng)
              },
            }}
          />
        )}
      </MapContainer>
    </div>
  )
}
