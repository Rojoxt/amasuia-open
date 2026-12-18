import axios from 'axios'
import useStore from '../store/useStore'

// amasuia-api (microservicio FastAPI, ver services/amasuia-api)
// Dev: http://localhost:8110 — Prod: VITE_AMASUIA_API_URL
const API_BASE_URL = import.meta.env.VITE_AMASUIA_API_URL || 'http://localhost:8110'

export { API_BASE_URL }

// identity-service (Tectopia SSO) — el OAuth social vive ahí; el
// browser navega directo (debe salir a Google de todos modos).
// El redirect_uri se valida server-side contra ALLOWED_REDIRECT_ORIGINS.
const IDENTITY_URL = import.meta.env.VITE_IDENTITY_URL || 'https://auth.tectopia.lat'

export function oauthLoginUrl(provider, next = '/mi-cuenta') {
  const redirect = `${window.location.origin}/oauth/callback?next=${encodeURIComponent(next)}`
  const q = new URLSearchParams({ redirect_uri: redirect, redirect: 'true' })
  return `${IDENTITY_URL}/api/v1/auth/${provider}/login?${q}`
}

const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
  // Las cookies de sesión (amasuia_rt HttpOnly) viajan solas — sin
  // esto el navegador las omite en requests cross-origin.
  withCredentials: true,
})

// Gate de sesión: los requests no-auth esperan a que bootstrapSession
// resuelva — sin esto, un componente que monta antes del refresh
// disparaba un request sin Authorization → 401 → refresh duplicado.
// Los endpoints /public/auth/ no esperan (son los que resuelven la
// sesión). Timeout de seguridad: si el bootstrap se cuelga, los
// requests salen igual a los 10s.
let _resolveSessionReady
const sessionReadyPromise = new Promise((r) => { _resolveSessionReady = r })
export const waitForSession = () => sessionReadyPromise
let _sessionReady = false
function markSessionReady() {
  if (_sessionReady) return
  _sessionReady = true
  _resolveSessionReady()
}
const SESSION_READY_TIMEOUT_MS = 10_000

// Request interceptor para agregar token (JWT identity-service).
// El access token vive solo en memoria (Zustand) — nunca en
// localStorage, que cualquier XSS puede leer.
api.interceptors.request.use(
  async (config) => {
    const isAuthEndpoint = config.url?.includes('/public/auth/')
    if (!isAuthEndpoint && !_sessionReady) {
      await Promise.race([
        sessionReadyPromise,
        new Promise((r) => setTimeout(r, SESSION_READY_TIMEOUT_MS)),
      ])
    }
    const token = useStore.getState().token
    if (token) {
      config.headers.Authorization = `Bearer ${token}`
    }
    return config
  },
  (error) => Promise.reject(error)
)

// Lock cross-tab para refresh: identity rota el refresh token (RTR)
// — si dos pestañas refrescan a la vez con la misma cookie, la segunda
// llega con el token ya rotado y la familia puede revocarse. La llave
// es solo un timestamp no sensible en localStorage.
const REFRESH_LOCK_KEY = 'amasuia_refresh_lock'
const REFRESH_LOCK_TTL_MS = 15_000

async function withRefreshLock(fn) {
  const tryLock = () => {
    try {
      const raw = localStorage.getItem(REFRESH_LOCK_KEY)
      const age = raw ? Date.now() - parseInt(raw, 10) : Infinity
      if (age < REFRESH_LOCK_TTL_MS) return false
      localStorage.setItem(REFRESH_LOCK_KEY, String(Date.now()))
      return true
    } catch {
      return true // storage bloqueado → single-tab fallback
    }
  }
  let locked = tryLock()
  if (!locked) {
    // Otra pestaña está refrescando — espera a que termine y reintenta
    // adquirir: su respuesta ya rotó la cookie del jar, así que el
    // refresh propio sale con el token fresco (RTR sin conflicto).
    await new Promise((r) => setTimeout(r, 900))
    locked = tryLock()
  }
  try {
    return await fn()
  } finally {
    if (locked) {
      try {
        localStorage.removeItem(REFRESH_LOCK_KEY)
      } catch { /* noop */ }
    }
  }
}

