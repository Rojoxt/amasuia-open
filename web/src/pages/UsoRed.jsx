import IntranetNavbar from '../components/IntranetNavbar'
import { useMiCuenta } from '../hooks/useMiCuenta'
import PortalLogin from '../components/micuenta/PortalLogin'
import UsagePanel from '../components/micuenta/UsagePanel'

// /uso-red — consumo medido por cámara (eventos/bytes del edge).
// Se movió fuera de /mi-cuenta: con decenas de cámaras la lista
// completa saturaba la página principal del portal.
export default function UsoRed() {
  const m = useMiCuenta()

  if (!m.token) {
    return <PortalLogin loginForm={m.loginForm} setLoginForm={m.setLoginForm}
      loading={m.loading} onSubmit={m.handleLogin} />
  }

  return (
    <div className="min-h-screen bg-linear-to-br from-slate-950 via-slate-900 to-slate-950 text-white">
      <IntranetNavbar />
      <div className="max-w-3xl mx-auto px-4 pt-32 pb-20">
        <UsagePanel usage={m.usage} />
        {!m.usage.some(u => u.events_total > 0 || u.bytes_total > 0) && (
          <p className="text-sm text-gray-500 text-center mt-10">
            Aún no hay consumo medido — el edge empieza a reportar cuando procesa eventos.
          </p>
        )}
      </div>
    </div>
  )
}
