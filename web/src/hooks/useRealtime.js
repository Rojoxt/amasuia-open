import { useEffect, useRef } from 'react'
import useStore from '../store/useStore'
import { refreshSession } from '../services/api'
import { decodeJwt } from '../lib/jwt'

// amasuia-api realtime: WS /vigilancia/realtime/ — el JWT viaja como
// subprotocolo `bearer.<token>` (no en query string → no queda en access logs)
// Reenvía cada incidente publicado en el canal Redis `amasuia:incidents`
const API_BASE_URL = import.meta.env.VITE_AMASUIA_API_URL || 'http://localhost:8110'
const WS_URL = API_BASE_URL.replace(/^http/, 'ws') + '/vigilancia/realtime/'

const RECONNECT_MS = 5000

/**
 * Conecta al realtime de amasuia-api. `onIncident(payload)` se llama por
 * cada incidente publicado. Reconecta automáticamente.
 */
export function useRealtime(onIncident) {
  const { token, setWsConnected } = useStore()
  const callbackRef = useRef(onIncident)
  callbackRef.current = onIncident

  useEffect(() => {
    if (!token) return

    let ws = null
    let reconnectTimer = null
  let refreshFails = 0
    let cancelled = false

    const connect = () => {
      if (cancelled) return
      ws = new WebSocket(WS_URL, `bearer.${token}`)

      ws.onopen = () => setWsConnected(true)

      ws.onmessage = (event) => {
        try {
          callbackRef.current?.(JSON.parse(event.data))
        } catch {
          // payload no-JSON: ignorar
        }
      }

      ws.onclose = () => {
        setWsConnected(false)
        if (cancelled) return
        // Si el JWT está expirado el reconnect usaría un token muerto
        // en loop — refresca primero; el store actualiza `token` y el
        // efecto se re-ejecuta con la conexión nueva.
        const claims = decodeJwt(token)
        const expired = claims?.exp && claims.exp * 1000 < Date.now()
        if (expired) {
          // Backoff: si el refresh falla repetidamente (token revocado
          // pero no expirado por claims) no reintentar en loop — 3
          // fallos seguidos y se cierra sesión (auditoría 2026-12-01).
          refreshFails += 1
          if (refreshFails > 3) {
            if (!cancelled) useStore.getState().logout()
            return
          }
          refreshSession().then((ok) => {
            if (ok) refreshFails = 0
            else if (!cancelled) useStore.getState().logout()
          })
          return
        }
        reconnectTimer = setTimeout(connect, RECONNECT_MS)
      }

      ws.onerror = () => ws.close()
    }

    connect()

    return () => {
      cancelled = true
      clearTimeout(reconnectTimer)
      setWsConnected(false)
      ws?.close()
    }
  }, [token, setWsConnected])
}
