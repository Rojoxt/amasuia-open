import { lazy, Suspense, useEffect } from 'react'
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom'
import { Toaster } from 'react-hot-toast'
import Navbar from './components/Navbar'
import ScrollManager from './components/ScrollManager'
import Hero from './components/Hero'
import Features from './components/Features'
import HowItWorks from './components/HowItWorks'
import SecurityFeatures from './components/SecurityFeatures'
import OpenSource from './components/OpenSource'
import Footer from './components/Footer'
import useStore from './store/useStore'
import ErrorBoundary from './components/ErrorBoundary'
import E2EUnlockModal from './components/E2EUnlockModal'
import { useTranslations } from './lib/translations'
import { bootstrapSession } from './services/api'
import { isStaffToken } from './lib/jwt'
import { roleRedirect } from './lib/dashboard'
import { CitizenPortal } from './lib/portalContext'

// Code-splitting por ruta: la landing queda eager (first paint), el
// resto de páginas se descarga bajo demanda — el index dejaba ~583 kB
// porque Dashboard/IncidentDetail (Leaflet) viajaban en el bundle
// inicial aunque el visitante nunca entrara a la intranet.
const TermsAndConditions = lazy(() => import('./pages/TermsAndConditions'))
const PrivacyPolicy = lazy(() => import('./pages/PrivacyPolicy'))
const CookiePolicy = lazy(() => import('./pages/CookiePolicy'))
const LegalDisclaimer = lazy(() => import('./pages/LegalDisclaimer'))
const About = lazy(() => import('./pages/About'))

const Login = lazy(() => import('./pages/Login'))
const Dashboard = lazy(() => import('./pages/Dashboard'))
const IncidentDetail = lazy(() => import('./pages/IncidentDetail'))
// Modo extorsión: deshabilitado temporalmente — se retoma más adelante
// const ExtortionMode = lazy(() => import('./pages/ExtortionMode'))
const MiCuenta = lazy(() => import('./pages/MiCuenta'))
const MisIncidencias = lazy(() => import('./pages/MisIncidencias'))
const IncidenteDetalle = lazy(() => import('./pages/IncidenteDetalle'))
const Alertas = lazy(() => import('./pages/Alertas'))
const EnVivo = lazy(() => import('./pages/EnVivo'))
const MapaCamaras = lazy(() => import('./pages/MapaCamaras'))
const MiEvidencia = lazy(() => import('./pages/MiEvidencia'))
const RedVecinal = lazy(() => import('./pages/RedVecinal'))
const UsoRed = lazy(() => import('./pages/UsoRed'))
const Soporte = lazy(() => import('./pages/Soporte'))
const Compatibilidad = lazy(() => import('./pages/Compatibilidad'))
const Registro = lazy(() => import('./pages/Registro'))
const ConectarCamara = lazy(() => import('./pages/ConectarCamara'))
const Recuperar = lazy(() => import('./pages/Recuperar'))
const OAuthCallback = lazy(() => import('./pages/OAuthCallback'))
const VerificarEmail = lazy(() => import('./pages/VerificarEmail'))
const Perfil = lazy(() => import('./pages/Perfil'))
const Configuracion = lazy(() => import('./pages/Configuracion'))
const Admin = lazy(() => import('./pages/Admin'))
const Municipal = lazy(() => import('./pages/Municipal'))
const Verificacion = lazy(() => import('./pages/Verificacion'))
const Flota = lazy(() => import('./pages/Flota'))
const Auditoria = lazy(() => import('./pages/Auditoria'))
const Verificaciones = lazy(() => import('./pages/Verificaciones'))
const Lanzamiento = lazy(() => import('./pages/Lanzamiento'))
const Cronograma = lazy(() => import('./pages/Cronograma'))
const CasosDeUso = lazy(() => import('./pages/CasosDeUso'))
const Instaladores = lazy(() => import('./pages/Instaladores'))
const ApiDocs = lazy(() => import('./pages/ApiDocs'))
const Developers = lazy(() => import('./pages/Developers'))
const Descargar = lazy(() => import('./pages/Descargar'))
const NotFound = lazy(() => import('./pages/NotFound'))
const AssistantWidget = lazy(() => import('./components/assistant/AssistantWidget'))

// Landing solo para visitantes: un usuario con sesión que cae en /
// va directo a su intranet (mi-cuenta ciudadano / panel staff) — la
// portada de marketing con 9 secciones era lo que veía Jimmy logueado
// y "no se entiende nada". El token aparece tras bootstrapSession():
// en cuanto hidrata, el Navigate dispara solo.
function LandingOrIntranet({ children }) {
  const token = useStore((st) => st.token)
  if (token) {
    const staff = isStaffToken(token)
    return <Navigate to={staff ? '/dashboard' : '/mi-cuenta'} replace />
  }
  return children
}

function RoleRoute({ role, children }) {
  const token = useStore((st) => st.token)
  const redirect = roleRedirect(token, role)
  if (redirect) return <Navigate to={redirect} replace />
  return <CitizenPortal.Provider value={role === 'citizen'}>{children}</CitizenPortal.Provider>
}

// Fallback mínimo en dark para no flashear blanco entre rutas.
const PageFallback = (
  <div className="min-h-screen bg-slate-950 flex items-center justify-center">
    <div className="w-8 h-8 border-4 border-primary-500 border-t-transparent rounded-full animate-spin" />
  </div>
)

