import { MapContainer, TileLayer, Marker } from 'react-leaflet'
import L from 'leaflet'

// Mini-mapa de una ubicación compartida en el chat: thumbnail
// no interactivo centrado en el pin, con link a OSM al hacer click.
const icon = L.icon({
  iconRetinaUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-icon-2x.png',
  iconUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-icon.png',
  shadowUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-shadow.png',
  iconSize: [20, 33],
  iconAnchor: [10, 33],
})

export default function LocationMap({ lat, lon, label }) {
  if (lat == null || lon == null) return null
  const osmUrl = `https://www.openstreetmap.org/?mlat=${lat}&mlon=${lon}#map=17/${lat}/${lon}`
  return (
    <a
      href={osmUrl}
      target="_blank"
      rel="noreferrer"
      className="block relative mt-1.5 rounded-lg overflow-hidden border border-white/10 w-[220px] h-[140px] pointer-events-auto"
      title="Abrir en OpenStreetMap"
      onClick={(e) => e.stopPropagation()}
    >
      <MapContainer
        center={[lat, lon]}
        zoom={16}
        zoomControl={false}
        dragging={false}
        scrollWheelZoom={false}
        doubleClickZoom={false}
        touchZoom={false}
        keyboard={false}
        boxZoom={false}
        attributionControl={false}
        className="w-full h-full"
      >
        <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
        <Marker position={[lat, lon]} icon={icon} />
      </MapContainer>
      {label && (
        <span className="absolute bottom-0 left-0 right-0 bg-black/60 text-[10px] text-white px-1.5 py-0.5 truncate z-[500]">
          {label}
        </span>
      )}
    </a>
  )
}
