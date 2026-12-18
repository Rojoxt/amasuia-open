import api from './api'

// Cliente del asistente unificado (/vigilancia/chat/*).
// Auth dual: si hay JWT el interceptor lo agrega solo; si no, el
// widget manda X-Device-Id (uuid persistido en LocalStorage).

const DEV_KEY = 'amasuia_chat_device'

export function getDeviceId() {
  let id = localStorage.getItem(DEV_KEY)
  if (!id) {
    id = crypto.randomUUID().replace(/-/g, '')
    localStorage.setItem(DEV_KEY, id)
  }
  return id
}

function headers() {
  // Solo mandar device id si no hay JWT — el backend prefiere JWT.
  return { 'X-Device-Id': getDeviceId() }
}

export const assistantApi = {
  requestReportCode: (sid, folio, phone, channel) =>
    api.post(`/vigilancia/chat/sessions/${sid}/reports/${folio}/phone/request/`,
      { phone, channel }, { headers: headers() }),
  confirmReportCode: (sid, folio, code) =>
    api.post(`/vigilancia/chat/sessions/${sid}/reports/${folio}/phone/confirm/`,
      { code }, { headers: headers() }),
  createSession: (title) =>
    api.post('/vigilancia/chat/sessions/', { title }, { headers: headers() }),
  listSessions: () =>
    api.get('/vigilancia/chat/sessions/', { headers: headers() }),
  getSession: (id) =>
    api.get(`/vigilancia/chat/sessions/${id}/`, { headers: headers() }),
  sendTurn: (sessionId, message, replyToId, attachments = [], location = null) =>
    api.post(
      `/vigilancia/chat/sessions/${sessionId}/turns/`,
      {
        message,
        reply_to_id: replyToId ?? null,
        attachments,
        location,
      },
      // El turno puede esperar al LLM ~50 s; axios sin timeout cortaba
      // con net::ERR y el mensaje se perdía sin reintento.
      { headers: headers(), timeout: 75000 }
    ),
  claimSessions: (deviceId) =>
    api.post('/vigilancia/chat/sessions/claim/', { device_id: deviceId }),

  // F3: adjuntos (upload multipart), descarga autenticada y TTS.
  uploadAttachment: (file) => {
    const fd = new FormData()
    fd.append('file', file)
    return api.post('/vigilancia/chat/attachments/', fd, {
      // El default de la instancia es application/json y el header
      // custom anterior NO lo pisaba → el body salía sin boundary y
      // FastAPI respondía 422 "Field required". multipart explícito:
      // axios lo reemplaza por el boundary correcto.
      headers: { ...headers(), 'Content-Type': 'multipart/form-data' },
    })
  },
  attachmentBlob: (key) =>
    api.get(`/vigilancia/chat/attachments/${key}`, {
      headers: headers(),
      responseType: 'blob',
    }),
  tts: (text) =>
    api.post('/vigilancia/chat/tts/', { text }, { headers: headers() }),
}

export default assistantApi
