import { useState } from 'react'
import { Copy, Check, ShieldCheck, ChevronDown, MonitorSmartphone, Smartphone } from 'lucide-react'
import Navbar from '../components/Navbar'
import Footer from '../components/Footer'
import { EDGE_PC_CURRENT, APK_CURRENT, EDGE_PC_HISTORY } from '../lib/edgeVersions'

// /descargar — portal profesional de binarios (piloto hogares).
// Versiones y hashes en src/lib/edgeVersions.js (fuente manual,
// se actualiza en cada release junto al publish del instalador).
const DESCARGAS = {
  apk: '/downloads/amasuia.apk',
  edgePc: '/downloads/AmasuIA-Edge-Setup.exe',
}

const pasosAndroid = [
  'Descarga e instala el APK (Android pedirá permitir "instalar apps de origen desconocido").',
  'Abre la app e inicia sesión con tu cuenta AmasuIA.',
  'Ve a Mi Cuenta → Modo Edge y escanea el QR que genera la web en Conectar cámara.',
  'La app queda como edge de tu sitio: descubre tus cámaras LAN y empieza a vigilar.',
]

const pasosPc = [
  'Descarga e instala AmasuIA-Edge-Setup.exe (no requiere administrador).',
  'En la web (Mi Cuenta / Conectar cámara) genera el código de vinculación de tu agente.',
  'Abre AmasuIA Edge: el asistente de primer arranque te pide el código — pégalo y el equipo queda vinculado.',
  'El mismo asistente descubre las cámaras de tu red y las configura; solo te pide usuario y clave si el intento automático falla.',
]

const Sha256 = ({ value }) => {
  const [copied, setCopied] = useState(false)
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(value)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch {
      // clipboard API no disponible (http) — el hash igual es visible
    }
  }
  return (
    <button
      onClick={copy}
      title="Copiar SHA-256"
      className="group flex w-full items-center gap-2 rounded-lg border border-zinc-700/60 bg-canvas/60 px-3 py-2 text-left hover:border-zinc-600 transition-colors"
    >
      {copied ? <Check className="h-3.5 w-3.5 shrink-0 text-emerald-400" /> : <Copy className="h-3.5 w-3.5 shrink-0 text-zinc-400 group-hover:text-zinc-300" />}
      <span className="truncate font-mono text-[11px] text-zinc-400">{value}</span>
      <span className="ml-auto shrink-0 text-[10px] uppercase tracking-wide text-zinc-600">{copied ? 'copiado' : 'sha-256'}</span>
    </button>
  )
}