// Refresh silencioso compartido: lo usa el interceptor (401),
// useRealtime (WS cerrado con JWT expirado) y el bootstrap de sesión
// al arrancar la app. El refresh token viaja en la cookie HttpOnly —
// el body va vacío y `X-Auth-Mode: cookie` le dice al API que no
// devuelva refresh_token en la respuesta. Devuelve el access_token
// nuevo o null si no hay sesión válida.
let refreshPromise = null
export async function refreshSession() {
  try {
    refreshPromise =
      refreshPromise ||
      withRefreshLock(() =>
        api.post('/public/auth/refresh/', {}, {
          headers: { 'X-Auth-Mode': 'cookie' },
        })
      )
    const { data } = await refreshPromise
    refreshPromise = null
    if (!data?.access_token) return null
    useStore.getState().setToken(data.access_token)
    return data.access_token
  } catch {
    refreshPromise = null
    return null
  }
}

// Hidratación de sesión al arrancar: si la cookie `amasuia_rt` sigue
// viva, canjea un access token nuevo y el usuario permanece logueado
// tras recargar. Sin cookie/sesión expirada devuelve null en silencio
// (la UI muestra estado deslogueado — no es un error).
export async function bootstrapSession() {
  const { token } = useStore.getState()
  if (token) {
    markSessionReady()
    return token
  }
  try {
    return await refreshSession()
  } finally {
    markSessionReady()
  }
}

// Response interceptor: 401 → intenta refresh una vez (RTR en identity
// rota el par) → reintenta la petición original; si falla, logout local.
api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config
    const isAuthEndpoint = original?.url?.includes('/public/auth/')
    if (error.response?.status === 401 && !isAuthEndpoint && !original._retried) {
      original._retried = true
      const newToken = await refreshSession()
      if (newToken) {
        original.headers.Authorization = `Bearer ${newToken}`
        return api(original)
      }
      // logout() do store limpa estado React + storage — antes só
      // saía do localStorage e o store ficava com token stale.
      useStore.getState().logout()
      window.location.href = '/login'
    }
    return Promise.reject(error)
  }
)

