// Sugerencias dinámicas de follow-up para el chat de soporte.
// Sin mensajes del usuario se muestran los prompts iniciales de la
// vista; tras la primera pregunta se predice la consulta probable
// según el tema detectado en lo que escribió el ciudadano (las
// reglas miran primero el mensaje más reciente).

const RULES = [
  {
    keys: ['cifrad', 'zero-access', 'zero access', 'e2e', 'custodia', 'hash', 'ed25519'],
    prompts: [
      '¿Quién puede descifrar la evidencia?',
      '¿Cómo se verifica la cadena de custodia?',
      '¿Qué guarda el servidor y qué guarda el edge?',
      '¿Cómo comparto un clip cifrado?',
      '¿Qué diferencia hay entre el cifrado y la firma?',
      '¿Qué pasa si cambio la llave del agente?',
    ],
  },
  {
    keys: ['rtsp', 'onvif', 'isapi', 'dahua', 'hikvision', 'xvr', 'nvr', 'lan'],
    prompts: [
      '¿Qué protocolo usa cada marca?',
      '¿Cómo verifico el vídeo de un canal?',
      '¿Cómo distingo un fallo de cámara de uno del grabador?',
      '¿Cómo compruebo si el edge recibe eventos?',
      '¿Qué pasa si el grabador solo ofrece RTSP?',
      '¿Cómo se registran los canales de un XVR?',
    ],
  },
  {
    keys: ['extorsi', 'amenaza', 'whatsapp', 'secuest'],
    prompts: [
      '¿Cómo genero la denuncia en PDF?',
      '¿Cómo comparto evidencia con la policía?',
      '¿Qué hago si me vuelven a escribir?',
    ],
  },
  {
    keys: ['eventos', 'graba', 'grab', 'no llega', 'agente', 'desconect'],
    prompts: [
      '¿Cómo verifico la conexión del agente?',
      '¿Cómo reinicio el agente edge?',
      '¿Qué es la cadena de custodia?',
    ],
  },
  {
    keys: ['apunta', 'vecino', 'vecina'],
    prompts: [
      '¿Eso es legal? ¿Qué dice la ley?',
      '¿Cómo documento la evidencia?',
      '¿Cómo presento la denuncia?',
    ],
  },
  {
    keys: ['golpes', 'gritos', 'ruido', 'madrugada', 'violencia'],
    prompts: [
      '¿Cómo documento la evidencia?',
      '¿Esto amerita denuncia policial?',
      '¿Cómo contacto a serenazgo?',
    ],
  },
  {
    keys: ['denuncia', 'pdf', 'polic', 'comisar'],
    prompts: [
      '¿Qué datos necesito para la denuncia?',
      '¿Cómo comparto evidencia con la policía?',
      '¿Puedo hacer seguimiento a mi caso?',
    ],
  },
]

const GENERIC_FOLLOWUPS = [
  '¿Puedes explicarlo más simple?',
  '¿Cómo hablo con un humano?',
  '¿Qué más puedes hacer?',
  '¿Puedes darme un ejemplo concreto?',
  '¿Qué puedo comprobar desde el portal?',
  '¿Dónde encuentro la documentación de AmasuIA?',
]

// Devuelve los chips a mostrar: los iniciales si aún no hay mensajes
// del usuario, o los follow-up del tema del mensaje más reciente que
// calce. Sin calce → genéricos de continuación.
function normalizePrompt(text) {
  return (text || '').toLowerCase().normalize('NFD')
    .replace(/\p{M}/gu, '').replace(/[^\p{L}\p{N}]+/gu, ' ').trim()
}

export function suggestPrompts(messages, initialPrompts) {
  const userMsgs = (messages || []).filter((m) => m.role === 'user')
  if (!userMsgs.length) return initialPrompts
  const asked = new Set(userMsgs.map((message) => normalizePrompt(message.content)))
  const select = (prompts) => {
    const start = (userMsgs.length - 1) % prompts.length
    return [...prompts.slice(start), ...prompts.slice(0, start)]
      .filter((prompt) => !asked.has(normalizePrompt(prompt)))
      .slice(0, 3)
  }
  for (let i = userMsgs.length - 1; i >= 0; i -= 1) {
    const content = (userMsgs[i].content || '').toLowerCase()
    if (!content.trim()) continue
    for (const rule of RULES) {
      if (rule.keys.some((k) => content.includes(k))) return select([...new Set([...rule.prompts, ...GENERIC_FOLLOWUPS])])
    }
  }
  return select(GENERIC_FOLLOWUPS)
}

export default suggestPrompts
