import { create } from 'zustand'
import { assistantApi, getDeviceId } from '../../services/assistantApi'
import useStore from '../../store/useStore'
import {
  ownerKeyForActor,
  readActiveSession,
  writeActiveSession,
} from '../../lib/chatActiveSession'

// Store del asistente unificado: sesión activa, mensajes y lista de
// chats. Persistencia ligera en LocalStorage: device_id (en
// assistantApi) + id de sesión activa — el historial real vive en
// el API. Las sesiones anónimas NO se reclaman al iniciar sesión:
// en una computadora compartida cualquiera que se logueara heredaría
// los chats de otros — lo anónimo queda en el dispositivo deslogueado
// y lo de la cuenta queda en la cuenta (reportado por usuario).

function ownerKey() {
  return ownerKeyForActor(useStore.getState().token, getDeviceId())
}

function loadActive(owner = ownerKey()) {
  try {
    return readActiveSession(localStorage, owner)
  } catch {
    return null
  }
}

function saveActive(id) {
  try {
    writeActiveSession(localStorage, ownerKey(), id)
  } catch { /* storage bloqueado */ }
}

// 404 en la colección /chat/sessions/ = chat_api aún no desplegado
// en esta API (version skew web/API) → el widget se oculta solo y
// deja de llamar; al desplegar la API reaparece en la próxima carga.
const apiMissing = (e) => e?.response?.status === 404

export const useAssistant = create((set, get) => ({
  open: false,
  actorKey: ownerKey(),
  sessionId: loadActive(),
  sessions: [],
  messages: [],
  sending: false,
  error: null,
  replyTo: null,
  unavailable: false,

  setOpen: (open) => set({ open }),
  setReplyTo: (msg) => set({ replyTo: msg }),

  syncActor: () => {
    const owner = ownerKey()
    if (get().actorKey === owner) return false
    set({
      actorKey: owner,
      sessionId: loadActive(owner),
      sessions: [],
      messages: [],
      error: null,
      replyTo: null,
    })
    return true
  },

  // Abre el widget y asegura una sesión activa.
  init: async () => {
    get().syncActor()
    if (get().unavailable) return
    // La colección es el probe: si 404, la API no tiene el feature.
    await get().refreshSessions()
    if (get().unavailable) return
    const { sessionId } = get()
    if (sessionId) {
      try {
        const { data } = await assistantApi.getSession(sessionId)
        set({ messages: data.messages || [], sessions: get().sessions })
        return
      } catch {
        saveActive(null)
        set({ sessionId: null, messages: [] })
      }
    }
    await get().newSession()
  },

  refreshSessions: async () => {
    if (get().unavailable) return
    try {
      const { data } = await assistantApi.listSessions()
      set({ sessions: data.sessions || [] })
    } catch (e) {
      if (apiMissing(e)) set({ unavailable: true })
      /* sin red — la lista queda como está */
    }
  },

  newSession: async (title) => {
    if (get().unavailable) return null
    try {
      const { data } = await assistantApi.createSession(title)
      saveActive(data.id)
      set({ sessionId: data.id, messages: [], error: null })
      get().refreshSessions()
      return data.id
    } catch (e) {
      if (apiMissing(e)) set({ unavailable: true })
      else set({ error: 'No se pudo iniciar la conversación' })
      return null
    }
  },

  openSession: async (id) => {
    try {
      const { data } = await assistantApi.getSession(id)
      saveActive(id)
      set({ sessionId: id, messages: data.messages || [], error: null, replyTo: null })
    } catch {
      set({ error: 'No se pudo cargar la conversación' })
    }
  },

  send: async (text, extra = {}) => {
    const { sessionId, messages, sending, replyTo, unavailable } = get()
    const attachments = extra.attachments || []
    const location = extra.location || null
    if (unavailable || sending || !text?.trim()) return
    let sid = sessionId
    // Sesión lazy: el primer mensaje bautiza el chat — el historial
    // muestra el tema en vez de «Conversación» (las sesiones ya
    // creadas las titula el API en el primer turno).
    if (!sid) sid = await get().newSession(text.trim().slice(0, 80))
    if (!sid) return

    set({ sending: true, error: null })
    // Optimista: el mensaje del usuario aparece al instante.
    const optimistic = {
      id: `tmp-${Date.now()}`,
      role: 'user',
      content: text.trim(),
      agent_id: null,
      reply_to_id: replyTo?.id ?? null,
      attachments: attachments.length ? attachments : null,
      meta: location ? { location } : null,
      created_at: new Date().toISOString(),
    }
    set({ messages: [...messages, optimistic], replyTo: null })

    try {
      // Un turno LLM puede tardar decenas de segundos; si la red corta
      // sin respuesta (net::ERR — CloudFront/origin timeout), reintenta
      // una vez antes de rendirse.
      const doSend = () =>
        assistantApi.sendTurn(sid, text.trim(), replyTo?.id, attachments, location)
      let data
      try {
        data = (await doSend()).data
      } catch (e) {
        if (e?.response) throw e
        data = (await doSend()).data
      }
      set({
        messages: [
          ...get().messages.filter((m) => m.id !== optimistic.id),
          data.user_message,
          data.assistant_message,
        ],
      })
      get().refreshSessions()
    } catch (e) {
      const status = e?.response?.status
      if (apiMissing(e)) set({ unavailable: true })
      set({
        messages: get().messages.filter((m) => m.id !== optimistic.id),
        error:
          status === 429
            ? 'Demasiados mensajes — intenta en unos minutos'
            : status === 503
              ? 'El asistente no está disponible ahora — intenta luego'
              : 'No se pudo enviar el mensaje',
      })
    } finally {
      set({ sending: false })
    }
  },
}))

useStore.subscribe((state, prev) => {
  if (state.token === prev.token) return
  const assistant = useAssistant.getState()
  if (assistant.syncActor()) assistant.init()
})

export default useAssistant