// API Endpoints — dominio vigilancia de amasuia-api
export const vigilanciaAPI = {
  // Incidents
  getActiveIncidents: (params) => api.get('/vigilancia/incidents/active/', { params }),
  getIncidentFacets: () => api.get('/vigilancia/incidents/facets/'),
  getIncident: (id) => api.get(`/vigilancia/incidents/${id}/`),
  getIncidentTracking: (id) => api.get(`/vigilancia/incidents/${id}/tracking/`),
  resolveIncident: (id, data) => api.post(`/vigilancia/incidents/${id}/resolve/`, data),
  deleteIncident: (id) => api.delete(`/vigilancia/incidents/${id}/`),
  createGrants: (id, data) => api.post(`/vigilancia/incidents/${id}/grants/`, data),

  // Cameras
  // staff-scoped: el dashboard es de operadores (el endpoint /cameras/
  // ciudadano filtra por owner y devolvería vacío para staff)
  getCameras: (params) => api.get('/vigilancia/staff/cameras/', { params }),
  updateCamera: (id, data) => api.patch(`/vigilancia/cameras/${id}/`, data),
  // Re-pin de la clave Ed25519 de evidencia (owner-only): autoriza
  // UNA rotación en el próximo heartbeat — flujo de recuperación cuando
  // la reinstalación del edge regeneró la llave (firmas inválidas).
  repinEvidenceKey: (agentId) =>
    api.post(`/vigilancia/agents/${agentId}/evidence-key/repin/`),
  // Live-frame staff (T43): blob porque <img> no envía Authorization;
  // el header X-Frame-Age-S indica frescura del frame
  getLiveFrame: (id) =>
    api.get(`/vigilancia/staff/cameras/${id}/live/`, { responseType: 'blob' }),
  // Perfil editable (vecino y autoridad — mismo endpoint)
  getMyProfile: () => api.get('/vigilancia/me/profile/'),
  updateMyProfile: (data) => api.patch('/vigilancia/me/profile/', data),

  // Verificación ciudadana (T99): OTP de teléfono vía comms-gateway
  // y documento con revisión humana de plataforma.
  getMyVerifications: () => api.get('/vigilancia/me/verifications/'),
  requestPhoneVerification: (channel) =>
    api.post('/vigilancia/me/verify-phone/request/', { channel }),
  confirmPhoneVerification: (sessionId, code) =>
    api.post('/vigilancia/me/verify-phone/confirm/', { session_id: sessionId, code }),
  lookupDni: (dni) => api.get(`/vigilancia/me/dni-lookup/${dni}`),
  requestDocumentVerification: (data) =>
    api.post('/vigilancia/me/verifications/', data),

  // Referidos (R44/T105): código/link compartible + invites WhatsApp.
  getMyReferrals: () => api.get('/vigilancia/me/referrals/'),
  getMyReferralRewards: () => api.get('/vigilancia/me/referrals/rewards/'),
  createReferralInvites: (data) =>
    api.post('/vigilancia/me/referrals/invites/', data),

  // Citizen portal — sitio propio + alta de cámaras (tier edge y zero-edge)
  // Lazy signup público: cuenta + sitio + agente en una sola llamada.
  onboarding: (data) => api.post('/vigilancia/onboarding/', data),
  getMySites: () => api.get('/vigilancia/sites/'),
  createSite: (data) => api.post('/vigilancia/sites/', data),
  updateSite: (id, data) => api.patch(`/vigilancia/sites/${id}/`, data),
  getEvidencePolicy: (id, config) => api.get(`/vigilancia/sites/${id}/e2e-policy/`, config),
  publishEvidencePolicy: (id, policy) => api.put(
    `/vigilancia/sites/${id}/e2e-policy/`, policy,
  ),
  geoSuggest: () => api.get('/vigilancia/geo/suggest/'),
  getMyCameras: () => api.get('/vigilancia/cameras/'),
  // Soft-delete cuando hay evidencia firmada (la cadena de custodia
  // sobrevive); hard-delete si la cámara nunca generó eventos.
  deleteCamera: (id) => api.delete(`/vigilancia/cameras/${id}/`),
  activateCamera: (id) => api.post(`/vigilancia/cameras/${id}/activate/`),
  deactivateCamera: (id) => api.post(`/vigilancia/cameras/${id}/deactivate/`),
  listCameraRules: (id) => api.get(`/vigilancia/cameras/${id}/rules/`),
  createCameraRule: (id, data) =>
    api.post(`/vigilancia/cameras/${id}/rules/`, data),
  deleteCameraRule: (id, ruleId) =>
    api.delete(`/vigilancia/cameras/${id}/rules/${ruleId}/`),
  registerCamera: (siteId, data) =>
    api.post(`/vigilancia/cameras/?site_id=${siteId}`, data),
  registerCamerasBulk: (siteId, items) =>
    api.post(`/vigilancia/cameras/bulk/?site_id=${siteId}`, { items }),
  testConnection: (streamUrl) =>
    api.post('/vigilancia/cameras/test-connection/', null, { params: { stream_url: streamUrl } }),
  generatePushToken: (cameraId) =>
    api.post(`/vigilancia/cameras/${cameraId}/push-token/`),
  getCompat: (brand) => api.get('/vigilancia/compat/', { params: { brand } }),
  getMyAgents: () => api.get('/vigilancia/agents/my/'),
  registerAgent: (siteId, data) =>
    api.post(`/vigilancia/agents/register/?site_id=${siteId}`, data),
  agentPairing: (agentId) => api.post(`/vigilancia/agents/${agentId}/pairing/`),
  deleteAgent: (agentId) => api.delete(`/vigilancia/agents/${agentId}/`),

  // Intranet ciudadana — incidencias propias, evidencia, live, soporte
  getMyIncidents: () => api.get('/vigilancia/incidents/my/'),
  getMyIncidentDetail: (id) => api.get(`/vigilancia/incidents/my/${id}/`),
  getMyUsage: () => api.get('/vigilancia/usage/my/'),
  shareIncident: (id, ttl_s = 86400) =>
    api.post(`/vigilancia/incidents/${id}/share/`, { ttl_s }),
  reportSuspicion: (data) => api.post('/vigilancia/incidents/report/', data),
  getMyReportStanding: () => api.get('/vigilancia/me/report-standing/'),
  getMyReportAppeals: (id, signal) => api.get(`/vigilancia/me/reports/${id}/appeals/`, { signal }),
  getReportAppealEligibility: (id, signal) => api.get(`/vigilancia/me/reports/${id}/appeal-eligibility/`, { signal }),
  submitReportAppeal: (id, data, signal) => api.post(`/vigilancia/me/reports/${id}/appeals/`, data, { signal }),
  getPlatformContacts: signal => api.get('/vigilancia/contact/', { signal }),
  getReportAppealQueue: (params, signal) => api.get('/vigilancia/staff/report-appeals/', { params, signal }),
  getReportAppeals: (id, signal) => api.get(`/vigilancia/staff/incidents/${id}/report-appeals/`, { signal }),
  getReportReview: (id, signal) => api.get(`/vigilancia/staff/incidents/${id}/report-review/`, { signal }),
  saveReportReview: (id, data, signal) => api.post(`/vigilancia/staff/incidents/${id}/report-review/`, data, { signal }),
  getMyEvents: (limit = 100) =>
    api.get('/vigilancia/events/my/', { params: { limit } }),
  getMyLiveFrame: (id) =>
    api.get(`/vigilancia/cameras/${id}/live/`, { responseType: 'blob' }),
  getLiveHealth: () => api.get('/vigilancia/cameras/live-health/'),
  getEventMedia: (eventId, kind) =>
    api.get(`/vigilancia/events/${eventId}/media/${kind}/`, { responseType: 'blob' }),
  // Borrado de media por el propietario: conserva el evento firmado y
  // la cadena; el backend salta eventos con caso abierto o entrega
  // vigente a la autoridad (legal hold).
  purgeEventsMedia: (eventIds) =>
    api.post('/vigilancia/events/purge-media/', { event_ids: eventIds }),
  sendSupport: (data) => api.post('/vigilancia/support/', data),
  getMyTickets: () => api.get('/vigilancia/support/my/'),
  setMunicipalConsent: (siteId, consent) =>
    api.post(`/vigilancia/sites/${siteId}/municipal-consent/`, { consent }),

  // Alerts
  getMyAlerts: () => api.get('/vigilancia/alerts/my-alerts/'),
  acknowledgeAlert: (id) => api.post(`/vigilancia/alerts/${id}/acknowledge/`),

  // Geo — catálogo UBIGEO: reverse-geocode del punto elegido en el
  // mapa (derivación automática de distrito al crear sitios) y
  // búsqueda del catálogo para pickers del admin.
  geoReverse: (lat, lon) =>
    api.get('/vigilancia/geo/reverse/', { params: { lat, lon } }),
  geoUnits: (params) => api.get('/vigilancia/geo/units/', { params }),

  // Dashboard
  getDashboardStats: () => api.get('/vigilancia/dashboard/stats/'),
  getDashboardTrends: (hours = 24) =>
    api.get('/vigilancia/dashboard/trends/', { params: { hours } }),

  // Asignación de incidentes — el operador toma/suelta el caso
  // (assigned_to queda auditado en audit_log)
  assignIncident: (id) => api.post(`/vigilancia/incidents/${id}/assign/`),
  unassignIncident: (id) => api.delete(`/vigilancia/incidents/${id}/assign/`),

  // Admin plataforma — jurisdicciones staff, convenios municipales
  // y autoridades (antes solo gestionables por SQL).
  getScopes: (params) => api.get('/vigilancia/staff/scopes/', { params }),
  grantScope: (data) => api.post('/vigilancia/staff/scopes/', data),
  revokeScope: (id) => api.delete(`/vigilancia/staff/scopes/${id}/`),
  getAgreements: () => api.get('/vigilancia/staff/agreements/'),
  createAgreement: (data) => api.post('/vigilancia/staff/agreements/', data),
  getAuthorities: () => api.get('/vigilancia/staff/authorities/'),
  createAuthority: (data) => api.post('/vigilancia/staff/authorities/', data),
  getAuditLog: (limit = 100) =>
    api.get('/vigilancia/staff/audit-log/', { params: { limit } }),

  // Gestión de usuarios y verificaciones (T99/T100) — solo plataforma
  getVerifications: (params) =>
    api.get('/vigilancia/staff/verifications/', { params }),
  reviewVerification: (id, data) =>
    api.post(`/vigilancia/staff/verifications/${id}/review/`, data),
  extractVerification: (id) =>
    api.post(`/vigilancia/staff/verifications/${id}/extract/`),
  getUsers: (params) => api.get('/vigilancia/staff/users/', { params }),
  setUserStatus: (sub, status) =>
    api.patch(`/vigilancia/staff/users/${sub}/status/`, { status }),

  // Mi jurisdicción — distritos asignados al actor con nombre (la
  // autoridad no puede listar scopes: GET /scopes/ es solo plataforma).
  getMyScope: () => api.get('/vigilancia/staff/my-scope/'),

  // Feed municipal federado — solo distritos con convenio activo y
  // solo sitios con doble opt-in (flag + timestamp de consentimiento).
  getMunicipalFeed: (districtCode) =>
    api.get('/vigilancia/staff/municipal/feed/', { params: { district_code: districtCode } }),

  // Incidentes cercanos a un punto (mapa del operador / contexto
  // de un incidente abierto — "qué más está pasando alrededor").
  getNearbyIncidents: (lat, lon, radius = 2000) =>
    api.get('/vigilancia/incidents/nearby/', { params: { lat, lon, radius } }),

  // Trazabilidad de enlaces de evidencia emitidos — quién emitió,
  // cuántas descargas, y revocación antes del TTL (police_scope).
  getDeliveries: (incidentId) =>
    api.get('/vigilancia/staff/evidence-deliveries/', { params: { incident_id: incidentId } }),
  revokeDelivery: (deliveryId) =>
    api.post(`/vigilancia/staff/evidence-deliveries/${deliveryId}/revoke/`),

  // Flota edge — issues con sugerencia de remediación (offline,
  // cámara muda, disco lleno, load alto).
  getFleet: () => api.get('/vigilancia/staff/fleet/'),
  getUsage: () => api.get('/vigilancia/staff/usage/'),
  createLiveLink: (cameraId) => api.post(`/vigilancia/staff/cameras/${cameraId}/live-link/`),

  // Verificación de evidencia — el propietario recalcula la cadena
  // de custodia de SU evento (hash + firma Ed25519 + eslabones).
  verifyMyEvent: (id) => api.get(`/vigilancia/events/${id}/verify/`),

  // Authorities
  getNearbyAuthorities: (lat, lon) =>
    api.get('/vigilancia/authorities/nearby/', { params: { lat, lon } }),

  // Agents (edge health)
  getAgents: () => api.get('/vigilancia/staff/agents/'),

  // Tracking — motor por atributos (sin biometría): sesión por incidente,
  // matcher clase+zona+dirección, handoff federado, auto-lost por TTL.
  getActiveTracking: () => api.get('/vigilancia/tracking/active/'),
  startTracking: (id, subjectAttrs) =>
    api.post(`/vigilancia/staff/incidents/${id}/track/`, { subject_attrs: subjectAttrs }),
  markTrackingLost: (sessionId) =>
    api.post(`/vigilancia/staff/tracking/${sessionId}/lost/`),
  resolveTracking: (sessionId) =>
    api.post(`/vigilancia/staff/tracking/${sessionId}/resolve/`),

  // Evidencia staff — cadena de custodia: cada enlace es una
  // EvidenceDelivery firmada con TTL, auditada y revocable.
  issueEvidenceUrl: (eventId, kind = 'snapshot', ttl_s = 3600) =>
    api.post(`/vigilancia/staff/events/${eventId}/evidence-url/`, { kind, ttl_s }),
  getEvidencePackage: (id) =>
    api.post(`/vigilancia/staff/incidents/${id}/evidence-package/`),
  getComplaintPdf: (id) =>
    api.post(`/vigilancia/staff/incidents/${id}/complaint/`),

  // Verificación de integridad criptográfica de un evento (T33/T40) —
  // recalcula firma Ed25519, hash-chain hacia atrás y adelante
  verifyEventEvidence: (eventId) => api.get(`/vigilancia/evidence/verify/${eventId}/`),

  // Verify queue — verificación humana de eventos high/critical (R26)
  getVerifyQueue: (params) => api.get('/vigilancia/staff/verify-queue/', { params }),
  decideVerifyQueue: (id, decision, note) =>
    api.post(`/vigilancia/staff/verify-queue/${id}/decision/`, { decision, note }),

  // Instaladores (T24): portal del técnico — alta, sitios vinculados
  // y comisiones residuales por cuenta activa.
  registerInstaller: (data) => api.post('/vigilancia/installers/register/', data),
  getMyInstaller: () => api.get('/vigilancia/installers/me/'),
  getNearbyInstallers: (params) =>
    api.get('/vigilancia/installers/nearby/', { params }),
  linkInstallation: (site_id) =>
    api.post('/vigilancia/installers/installations/', { site_id }),
  getMyInstallations: () => api.get('/vigilancia/installers/me/installations/'),
  getMyCommissions: () => api.get('/vigilancia/installers/me/commissions/'),

  // Búsqueda histórica en la red vecinal (R41/R51/R52)
  listMyEvidenceRequests: () => api.get('/vigilancia/evidence-requests/'),
  createEvidenceRequest: (data) => api.post('/vigilancia/evidence-requests/', data),
  getPendingConsent: () => api.get('/vigilancia/evidence-requests/pending-consent/'),
  decideConsent: (targetId, approve) =>
    api.post(`/vigilancia/evidence-requests/${targetId}/consent/`, { approve }),
  getHelpedRequests: () => api.get('/vigilancia/evidence-requests/helped/'),
  getRequestEvidence: (requestId) =>
    api.get(`/vigilancia/evidence-requests/${requestId}/evidence/`),
  getRequestMedia: (requestId, eventId, kind) =>
    api.get(`/vigilancia/evidence-requests/${requestId}/media/${eventId}/${kind}/`, { responseType: 'blob' }),
}

