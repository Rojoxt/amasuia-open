import { useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Shield, MapPin, HardDrive, Key, Copy, MailCheck,
  ArrowRight, ArrowLeft, CheckCircle2, Camera,
} from 'lucide-react'
import toast from 'react-hot-toast'
import { vigilanciaAPI, API_BASE_URL } from '../services/api'
import { authErrorMessage } from '../lib/authErrors'
import GoogleButton from '../components/GoogleButton'
import useStore from '../store/useStore'
import LocationPicker from '../components/LocationPicker'
import DistrictHint from '../components/DistrictHint'

const API_URL = API_BASE_URL

// Lazy signup: el alta de la cámara ES el registro — una sola llamada
// (POST /vigilancia/onboarding/) crea cuenta + sitio + agente. La cuenta
// queda pending_verification pero el device_key no depende del JWT:
// el edge puede quedar instalado desde antes de verificar el correo.
export default function ConectarCamara() {
  // token en store = sesión activa (p.ej. recién vuelto del OAuth de
  // Google): la cuenta ya existe — el alta usa createSite+registerAgent
  // en vez del onboarding con password.
  const token = useStore(s => s.token)
  const [step, setStep] = useState(0)
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState(null)
  const [form, setForm] = useState({
    email: '', password: '', confirm: '', phone: '',
    siteName: '', siteType: 'home', lat: '', lon: '',
  })

  const locOk = Number.isFinite(parseFloat(form.lat))
    && Number.isFinite(parseFloat(form.lon))

  const useMyLocation = () => {
    navigator.geolocation?.getCurrentPosition(
      (pos) => setForm(f => ({
        ...f,
        lat: pos.coords.latitude.toFixed(6),
        lon: pos.coords.longitude.toFixed(6),
      })),
      () => toast.error('No se pudo obtener la ubicación — marca el punto en el mapa'),
    )
  }

  const copyText = (text, msg) => {
    navigator.clipboard?.writeText(text)
    toast.success(msg || 'Copiado')
  }

  const next = () => {
    if (step === 0 && !token && form.password !== form.confirm) {
      toast.error('Las contraseñas no coinciden')
      return
    }
    if (step === 1) {
      if (!locOk) {
        toast.error('Marca la ubicación de tu sitio en el mapa')
        return
      }
      submit()
      return
    }
    setStep(s => s + 1)
  }

  const submit = async () => {
    setLoading(true)
    try {
      if (token) {
        // Sesión activa (típico: retorno del OAuth de Google) — la
        // cuenta ya existe; solo faltan sitio + agente.
        const site = await vigilanciaAPI.createSite({
          name: form.siteName,
          type: form.siteType,
          lat: parseFloat(form.lat),
          lon: parseFloat(form.lon),
        })
        const agent = await vigilanciaAPI.registerAgent(site.data.id, { kind: 'box' })
        setResult({ ...agent.data, site_id: site.data.id })
      } else {
        const { data } = await vigilanciaAPI.onboarding({
          email: form.email,
          password: form.password,
          phone: form.phone.trim() || undefined,
          site_name: form.siteName,
          site_type: form.siteType,
          lat: parseFloat(form.lat),
          lon: parseFloat(form.lon),
        })
        setResult(data)
      }
      setStep(2)
    } catch (error) {
      if (error?.response?.status === 409) {
        toast.error(
          <span>
            {authErrorMessage(error)}{' '}
            <Link to="/login" className="underline text-primary-300">
              Ir a iniciar sesión
            </Link>
          </span>,
          { duration: 8000 }
        )
      } else {
        toast.error(authErrorMessage(error, 'No se pudo completar el alta'))
      }
    } finally {
      setLoading(false)
    }
  }

  const envBlock = result
    ? `AMASUIA_API_BASE_URL=${API_URL}
AMASUIA_DEVICE_KEY=${result.device_key}
AMASUIA_INGEST_API_KEY=<entregada por soporte o precargada en el box>`
    : ''

  const inputCls = 'w-full px-4 py-3 rounded-lg bg-white/5 border border-white/10 text-white placeholder-gray-500 focus:border-primary-500 outline-none focusable transition'

  return (
    <div className="min-h-screen bg-linear-to-br from-slate-950 via-slate-900 to-slate-950 text-white">
      <div className="max-w-lg mx-auto px-4 py-10">
        <div className="text-center mb-8">
          <div className="inline-flex items-center justify-center w-16 h-16 rounded-2xl bg-linear-to-br from-primary-500 to-accent-500 mb-4 alert-glow">
            <Camera className="w-8 h-8 text-white" />
          </div>
          <h1 className="text-3xl font-bold">Conecta tu cámara</h1>
          <p className="text-gray-400 mt-2">
            Tu Dahua, Hikvision, EZVIZ u ONVIF — sin cambiar de hardware.
          </p>
        </div>

        {/* Pasos */}
        <div className="flex items-center justify-center gap-2 mb-8">
          {['Tu cuenta', 'Tu sitio', 'Tu edge'].map((label, i) => (
            <div key={label} className="flex items-center gap-2">
              <span className={`w-7 h-7 rounded-full flex items-center justify-center text-xs font-bold ${
                step > i ? 'bg-green-500 text-white'
                : step === i ? 'bg-primary-500 text-white'
                : 'bg-white/10 text-gray-400'}`}>
                {step > i ? <CheckCircle2 className="w-4 h-4" /> : i + 1}
              </span>
              <span className={`text-xs ${step >= i ? 'text-white' : 'text-gray-500'}`}>
                {label}
              </span>
              {i < 2 && <span className="w-6 h-px bg-white/20" />}
            </div>
          ))}
        </div>

        <div className="glass rounded-2xl p-6 border border-white/10">
          {step === 0 && token && (
            <div className="space-y-4">
              <p className="text-sm text-gray-300">
                Tu sesión está activa — el alta de la cámara provisiona
                tu sitio y edge con la cuenta actual.
              </p>
              <button onClick={next}
                className="w-full bg-linear-to-r from-primary-500 to-accent-500 text-white font-semibold py-3 rounded-full hover:shadow-lg hover:shadow-primary-500/40 transition flex items-center justify-center gap-2">
                Continuar <ArrowRight className="w-4 h-4" />
              </button>
            </div>
          )}
          {step === 0 && !token && (
            <div className="space-y-4">
              <p className="text-sm text-gray-300">
                Solo necesitamos tu correo y una contraseña — el alta de la
                cámara crea tu cuenta automáticamente.
              </p>
              <div>
                <label className="block text-sm text-gray-300 mb-1.5">Correo</label>
                <input type="email" required value={form.email}
                  onChange={e => setForm({ ...form, email: e.target.value })}
                  className={inputCls} placeholder="tu@correo.com" />
              </div>
              <div>
                <label className="block text-sm text-gray-300 mb-1.5">
                  Teléfono <span className="text-gray-500">(opcional — alertas WhatsApp)</span>
                </label>
                <input type="tel" value={form.phone}
                  onChange={e => setForm({ ...form, phone: e.target.value })}
                  className={inputCls} placeholder="+51999888777" />
              </div>
              <div>
                <label className="block text-sm text-gray-300 mb-1.5">Contraseña</label>
                <input type="password" required minLength={8} value={form.password}
                  onChange={e => setForm({ ...form, password: e.target.value })}
                  className={inputCls} placeholder="Mín. 8 — mayúscula, número y símbolo" />
              </div>
              <div>
                <label className="block text-sm text-gray-300 mb-1.5">Confirmar contraseña</label>
                <input type="password" required value={form.confirm}
                  onChange={e => setForm({ ...form, confirm: e.target.value })}
                  className={inputCls} placeholder="••••••••" />
              </div>
              <button onClick={next} disabled={!form.email || form.password.length < 8}
                className="w-full bg-linear-to-r from-primary-500 to-accent-500 text-white font-semibold py-3 rounded-full hover:shadow-lg hover:shadow-primary-500/40 transition disabled:opacity-50 flex items-center justify-center gap-2">
                Continuar <ArrowRight className="w-4 h-4" />
              </button>
              <p className="text-center text-sm">
                <Link to="/login" className="text-primary-400 hover:text-primary-300 transition">
                  Ya tengo cuenta — iniciar sesión
                </Link>
              </p>
              <div className="flex items-center gap-3">
                <span className="flex-1 h-px bg-white/10" />
                <span className="text-xs text-gray-500">o</span>
                <span className="flex-1 h-px bg-white/10" />
              </div>
              <GoogleButton next="/conectar-camara" />
            </div>
          )}

          {step === 1 && (
            <div className="space-y-4">
              <div>
                <label className="block text-sm text-gray-300 mb-1.5">Nombre del sitio</label>
                <input required value={form.siteName}
                  onChange={e => setForm({ ...form, siteName: e.target.value })}
                  className={inputCls} placeholder="Mi casa, Mi bodega…" />
              </div>
              <div>
                <label className="block text-sm text-gray-300 mb-1.5">Tipo</label>
                <select value={form.siteType}
                  onChange={e => setForm({ ...form, siteType: e.target.value })}
                  className={inputCls}>
                  <option value="home">Hogar</option>
                  <option value="business">Negocio</option>
                </select>
              </div>
              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="text-sm text-gray-300">Ubicación del sitio</label>
                  <button onClick={useMyLocation} type="button"
                    className="text-xs text-primary-400 hover:text-primary-300 flex items-center gap-1">
                    <MapPin className="w-3.5 h-3.5" /> Usar mi ubicación
                  </button>
                </div>
                <LocationPicker lat={form.lat} lon={form.lon}
                  onChange={(la, lo) => setForm(f => ({
                    ...f,
                    lat: la.toFixed(6),
                    lon: lo.toFixed(6),
                  }))} />
                <DistrictHint lat={form.lat} lon={form.lon} />
                <p className="text-xs text-gray-500 mt-1.5">
                  Sin ubicación tus cámaras e incidentes no aparecen en el mapa municipal.
                </p>
              </div>
              <div className="flex gap-3">
                <button onClick={() => setStep(0)}
                  className="flex items-center gap-1.5 px-4 py-3 rounded-full bg-white/5 border border-white/10 text-gray-300 hover:bg-white/10 transition">
                  <ArrowLeft className="w-4 h-4" /> Atrás
                </button>
                <button onClick={next} disabled={loading || !form.siteName || !locOk}
                  className="flex-1 bg-linear-to-r from-primary-500 to-accent-500 text-white font-semibold py-3 rounded-full hover:shadow-lg hover:shadow-primary-500/40 transition disabled:opacity-50 flex items-center justify-center gap-2">
                  {loading ? 'Creando…' : 'Crear cuenta y provisionar'}
                </button>
              </div>
            </div>
          )}

          {step === 2 && result && (
            <div className="space-y-5">
              <div className="text-center">
                <MailCheck className="w-12 h-12 text-green-400 mx-auto mb-2" />
                <h2 className="text-xl font-bold">Sitio y edge listos</h2>
                <p className="text-sm text-gray-300 mt-1">
                  {token
                    ? 'Tu edge puede quedar instalando desde ya.'
                    : <>Enviamos la verificación a <span className="text-white font-medium">{form.email}</span> — tu edge puede quedar instalando desde ya.</>}
                </p>
              </div>
              <div className="p-4 rounded-lg bg-primary-500/10 border border-primary-500/30">
                <p className="text-sm font-medium mb-2 flex items-center gap-2">
                  <Key className="w-4 h-4 text-primary-400" />
                  Clave del edge #{result.agent_id} — se muestra una sola vez
                </p>
                <code className="block text-xs bg-white/5 border border-white/10 text-gray-300 p-3 rounded break-all select-all mb-3">
                  {result.device_key}
                </code>
                <button onClick={() => copyText(envBlock, 'Config copiada')}
                  className="inline-flex items-center gap-1.5 text-xs text-primary-300 hover:text-white">
                  <Copy className="w-3.5 h-3.5" /> Copiar bloque para /etc/amasuia/agent.env
                </button>
              </div>
              <div className="text-sm text-gray-300 space-y-2">
                <p className="flex items-start gap-2">
                  <HardDrive className="w-4 h-4 text-primary-400 mt-0.5 shrink-0" />
                  Instala el agente en un equipo <em>siempre encendido</em> de la red del sitio
                  (un teléfono Android viejo con la app en modo edge, mini-PC, TV box, Raspberry Pi o dentro del XVR vía DHOP).
                </p>
                <p>
                  Al conectar, el agente descubre las cámaras de tu red y las verás
                  en <strong>Mi Cuenta</strong> listas para registrar.
                </p>
              </div>
              <div className="flex gap-3">
                <Link to={token ? '/mi-cuenta' : '/login'}
                  className="flex-1 text-center bg-linear-to-r from-primary-500 to-accent-500 text-white font-semibold py-3 rounded-full hover:shadow-lg hover:shadow-primary-500/40 transition">
                  {token ? 'Ir a Mi Cuenta' : 'Verificar correo e ingresar'}
                </Link>
              </div>
            </div>
          )}
        </div>

        <p className="text-center text-gray-500 text-sm mt-8">
          <Shield className="w-3.5 h-3.5 inline mr-1" />
          Las credenciales de tus cámaras nunca salen de tu red — viven en el edge.
        </p>
      </div>
    </div>
  )
}
