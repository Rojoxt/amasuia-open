import { useEffect, useState } from 'react'
import { Shield, CheckCircle2, AlertCircle, Zap, Wifi } from 'lucide-react'
import Navbar from '../components/Navbar'
import Footer from '../components/Footer'
import { vigilanciaAPI } from '../services/api'
import { tierFor } from '../lib/compatAdvice'

// Recomendación de hardware según el path de integración de la marca.
// Espeja la escalera de tiers del spec (edge/zero-edge/config-only).
const TIER_ADVICE = {
  native: { icon: Zap, title: 'Integración completa — quizá sin hardware extra',
    text: 'Soporte nativo de eventos. Si tu cámara/grabador soporta HTTP POST, hace push directo sin nada más. Un XVR/NVR compatible puede correr el agente dentro (DHOP/HEOP). Sin grabador, cualquier PC/Pi encendida en tu red sirve.' },
  generic: { icon: Wifi, title: 'Un dispositivo que ya tengas',
    text: 'Necesitas algo siempre encendido en tu red corriendo el agente: un teléfono Android viejo enchufado (app AmasuIA en modo edge, costo cero), una PC vieja, laptop, TV box o Raspberry Pi.' },
}

const adviceFor = (entry) => TIER_ADVICE[tierFor(entry)]

export default function Compatibilidad() {
  const [matrix, setMatrix] = useState(null)
  const [brand, setBrand] = useState('')
  const [result, setResult] = useState(null)

  useEffect(() => {
    vigilanciaAPI.getCompat().then(r => setMatrix(r.data)).catch(() => setMatrix(null))
  }, [])

  useEffect(() => {
    if (!brand) { setResult(null); return }
    vigilanciaAPI.getCompat(brand).then(r => setResult(r.data)).catch(() => setResult(null))
  }, [brand])

  const brands = Object.keys(matrix?.brands || {}).sort()
  const advice = result?.supported ? adviceFor(result.entry) : null

  return (
    <div className="min-h-screen bg-linear-to-br from-canvas via-surface to-canvas text-white">
      <Navbar />
      <div className="max-w-2xl mx-auto px-4 pt-32 pb-20 space-y-6">
        <h1 className="text-3xl font-bold flex items-center gap-3">
          <Shield className="w-8 h-8 text-primary-400" /> ¿Tu cámara es compatible?
        </h1>

        <div className="glass rounded-2xl p-6 border border-white/10">
          <label className="block text-sm font-medium text-gray-300 mb-2">Marca de tu cámara o grabador</label>
          <select value={brand} onChange={e => setBrand(e.target.value)}
            className="w-full px-4 py-3 rounded-lg bg-white/5 border border-white/10 text-white focus:border-primary-500 outline-none focusable">
            <option value="" className="bg-surface">Selecciona…</option>
            {brands.map(b => <option key={b} value={b} className="bg-surface">{b}</option>)}
          </select>

          {result && (
            <div className="mt-5 space-y-4">
              <div className={`flex items-start gap-3 p-4 rounded-lg border ${
                result.supported
                  ? 'bg-green-500/10 border-green-500/30'
                  : 'bg-yellow-500/10 border-yellow-500/30'}`}>
                {result.supported
                  ? <CheckCircle2 className="w-6 h-6 text-green-400 shrink-0" />
                  : <AlertCircle className="w-6 h-6 text-yellow-400 shrink-0" />}
                <div>
                  <p className={`font-medium ${result.supported ? 'text-green-300' : 'text-yellow-300'}`}>
                    {result.supported
                      ? `Soportada — se conecta vía ${result.adapter || 'ONVIF/RTSP genérico'}`
                      : 'No está en la matriz — se intentará ONVIF/RTSP genérico'}
                  </p>
                  {result.entry?.notes && (
                    <p className="text-sm text-gray-400 mt-1">{result.entry.notes}</p>
                  )}
                </div>
              </div>

              {advice && (
                <div className="flex items-start gap-3 p-4 rounded-lg bg-white/5 border border-white/10">
                  <advice.icon className="w-6 h-6 text-primary-400 shrink-0" />
                  <div>
                    <p className="font-medium text-white">{advice.title}</p>
                    <p className="text-sm text-gray-400 mt-1">{advice.text}</p>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        {matrix && (
          <div className="glass rounded-2xl p-6 border border-white/10">
            <p className="text-sm text-gray-400">
              Matriz v{matrix.version} — {matrix.totals?.brands ?? brands.length} marcas evaluadas.
              ¿La tuya no aparece? El agente intenta ONVIF y RTSP genérico como fallback.
            </p>
          </div>
        )}

        <div className="text-center">
          <a href="/mi-cuenta"
            className="inline-block bg-linear-to-r from-primary-500 to-accent-500 text-white font-semibold py-3 px-8 rounded-full hover:shadow-lg hover:shadow-primary-500/40 transition-all">
            Registrar mi cámara →
          </a>
        </div>
      </div>
      <Footer />
    </div>
  )
}