const VersionHistory = () => {
  const [open, setOpen] = useState(false)
  return (
    <section className="mt-12 rounded-2xl border border-zinc-800 bg-surface/60">
      <button
        onClick={() => setOpen(!open)}
        className="flex w-full items-center justify-between px-6 py-4 text-left"
      >
        <div>
          <h2 className="text-lg font-semibold">Historial de versiones — Edge PC</h2>
          <p className="text-xs text-zinc-400">¿No sabes qué versión tienes? El agente la muestra en su consola al arrancar.</p>
        </div>
        <ChevronDown className={`h-5 w-5 text-zinc-400 transition-transform ${open ? 'rotate-180' : ''}`} />
      </button>
      {open && (
        <div className="border-t border-zinc-800 px-6 py-4">
          <ul className="space-y-5">
            {EDGE_PC_HISTORY.map((v, idx) => (
              <li key={v.version} className="relative pl-6">
                <span className={`absolute left-0 top-1.5 h-2.5 w-2.5 rounded-full ${idx === 0 ? 'bg-emerald-400' : 'bg-zinc-600'}`} />
                <div className="flex flex-wrap items-baseline gap-x-3">
                  <span className="font-mono font-semibold text-white">v{v.version}</span>
                  <span className="text-xs text-zinc-400">{v.date}</span>
                  {idx === 0 && (
                    <span className="rounded-full bg-emerald-500/10 border border-emerald-500/30 px-2 py-0.5 text-[10px] font-medium uppercase tracking-wide text-emerald-400">
                      actual
                    </span>
                  )}
                </div>
                <ul className="mt-1.5 list-disc space-y-1 pl-4 text-sm text-zinc-400">
                  {v.changes.map((c, i) => <li key={i}>{c}</li>)}
                </ul>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}

const Descargar = () => (
  <div className="min-h-screen bg-canvas text-zinc-100">
    <Navbar />

    <main className="max-w-5xl mx-auto px-6 pt-32 pb-20">
      <header className="max-w-2xl">
        <p className="text-xs font-medium uppercase tracking-widest text-emerald-400">Centro de descargas</p>
        <h1 className="mt-3 text-4xl font-bold md:text-5xl">Descarga AmasuIA</h1>
        <p className="mt-4 text-zinc-400">
          Convierte tu teléfono o tu PC en el edge de las cámaras de tu casa.
          La evidencia se cifra en tu equipo antes de subir — ni siquiera
          nosotros podemos verla (E2E).
        </p>
      </header>

      <div className="mt-12 grid grid-cols-1 gap-6 md:grid-cols-2">
        {/* Windows */}
        <section className="flex min-w-0 flex-col rounded-2xl border border-zinc-800 bg-surface p-4 sm:p-6">
          <div className="flex items-center gap-3">
            <span className="rounded-xl bg-accent-500/10 border border-accent-500/20 p-2.5">
              <MonitorSmartphone className="h-6 w-6 text-accent-400" />
            </span>
            <div>
              <h2 className="text-xl font-semibold">Windows (PC)</h2>
              <p className="text-sm text-zinc-400">Edge de escritorio — tu PC como vigía</p>
            </div>
          </div>
          <div className="mt-4 flex flex-wrap items-center gap-2 text-xs">
            <span className="rounded-full bg-accent-500/10 border border-accent-500/30 px-2.5 py-1 font-mono font-medium text-accent-300">
              v{EDGE_PC_CURRENT.version}
            </span>
            <span className="text-zinc-400">{EDGE_PC_CURRENT.date} · ~{EDGE_PC_CURRENT.sizeMB} MB · Windows 10+</span>
          </div>
          <a
            href={DESCARGAS.edgePc}
            className="mt-5 inline-block rounded-lg bg-accent-600 px-5 py-3 text-center font-medium hover:bg-accent-500 transition-colors"
            download
          >
            Descargar instalador
          </a>
          <div className="mt-3">
            <Sha256 value={EDGE_PC_CURRENT.sha256} />
          </div>
          <ol className="mt-5 list-decimal list-inside space-y-2 text-sm text-zinc-300">
            {pasosPc.map((p, i) => <li key={i}>{p}</li>)}
          </ol>
          <p className="mt-4 rounded-lg bg-canvas/60 border border-zinc-800 px-3 py-2 text-xs text-zinc-400">
            <strong className="text-zinc-400">¿Ya lo tienes instalado?</strong> Instala encima sin
            desinstalar — tu configuración (cameras.yaml, pairing.json) se preserva.
          </p>
        </section>

        {/* Android */}
        <section className="flex min-w-0 flex-col rounded-2xl border border-zinc-800 bg-surface p-4 sm:p-6">
          <div className="flex items-center gap-3">
            <span className="rounded-xl bg-emerald-500/10 border border-emerald-500/20 p-2.5">
              <Smartphone className="h-6 w-6 text-emerald-400" />
            </span>
            <div>
              <h2 className="text-xl font-semibold">Android</h2>
              <p className="text-sm text-zinc-400">App ciudadana + modo edge</p>
            </div>
          </div>
          <div className="mt-4 flex flex-wrap items-center gap-2 text-xs">
            <span className="rounded-full bg-emerald-500/10 border border-emerald-500/30 px-2.5 py-1 font-mono font-medium text-emerald-300">
              build {APK_CURRENT.date}
            </span>
            <span className="text-zinc-400">~{APK_CURRENT.sizeMB} MB · Android 8+</span>
          </div>
          <a
            href={DESCARGAS.apk}
            className="mt-5 inline-block rounded-lg bg-emerald-600 px-5 py-3 text-center font-medium hover:bg-emerald-500 transition-colors"
            download
          >
            Descargar APK
          </a>
          <div className="mt-3">
            <Sha256 value={APK_CURRENT.sha256} />
          </div>
          <ol className="mt-5 list-decimal list-inside space-y-2 text-sm text-zinc-300">
            {pasosAndroid.map((p, i) => <li key={i}>{p}</li>)}
          </ol>
        </section>
      </div>

      <VersionHistory />

      {/* Verificacion + requisitos */}
      <div className="mt-8 grid gap-6 md:grid-cols-2">
        <section className="rounded-2xl border border-zinc-800 bg-surface/60 p-6">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-5 w-5 text-emerald-400" />
            <h3 className="font-semibold">Verifica tu descarga</h3>
          </div>
          <p className="mt-3 text-sm text-zinc-400">
            Compara el SHA-256 del archivo descargado con el publicado arriba.
            En Windows (PowerShell o CMD):
          </p>
          <code className="mt-3 block rounded-lg bg-canvas border border-zinc-800 px-3 py-2 font-mono text-xs text-emerald-300">
            certutil -hashfile AmasuIA-Edge-Setup.exe SHA256
          </code>
          <p className="mt-3 text-xs text-zinc-400">
            Si el hash no coincide, no instales el archivo y repórtalo en Soporte.
          </p>
        </section>

        <section className="rounded-2xl border border-zinc-800 bg-surface/60 p-6">
          <h3 className="font-semibold">Requisitos</h3>
          <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm text-zinc-400">
            <li>El edge y las cámaras en la misma red local (misma WiFi/LAN).</li>
            <li>El equipo debe permanecer encendido — el edge vigila 24/7.</li>
            <li>Cámaras Dahua, Hikvision, EZVIZ u ONVIF.</li>
            <li>Conexión a internet para subir evidencia cifrada.</li>
          </ul>
          <p className="mt-4 text-xs text-zinc-400">
            ¿Problemas con la instalación? Escríbenos desde la página de Soporte.
          </p>
        </section>
      </div>
    </main>

    <Footer />
  </div>
)

export default Descargar
