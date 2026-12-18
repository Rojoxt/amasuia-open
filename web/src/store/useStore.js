import { create } from 'zustand'

const getStoredItem = (key) => {
  if (typeof window === 'undefined') return null
  return window.localStorage.getItem(key)
}

const setStoredItem = (key, value) => {
  if (typeof window === 'undefined') return
  window.localStorage.setItem(key, value)
}

const removeStoredItem = (key) => {
  if (typeof window === 'undefined') return
  window.localStorage.removeItem(key)
}

const useStore = create((set) => ({
  // Language
  language: getStoredItem('language') || 'es',
  setLanguage: (lang) => {
    setStoredItem('language', lang)
    set({ language: lang })
  },

  // Auth — los tokens viven SOLO en memoria. El refresh token es una
  // cookie HttpOnly (`amasuia_rt`, path /public/auth) que JS no puede
  // leer; el access token se renueva vía /public/auth/refresh/ al
  // arrancar la app y tras cada 401. Nada sensible en localStorage
  // (robo por XSS).
  user: null,
  token: null,
  refreshToken: null,
  setUser: (user) => set({ user }),
  setToken: (token) => set({ token }),
  setRefreshToken: (refreshToken) => set({ refreshToken }),
  logout: () => {
    // Limpia restos de sesiones legacy que aún guarden tokens en
    // localStorage (pre-migración a cookie HttpOnly).
    removeStoredItem('token')
    removeStoredItem('refreshToken')
    set({ user: null, token: null, refreshToken: null })
  },

  // Incidents
  incidents: [],
  activeIncident: null,
  setIncidents: (incidents) => set({ incidents }),
  setActiveIncident: (incident) => set({ activeIncident: incident }),
  
  // Cameras
  cameras: [],
  setCameras: (cameras) => set({ cameras }),
  
  // Tracking Sessions
  trackingSessions: [],
  setTrackingSessions: (sessions) => set({ trackingSessions: sessions }),
  
  // Alerts
  alerts: [],
  setAlerts: (alerts) => set({ alerts }),
  
  // Map
  mapCenter: [-12.046373, -77.042754], // Lima default
  mapZoom: 13,
  setMapCenter: (center) => set({ mapCenter: center }),
  setMapZoom: (zoom) => set({ mapZoom: zoom }),
  
  // Filters
  filters: {
    severity: [],
    type: [],
    status: [],
  },
  setFilters: (filters) => set({ filters }),
  
  // Real-time WebSocket
  wsConnected: false,
  setWsConnected: (connected) => set({ wsConnected: connected }),
}))

export default useStore