// Auth — proxy de amasuia-api a identity-service (ciclo de vida completo:
// registro, verificación, reset, refresh RTR, logout con revocación real)
export const authAPI = {
  // X-Auth-Mode: cookie → el API guarda el refresh en cookie HttpOnly
  // y responde sin refresh_token en el body (la web nunca lo ve).
  login: (credentials) =>
    api.post('/public/auth/login/', credentials, {
      headers: { 'X-Auth-Mode': 'cookie' },
    }),
  registrationStatus: () => api.get('/public/auth/registration/'),
  setRegistration: (enabled) => api.patch('/public/auth/registration/', { enabled }),
  register: (data) => api.post('/public/auth/register/', data),
  verifyEmail: (token) => api.post('/public/auth/verify-email/', { token }),
  passwordReset: (email) => api.post('/public/auth/password-reset/', { email }),
  passwordResetConfirm: (token, newPassword) =>
    api.post('/public/auth/password-reset/confirm/', { token, new_password: newPassword }),
  logout: () => api.post('/public/auth/logout/'),
  passwordChange: (data) => api.post('/public/auth/password-change/', data),
  // OAuth: espejo best-effort de user_profiles(email) — el JWT no
  // trae claim email y /profile/ lo necesita. El endpoint llega con
  // el ciclo de amasuia-api; mientras no exista el 404 es tolerado
  // por el caller (el email del fragment OAuth ya está en el store).
  oauthSession: (data) => api.post('/public/auth/session/', data),
  getSessions: () => api.get('/public/auth/sessions/'),
  revokeSession: (id) => api.delete(`/public/auth/sessions/${id}`),
  getProfile: () => api.get('/public/auth/profile/'),
}

// Logout robusto: el endpoint ya no exige Bearer (limpia la cookie
// siempre), así que si axios falla —red caída, pestaña cerrándose—
// un fetch keepalive equally hace llegar el POST y borra `amasuia_rt`.
// Sin esto, un logout "exitoso" local podía dejar la cookie viva y
// el bootstrap de la próxima visita re-logueaba al usuario.
export async function logoutSession() {
  try {
    await authAPI.logout()
  } catch {
    try {
      await fetch(`${API_BASE_URL}/public/auth/logout/`, {
        method: 'POST',
        credentials: 'include',
        keepalive: true,
      })
    } catch { /* nada más que hacer — el store local se limpia igual */ }
  }
}

export default api
