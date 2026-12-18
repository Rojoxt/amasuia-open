import { MapPin, MonitorDown, ScanSearch, Smartphone } from 'lucide-react'

// Hoja de ruta del onboarding — visible ANTES de crear el sitio.
// El edge se vincula DESPUÉS de registrar la ubicación (pertenece al
// sitio), pero un usuario nuevo no tenía forma de saberlo: la página
// vacía no mencionaba el edge en absoluto. Este panel responde
// «¿cómo vinculo mi edge?» antes de que el flujo exista.
const STEPS = [
  {
    icon: MapPin,
    title: 'Registra tu ubicación',
    body: 'Arriba — es el primer paso, donde están las cámaras.',
    now: true,
  },
  {
    icon: MonitorDown,
    title: 'Conecta tu edge',
    body: 'Aquí mismo aparecerá: descarga el instalador, ejecútalo en la PC de las cámaras y pega el código de vinculación.',
  },
  {
    icon: ScanSearch,
    title: 'Descubre tus cámaras',
    body: 'El edge encuentra las cámaras de tu red solo — las registras de un clic.',
  },
  {
    icon: Smartphone,
    title: 'Vincula tu celular',
    body: 'Con QR, para leer tu evidencia cifrada desde cualquier equipo.',
  },
]

export default function JourneyPreview() {
  return (
    <div className="glass rounded-2xl p-5 border border-white/10">
      <h3 className="font-medium mb-3">El camino completo</h3>
      <ol className="space-y-3">
        {STEPS.map(({ icon: Icon, title, body, now }, i) => (
          <li key={title} className="flex items-start gap-3">
            <span className={`flex items-center justify-center w-7 h-7 rounded-full shrink-0 text-xs font-bold ${
              now ? 'bg-primary-500 text-white' : 'bg-white/10 text-gray-400'}`}>
              {i + 1}
            </span>
            <div className="min-w-0">
              <p className={`text-sm font-medium flex items-center gap-1.5 ${now ? 'text-white' : 'text-gray-300'}`}>
                <Icon className="w-4 h-4 text-primary-400 shrink-0" />
                {title}
                {now && <span className="text-[10px] uppercase tracking-wide text-primary-400 font-semibold">← estás aquí</span>}
              </p>
              <p className="text-xs text-gray-500 mt-0.5">{body}</p>
            </div>
          </li>
        ))}
      </ol>
    </div>
  )
}
