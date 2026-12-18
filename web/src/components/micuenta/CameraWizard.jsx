import { Camera, AlertCircle, CheckCircle2 } from 'lucide-react'
import { BRANDS } from '../../hooks/useMiCuenta'

// Wizard "¿qué equipo tienes?" + formulario de registro de cámara
// con compat por marca y prueba de stream. La identidad del sitio
// (nombre, distrito, rename) vive en el encabezado de /mi-cuenta —
// este panel solo aparece cuando el formulario está abierto.
export default function CameraWizard({
  camForm, setCamForm, setupType, setSetupType,
  compat, connTest, setConnTest, onRegister, onTestStream,
}) {
  return (
    <div className="glass rounded-2xl p-6 border border-white/10">
      <div className="w-full flex items-center justify-between">
        <h2 className="text-xl font-semibold flex items-center gap-2">
          <Camera className="w-5 h-5 text-primary-400" /> Registrar cámara
        </h2>
      </div>

      {/* Wizard: ¿qué equipo tienes? → cómo se conecta */}
      <div className="my-6">
        <p className="text-sm font-medium text-gray-300 mb-2">¿Qué equipo tienes?</p>
        <div className="grid grid-cols-3 gap-2">
          {[
            { id: 'xvr', label: 'XVR / NVR\n(grabador)' },
            { id: 'ip', label: 'Cámara IP\n(Dahua/Hikvision)' },
            { id: 'wifi', label: 'Cámara WiFi\n(EZVIZ, genérica)' },
          ].map(o => (
            <button key={o.id} type="button" onClick={() => setSetupType(o.id)}
              className={`p-3 rounded-lg border text-xs font-medium whitespace-pre-line transition ${
                setupType === o.id
                  ? 'border-primary-500 bg-primary-500/10 text-primary-300'
                  : 'border-white/10 text-gray-300 hover:border-white/30'
              }`}>
              {o.label}
            </button>
          ))}
        </div>
        {setupType && (
          <div className="mt-3 p-3 rounded-lg bg-white/5 border border-white/10 text-sm text-gray-300">
            <span className="font-medium text-white">Qué necesitas: </span>
            {setupType === 'xvr' && 'Nada extra — tu grabador es el edge. El agente corre dentro (DHOP/HEOP) o en cualquier PC de la casa mientras tanto.'}
            {setupType === 'ip' && 'Nada — si soporta HTTP POST, usa el botón "Push directo" tras registrarla. Sino, un agente en cualquier PC/Pi de tu red.'}
            {setupType === 'wifi' && 'Un dispositivo siempre encendido en tu WiFi corriendo el agente: un teléfono Android viejo enchufado (con la app AmasuIA en modo edge), una PC o laptop, TV box o Raspberry Pi.'}
          </div>
        )}
      </div>
      <form onSubmit={onRegister} className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <input required placeholder="Nombre (ej. Cochera)" value={camForm.name}
          onChange={e => setCamForm({ ...camForm, name: e.target.value })}
          className="px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-white placeholder-gray-500 focus:border-primary-500 outline-none focusable" />
        <select value={camForm.brand} onChange={e => setCamForm({ ...camForm, brand: e.target.value })}
          className="px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-white focus:border-primary-500 outline-none focusable">
          {BRANDS.map(b => <option key={b} value={b} className="bg-slate-900">{b}</option>)}
        </select>
        <input placeholder="Modelo (opcional)" value={camForm.model}
          onChange={e => setCamForm({ ...camForm, model: e.target.value })}
          className="px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-white placeholder-gray-500 focus:border-primary-500 outline-none focusable" />
        <div className="flex gap-2">
          <input placeholder="Stream URL (opcional)" value={camForm.stream_url}
            onChange={e => { setCamForm({ ...camForm, stream_url: e.target.value }); setConnTest(null) }}
            className="flex-1 px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-white placeholder-gray-500 focus:border-primary-500 outline-none focusable" />
          <button type="button" onClick={onTestStream} disabled={!camForm.stream_url || connTest === 'loading'}
            className="px-3 py-2 text-xs rounded-lg border border-white/10 text-accent-300 hover:bg-white/10 transition disabled:opacity-40 whitespace-nowrap">
            {connTest === 'loading' ? 'Probando…' : 'Probar'}
          </button>
        </div>
        {connTest && connTest !== 'loading' && (
          <div className={`sm:col-span-2 -mt-2 text-xs px-3 py-2 rounded-lg border ${
            connTest.reachable === true
              ? 'bg-green-500/10 border-green-500/30 text-green-300'
              : connTest.reachable === null
                ? 'bg-accent-500/10 border-accent-500/30 text-accent-300'
                : 'bg-red-500/10 border-red-500/30 text-red-300'}`}>
            {connTest.reachable === true && `✓ Puerto ${connTest.port} alcanzable en ${connTest.host}`}
            {connTest.reachable === null && `Red local — el agente la verificará al conectar (${connTest.host}:${connTest.port})`}
            {connTest.reachable === false && `✗ ${connTest.error || 'No se pudo conectar'}`}
          </div>
        )}
        <label className="flex items-center gap-2 text-sm text-gray-300">
          <input type="checkbox" checked={camForm.has_audio}
            onChange={e => setCamForm({ ...camForm, has_audio: e.target.checked })}
            className="accent-primary-500" />
          Tiene audio (micrófono)
        </label>
        {compat && (
          <div className={`sm:col-span-2 text-sm p-3 rounded-lg border ${
            compat.supported
              ? 'bg-green-500/10 border-green-500/30 text-green-300'
              : 'bg-yellow-500/10 border-yellow-500/30 text-yellow-300'}`}>
            <div className="flex items-start gap-2">
              {compat.supported ? <CheckCircle2 className="w-5 h-5 shrink-0" /> : <AlertCircle className="w-5 h-5 shrink-0" />}
              <span>{compat.supported
                ? `Marca soportada vía ${compat.adapter || 'onvif'}`
                : 'Marca no en matriz — intentará ONVIF/RTSP genérico.'}</span>
            </div>
            {compat.entry?.deployment && (
              <div className="mt-2 pl-7 space-y-1 text-gray-200">
                <p>
                  <span className="font-medium">
                    {compat.entry.deployment.edge === 'required' && 'Requiere edge: '}
                    {compat.entry.deployment.edge === 'recommended' && 'Edge recomendado: '}
                    {compat.entry.deployment.edge === 'optional' && 'Edge opcional: '}
                  </span>
                  {compat.entry.deployment.why}
                </p>
                {compat.entry.deployment.edge !== 'optional' && compat.deployment_notes?.edge_options && (
                  <p className="text-xs text-gray-400">
                    <span className="text-gray-300 font-medium">Qué necesitas:</span> {compat.deployment_notes.edge_options}
                  </p>
                )}
                {compat.entry.deployment.edge !== 'optional' && compat.deployment_notes?.why_edge_not_laptop && (
                  <p className="text-xs text-yellow-300/80">{compat.deployment_notes.why_edge_not_laptop}</p>
                )}
              </div>
            )}
          </div>
        )}
        <button type="submit" className="sm:col-span-2 bg-linear-to-r from-primary-500 to-accent-500 text-white font-semibold py-2.5 rounded-full hover:shadow-lg hover:shadow-primary-500/40 transition">
          Registrar cámara
        </button>
      </form>
    </div>
  )
}
