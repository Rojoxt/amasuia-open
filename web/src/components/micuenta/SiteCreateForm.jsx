import { MapPin, AlertCircle } from 'lucide-react'
import DistrictHint from '../DistrictHint'

// Paso 1: crear el sitio (casa/negocio) con ubicación obligatoria.
export default function SiteCreateForm({ siteForm, setSiteForm, siteLocOk, geoSource, onSubmit, onUseMyLocation }) {
  return (
    <div className="glass rounded-2xl p-6 border border-white/10">
      <h2 className="text-xl font-semibold mb-1 flex items-center gap-2"><MapPin className="w-5 h-5 text-primary-400" /> Registra tu ubicación</h2>
      <p className="text-sm text-gray-400 mb-4">Tu casa, negocio o local — donde están las cámaras.</p>
      <form onSubmit={onSubmit} className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <input required placeholder="Nombre (ej. Mi casa)" value={siteForm.name}
          onChange={e => setSiteForm({ ...siteForm, name: e.target.value })}
          className="px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-white placeholder-gray-500 focus:border-primary-500 outline-none focusable sm:col-span-2" />
        <select value={siteForm.type} onChange={e => setSiteForm({ ...siteForm, type: e.target.value })}
          className="px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-white focus:border-primary-500 outline-none focusable">
          <option value="home" className="bg-slate-900">Hogar</option>
          <option value="business" className="bg-slate-900">Negocio</option>
          <option value="municipal" className="bg-slate-900">Municipal</option>
        </select>
        <button type="button" onClick={onUseMyLocation}
          className="px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-primary-400 hover:bg-white/10 transition">
          Usar mi ubicación GPS
        </button>
        <input placeholder="Latitud" value={siteForm.lat} onChange={e => setSiteForm({ ...siteForm, lat: e.target.value })}
          className="px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-white placeholder-gray-500 focus:border-primary-500 outline-none focusable" />
        <input placeholder="Longitud" value={siteForm.lon} onChange={e => setSiteForm({ ...siteForm, lon: e.target.value })}
          className="px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-white placeholder-gray-500 focus:border-primary-500 outline-none focusable" />
        <div className="sm:col-span-2 -mt-2">
          <DistrictHint lat={siteForm.lat} lon={siteForm.lon} />
        </div>
        {geoSource && siteForm.lat && (
          <p className="sm:col-span-2 -mt-2 text-xs text-amber-400/80 flex items-center gap-1">
            <MapPin className="w-3 h-3" /> Ubicación sugerida {geoSource} — ajústala si no coincide
          </p>
        )}
        {!siteLocOk && (
          <p className="sm:col-span-2 -mt-2 text-xs text-amber-400 flex items-center gap-1">
            <AlertCircle className="w-3 h-3" /> Se requiere una ubicación — usa el GPS,
            acepta la sugerida o escribe coordenadas. Sin ella tus cámaras e
            incidentes no aparecerán en el mapa.
          </p>
        )}
        <button type="submit" disabled={!siteLocOk}
          className="sm:col-span-2 bg-linear-to-r from-primary-500 to-accent-500 text-white font-semibold py-2.5 rounded-full hover:shadow-lg hover:shadow-primary-500/40 transition disabled:opacity-40 disabled:cursor-not-allowed disabled:hover:shadow-none">
          Crear sitio
        </button>
      </form>
    </div>
  )
}
