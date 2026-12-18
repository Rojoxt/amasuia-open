import { Link } from 'react-router-dom'
import { Bell, Gauge, Pencil, Video } from 'lucide-react'
import IntranetNavbar from '../components/IntranetNavbar'
import { useMiCuenta } from '../hooks/useMiCuenta'
import PortalLogin from '../components/micuenta/PortalLogin'
import SetupChecklist from '../components/micuenta/SetupChecklist'
import SiteCreateForm from '../components/micuenta/SiteCreateForm'
import CameraWizard from '../components/micuenta/CameraWizard'
import CameraList from '../components/micuenta/CameraList'
import DiscoveredPanel from '../components/micuenta/DiscoveredPanel'
import EdgePanel from '../components/micuenta/EdgePanel'
import ConsentTray from '../components/micuenta/ConsentTray'
import ReferralsPanel from '../components/micuenta/ReferralsPanel'
import ReportStandingPanel from '../components/micuenta/ReportStandingPanel'
import FragilityNotice from '../components/micuenta/FragilityNotice'
import LinkedDevicesCard from '../components/micuenta/LinkedDevicesCard'
import JourneyPreview from '../components/micuenta/JourneyPreview'

// /mi-cuenta — portal ciudadano. El estado/handlers viven en
// useMiCuenta(); cada sección es un componente en components/micuenta/.
export default function MiCuenta() {
  const m = useMiCuenta()
  // Sin edge no hay discovery ni captura posible: la primera acción
  // real tras crear el sitio es conectarlo — no registrar cámaras a
  // mano. Con cero agentes el panel del edge se promueve a la columna
  // principal y el wizard manual queda plegado tras el toggle.
  const needsEdge = !!m.site && m.agents.length === 0

  if (!m.token) {
    return <PortalLogin loginForm={m.loginForm} setLoginForm={m.setLoginForm}
      loading={m.loading} onSubmit={m.handleLogin} />
  }

  return (
    <div className="min-h-screen bg-linear-to-br from-slate-950 via-slate-900 to-slate-950 text-white">
      <IntranetNavbar />
      <div className="max-w-6xl mx-auto px-4 pt-32 pb-20">
        <div className="flex items-center justify-between mb-6 gap-3">
          {/* El encabezado ES el sitio: nombre + distrito (dinámicos
              según la cuenta) con rename inline — nada de texto
              genérico «Mi red de cámaras» cuando ya hay sitio. */}
          {m.site ? (
            m.siteRename === null ? (
              <div className="flex items-center gap-2.5 min-w-0">
                <Video className="w-6 h-6 text-primary-400 shrink-0" />
                <h1 className="text-3xl font-bold truncate">{m.site.name}</h1>
                {(m.site.district_name || m.site.district_code) && (
                  <span className="text-[11px] font-normal px-2 py-0.5 rounded bg-accent-500/10 text-accent-300 shrink-0">
                    {m.site.district_name || `Distrito ${m.site.district_code}`}
                  </span>
                )}
                <button type="button" onClick={() => m.setSiteRename(m.site.name)}
                  title="Renombrar sitio"
                  className="text-gray-500 hover:text-primary-400 transition shrink-0">
                  <Pencil className="w-4 h-4" />
                </button>
              </div>
            ) : (
              <form className="flex items-center gap-2 flex-1 max-w-xl"
                onSubmit={e => { e.preventDefault(); m.saveSiteName() }}>
                <Video className="w-6 h-6 text-primary-400 shrink-0" />
                <input autoFocus value={m.siteRename} required minLength={3}
                  onChange={e => m.setSiteRename(e.target.value)}
                  onKeyDown={e => e.key === 'Escape' && m.setSiteRename(null)}
                  className="flex-1 px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-white text-sm focus:border-primary-500 outline-none focusable" />
                <button type="submit" className="text-xs px-3 py-1.5 rounded-full bg-primary-500/20 text-primary-300 hover:bg-primary-500/30 transition">
                  Guardar
                </button>
                <button type="button" onClick={() => m.setSiteRename(null)}
                  className="text-xs px-3 py-1.5 rounded-full border border-white/10 text-gray-400 hover:text-white transition">
                  Cancelar
                </button>
              </form>
            )
          ) : (
            <h1 className="text-3xl font-bold">Mi red de cámaras</h1>
          )}
          {m.site && (
            <button type="button" onClick={() => m.setShowCamForm(o => !o)}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-linear-to-r from-primary-500 to-accent-500 text-white text-sm font-semibold hover:shadow-lg hover:shadow-primary-500/40 transition shrink-0">
              {m.showCamForm || m.cameras.length === 0 ? '− Cerrar' : '+ Registrar cámara'}
            </button>
          )}
        </div>

        <div className="grid lg:grid-cols-3 gap-6 items-start mt-6">
          <div className="lg:col-span-2 space-y-6">

            {!m.site ? (
              <>
                <SiteCreateForm siteForm={m.siteForm} setSiteForm={m.setSiteForm}
                  siteLocOk={m.siteLocOk} geoSource={m.geoSource}
                  onSubmit={m.handleCreateSite} onUseMyLocation={m.useMyLocation} />
                <JourneyPreview />
              </>
            ) : (
              /* La identidad del sitio vive en el encabezado de la
                 página — el wizard solo aparece al registrar. */
              (m.showCamForm || (m.cameras.length === 0 && !needsEdge)) && (
                <CameraWizard camForm={m.camForm} setCamForm={m.setCamForm}
                  setupType={m.setupType} setSetupType={m.setSetupType}
                  compat={m.compat} connTest={m.connTest} setConnTest={m.setConnTest}
                  onRegister={m.handleRegisterCamera} onTestStream={m.testStream} />
              )
            )}

            <CameraList cameras={m.cameras} camDeploy={m.camDeploy}
              RULE_CLASSES={m.RULE_CLASSES} classesRule={m.classesRule} camRules={m.camRules}
              nameEdit={m.nameEdit} setNameEdit={m.setNameEdit}
              camBusy={m.camBusy} confirmDel={m.confirmDel} setConfirmDel={m.setConfirmDel}
              pushUrl={m.pushUrl}
              onToggleAssist={m.toggleAssist}
              onSaveCamName={m.saveCamName}
              onToggleActive={m.toggleActive} onDelete={m.deleteCamera}
              onToggleRuleClass={m.toggleRuleClass} onSetDwell={m.setDwell}
              onBulkAction={m.bulkCamAction} onPushToken={m.handlePushToken} />

            <DiscoveredPanel agents={m.agents} site={m.site} cameras={m.cameras}
              registeringBulk={m.registeringBulk}
              onRegisterAll={m.registerAllDiscovered}
              onPrefill={m.prefillFromDiscovered} />

            {needsEdge && (
              <div className="rounded-2xl border-2 border-primary-500/50 shadow-lg shadow-primary-500/10">
                <div className="px-6 pt-5 pb-1">
                  <p className="text-sm text-primary-300 font-medium">
                    Siguiente paso — conecta tu edge: es lo que permite descubrir
                    tus cámaras automáticamente y vigilarlas. Registrar cámaras a
                    mano es el camino avanzado (disponible arriba a la derecha).
                  </p>
                </div>
                <EdgePanel agents={m.agents} provisioning={m.provisioning}
                  pairing={m.pairing} setPairing={m.setPairing}
                  onProvision={m.handleProvisionEdge} onPairing={m.handlePairing}
                  onRepin={m.handleRepin} onDelete={m.handleDeleteAgent}
                  onCopy={m.copyText} />
              </div>
            )}

          </div>

          {/* Sidebar: edge, puesta en marcha vertical, consentimiento
              vecinal y accesos a las vistas dedicadas (/uso-red,
              /red-vecinal, /alertas) */}
          <div className="space-y-6">
            {m.site && !needsEdge && (
              <EdgePanel agents={m.agents} provisioning={m.provisioning}
                pairing={m.pairing} setPairing={m.setPairing}
                onProvision={m.handleProvisionEdge} onPairing={m.handlePairing}
                onRepin={m.handleRepin} onDelete={m.handleDeleteAgent}
                onCopy={m.copyText} />
            )}

            <ReportStandingPanel reportStanding={m.reportStanding} />

            <FragilityNotice site={m.site} />

            <LinkedDevicesCard site={m.site} />

            <SetupChecklist site={m.site} cameras={m.cameras} agents={m.agents}
              usage={m.usage} alerts={m.alerts} />

            <ConsentTray pendingConsent={m.pendingConsent}
              onDecideConsent={m.handleDecideConsent} />

            <Link to="/uso-red"
              className="glass rounded-2xl p-5 border border-white/10 flex items-center justify-between hover:border-primary-500/40 transition group">
              <div className="flex items-center gap-3">
                <Gauge className="w-5 h-5 text-primary-400" />
                <div>
                  <p className="font-medium">Uso de tu red</p>
                  <p className="text-xs text-gray-400">eventos y consumo por cámara</p>
                </div>
              </div>
              <span className="text-gray-500 group-hover:text-white transition">→</span>
            </Link>

            <ReferralsPanel />

            {/* Alertas → página dedicada /alertas con acknowledge */}
            {m.alerts.length > 0 && (
              <Link to="/alertas"
                className="glass rounded-2xl p-5 border border-white/10 flex items-center justify-between hover:border-primary-500/40 transition group">
                <div className="flex items-center gap-3">
                  <Bell className="w-5 h-5 text-primary-400" />
                  <div>
                    <p className="font-medium">{m.alerts.filter(a => ['sent', 'delivered'].includes(a.status)).length} alertas sin revisar</p>
                    <p className="text-xs text-gray-400">de {m.alerts.length} totales — ver historial y marcar vistas</p>
                  </div>
                </div>
                <span className="text-gray-500 group-hover:text-white transition">→</span>
              </Link>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