function App() {
  const { language, setLanguage } = useStore()
  const translations = useTranslations(language)

  // Hidratación de sesión: el access token vive solo en memoria, así
  // que al recargar se canjea uno nuevo desde la cookie HttpOnly
  // `amasuia_rt`. Sin sesión válida queda deslogueado en silencio.
  useEffect(() => {
    bootstrapSession()
  }, [])

  return (
    <Router>
      <ScrollManager />
      <Toaster
        position="top-right"
        containerStyle={{ top: 'calc(var(--public-nav-height, 0px) + 1rem)' }}
        toastOptions={{
          style: {
            background: 'var(--color-surface)',
            color: '#fff',
            border: '1px solid rgb(255 255 255 / 12%)',
            overflowWrap: 'anywhere',
          },
        }}
      />
      <Suspense fallback={PageFallback}>
      <ErrorBoundary>
      <Routes>
        {/* Landing Page */}
        <Route path="/" element={
          <LandingOrIntranet>
          <div className="relative">
            <Navbar language={language} onLanguageChange={setLanguage} />
            <Hero language={language} translations={translations} />
            <Features language={language} translations={translations} />
            <HowItWorks language={language} translations={translations} />
            <SecurityFeatures language={language} translations={translations} />
            <OpenSource language={language} translations={translations} />
            <Footer language={language} translations={translations} />
          </div>
          </LandingOrIntranet>
        } />

        {/* Landing Pages */}
        <Route path="/about" element={<About />} />
        <Route path="/terms" element={<TermsAndConditions />} />
        <Route path="/privacity" element={<Navigate to="/privacy-policy" replace />} />
        <Route path="/privacy-policy" element={<PrivacyPolicy />} />
        <Route path="/cookies" element={<CookiePolicy />} />
        <Route path="/legal" element={<LegalDisclaimer />} />
        <Route path="/lanzamiento" element={<Lanzamiento />} />
        <Route path="/cronograma" element={<Cronograma />} />
        <Route path="/casos-de-uso" element={<CasosDeUso />} />
        <Route path="/api-docs" element={<ApiDocs />} />
        <Route path="/developers" element={<Developers />} />
        <Route path="/descargar" element={<Descargar />} />
        <Route path="/download" element={<Navigate to="/descargar" replace />} />

        {/* Dashboard Pages */}
        <Route path="/login" element={<Login />} />
        <Route path="/registro" element={<Registro />} />
        <Route path="/conectar-camara" element={<ConectarCamara />} />
        <Route path="/recuperar" element={<Recuperar />} />
        <Route path="/oauth/callback" element={<OAuthCallback />} />
        <Route path="/verificar" element={<VerificarEmail />} />
        <Route path="/dashboard" element={<RoleRoute role="staff"><Dashboard /></RoleRoute>} />
        <Route path="/incidents/:id" element={<RoleRoute role="staff"><IncidentDetail /></RoleRoute>} />
        {/* <Route path="/extortion-mode" element={<ExtortionMode />} /> — deshabilitado temporalmente */}
        <Route path="/mi-cuenta" element={<RoleRoute role="citizen"><MiCuenta /></RoleRoute>} />
        <Route path="/micuenta" element={<Navigate to="/mi-cuenta" replace />} />
        <Route path="/perfil" element={<Perfil />} />
        <Route path="/configuracion" element={<Configuracion />} />
        <Route path="/admin" element={<RoleRoute role="staff"><Admin /></RoleRoute>} />
        <Route path="/municipal" element={<RoleRoute role="staff"><Municipal /></RoleRoute>} />
        <Route path="/verificacion" element={<RoleRoute role="staff"><Verificacion /></RoleRoute>} />
        <Route path="/flota" element={<RoleRoute role="staff"><Flota /></RoleRoute>} />
        <Route path="/auditoria" element={<RoleRoute role="staff"><Auditoria /></RoleRoute>} />
        <Route path="/verificaciones" element={<RoleRoute role="staff"><Verificaciones /></RoleRoute>} />
        <Route path="/mis-incidencias" element={<RoleRoute role="citizen"><MisIncidencias /></RoleRoute>} />
        <Route path="/mis-incidencias/:id" element={<RoleRoute role="citizen"><IncidenteDetalle /></RoleRoute>} />
        <Route path="/alertas" element={<RoleRoute role="citizen"><Alertas /></RoleRoute>} />
        <Route path="/en-vivo" element={<RoleRoute role="citizen"><EnVivo /></RoleRoute>} />
        <Route path="/mapa-camaras" element={<RoleRoute role="citizen"><MapaCamaras /></RoleRoute>} />
        <Route path="/mi-evidencia" element={<RoleRoute role="citizen"><MiEvidencia /></RoleRoute>} />
        <Route path="/red-vecinal" element={<RoleRoute role="citizen"><RedVecinal /></RoleRoute>} />
        <Route path="/uso-red" element={<RoleRoute role="citizen"><UsoRed /></RoleRoute>} />
        <Route path="/soporte" element={<Soporte />} />
        <Route path="/compatibilidad" element={<Compatibilidad />} />
        <Route path="/instaladores" element={<Instaladores />} />
        <Route path="/asistente" element={<Navigate to="/soporte" replace />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
      <AssistantWidget />
      <E2EUnlockModal />
      </ErrorBoundary>
      </Suspense>
    </Router>
  )
}

export default App
