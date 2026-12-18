import IntranetNavbar from '../components/IntranetNavbar'
import { useMiCuenta } from '../hooks/useMiCuenta'
import PortalLogin from '../components/micuenta/PortalLogin'
import CommunitySearchPanel from '../components/micuenta/CommunitySearchPanel'

// /red-vecinal — búsqueda histórica en la red vecinal: crear
// solicitudes, ver resultados y colaboraciones. La bandeja de
// consentimiento (aprobar/rechazar) vive en el sidebar de /mi-cuenta.
export default function RedVecinal() {
  const m = useMiCuenta()

  if (!m.token) {
    return <PortalLogin loginForm={m.loginForm} setLoginForm={m.setLoginForm}
      loading={m.loading} onSubmit={m.handleLogin} />
  }

  return (
    <div className="min-h-screen bg-linear-to-br from-slate-950 via-slate-900 to-slate-950 text-white">
      <IntranetNavbar />
      <div className="max-w-3xl mx-auto px-4 pt-32 pb-20">
        <CommunitySearchPanel
          site={m.site}
          myRequests={m.myRequests}
          helped={m.helpedRequests}
          onCreateSearch={m.handleCreateRetroSearch} />
      </div>
    </div>
  )
}
