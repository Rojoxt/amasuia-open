import ReactMarkdown from 'react-markdown'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Send, Mic, Square, Paperclip, MapPin, X, MessageSquare,
  Bot, Volume2, FileText, Loader2,
} from 'lucide-react'
import useAssistant from './useAssistant'
import { suggestPrompts } from './promptSuggestions'
import { assistantApi } from '../../services/assistantApi'
import { isStaffToken } from '../../lib/jwt'
import { chatLocationLabel, describeChatLocation } from '../../lib/chatLocation'
import useStore from '../../store/useStore'
import LocationMap from './LocationMap'
import RuntimeTrace from './RuntimeTrace'
import ReportPhone from './ReportPhone'
import { reportFromMessages } from '../../lib/reportPhone'

// Vista de conversación del asistente unificado. La usan tanto el
// widget flotante como la página /asistente.
// F2: texto + reply-to.
// F3: adjuntos (img/audio/docs → storage chat/), nota de voz
// (MediaRecorder → adjunto), pin de ubicación y
// TTS del asistente vía comms-gateway.

const AGENT_LABEL = {
  'amasuia.tecnico': 'Soporte técnico',
  'amasuia.install': 'Instalación',
  'amasuia.policia': 'Asistente vecinal',
  'amasuia.comercial': 'Asistente comercial',
  'amasuia.router': 'Asistente',
}

// Descarga autenticada → objectURL (los <img>/<audio> no llevan
// Authorization; mismo patrón que getLiveFrame).
function AttachmentView({ att }) {
  const [url, setUrl] = useState(null)
  const [failed, setFailed] = useState(false)
  const isImage = att.content_type?.startsWith('image/')
  const isAudio = att.content_type?.startsWith('audio/')

  useEffect(() => {
    let obj
    assistantApi
      .attachmentBlob(att.key)
      .then((res) => {
        obj = URL.createObjectURL(res.data)
        setUrl(obj)
      })
      .catch(() => setFailed(true))
    return () => obj && URL.revokeObjectURL(obj)
  }, [att.key])

  if (failed) {
    return (
      <a
        href="#"
        onClick={(e) => e.preventDefault()}
        className="text-sm text-zinc-400 flex items-center gap-1"
      >
        <FileText className="w-3.5 h-3.5" /> {att.name} (no disponible)
      </a>
    )
  }
  if (!url) {
    return <Loader2 className="w-4 h-4 text-zinc-400 animate-spin" />
  }
  if (isImage) {
    return (
      <a href={url} target="_blank" rel="noreferrer">
        <img src={url} alt={att.name} className="max-w-[220px] rounded-lg" />
        {att.vision && (
          <span className="block text-[10px] text-zinc-400 mt-0.5 max-w-[220px] italic">
            {att.vision}
          </span>
        )}
      </a>
    )
  }
  if (isAudio) {
    return (
      <span className="block">
        <audio controls src={url} className="max-w-[240px] h-8" />
        {att.transcript && (
          <span className="block text-[11px] text-zinc-300 mt-0.5 italic">
            “{att.transcript}”
          </span>
        )}
      </span>
    )
  }
  return (
    <a
      href={url}
      download={att.name}
      className="text-sm text-primary-400 flex items-center gap-1 hover:underline"
    >
      <FileText className="w-3.5 h-3.5" /> {att.name}
    </a>
  )
}

function SpeakButton({ text }) {
  const [busy, setBusy] = useState(false)
  const play = async () => {
    if (busy) return
    setBusy(true)
    try {
      const { data } = await assistantApi.tts(text.slice(0, 2000))
      if (data?.media_url) new Audio(data.media_url).play()
    } catch { /* TTS no disponible — silencio */ } finally {
      setBusy(false)
    }
  }
  return (
    <button
      onClick={play}
      disabled={busy}
      className="text-zinc-400 hover:text-primary-400 disabled:opacity-40"
      title="Escuchar respuesta"
    >
      {busy ? <Loader2 className="w-3 h-3 animate-spin" /> : <Volume2 className="w-3 h-3" />}
    </button>
  )
}

function Bubble({ m, onReply }) {
  const isUser = m.role === 'user'
  const ref = m.reply_to_id ? m._replyTo : null
  const atts = m.attachments || []
  const loc = m.meta?.location
  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'} group`}>
      <div className="max-w-[80%]">
        {!isUser && m.agent_id && (
          <div className="text-[10px] text-zinc-400 mb-0.5 px-1 flex items-center gap-1">
            {AGENT_LABEL[m.agent_id] || 'Asistente'}
            <SpeakButton text={m.content} />
          </div>
        )}
        {ref && (
          <div className="text-[11px] text-zinc-400 border-l-2 border-primary-500 pl-2 mb-1 truncate max-w-[260px]">
            {ref.content?.slice(0, 80)}
          </div>
        )}
        <div
          className={`px-3 py-2 rounded-2xl text-base whitespace-pre-wrap break-words ${
            isUser
              ? 'bg-primary-600 text-white rounded-br-sm'
              : 'bg-zinc-800 text-zinc-100 rounded-bl-sm'
          }`}
        >
          {isUser ? m.content : (
            <div className="whitespace-normal [&_a]:underline [&_ol]:list-decimal [&_p+p]:mt-2 [&_pre]:overflow-x-auto [&_ul]:list-disc [&_li]:ml-5">
              <ReactMarkdown skipHtml disallowedElements={['img']}>{m.content || ''}</ReactMarkdown>
            </div>
          )}
          {loc && (
            <div className="relative">
              <LocationMap lat={loc.lat} lon={loc.lon} label={loc.label} />
              <div className={`text-[10px] mt-0.5 flex items-center gap-1 ${isUser ? 'text-primary-100' : 'text-accent-300'}`}>
                <MapPin className="w-3 h-3" />
                {chatLocationLabel(loc)}
              </div>
            </div>
          )}
          {atts.length > 0 && (
            <div className="mt-2 space-y-1">
              {atts.map((a) => (
                <AttachmentView key={a.key} att={a} />
              ))}
            </div>
          )}
          {!isUser && <RuntimeTrace meta={m.meta} />}
        </div>
        <div className="flex items-center gap-2 mt-0.5 px-1">
          <span className="text-[10px] text-zinc-400">
            {m.created_at ? new Date(m.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : ''}
          </span>
          <button
            onClick={() => onReply(m)}
            className="text-[10px] text-zinc-400 hover:text-primary-400 opacity-0 group-hover:opacity-100 transition"
            title="Responder a este mensaje"
          >
            responder
          </button>
        </div>
      </div>
    </div>
  )
}

export default function ChatView({ full = false, quickPrompts = [], bare = false }) {
  const { sessionId, messages, sending, error, replyTo, setReplyTo, send, init, unavailable } =
    useAssistant()
  const [text, setText] = useState('')
  const [listOpen, setListOpen] = useState(false)
  const [sessions, setSessions] = useState([])
  const [pendingAtts, setPendingAtts] = useState([])
  const [pendingLoc, setPendingLoc] = useState(null)
  const [uploading, setUploading] = useState(false)
  const [voiceRec, setVoiceRec] = useState(false)
  const [liveTranscript, setLiveTranscript] = useState('')
  const bottomRef = useRef(null)
  const fileRef = useRef(null)
  const mediaRecRef = useRef(null)
  const speechRecRef = useRef(null)
  const transcriptRef = useRef('')
  const taRef = useRef(null)
  const token = useStore((s) => s.token)
  const homeTo = token ? (isStaffToken(token) ? '/dashboard' : '/mi-cuenta') : '/'

  useEffect(() => {
    init()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Autogrow del textarea: crece con el contenido hasta ~4 líneas
  // (112 px con text-base + py-2); recién ahí aparece el scroll.
  useEffect(() => {
    const ta = taRef.current
    if (!ta) return
    ta.style.height = 'auto'
    ta.style.height = `${Math.min(ta.scrollHeight, 112)}px`
  }, [text])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, sending])

  const sharedLocations = []
  const displayedMessages = new Map()
  const enriched = messages.map(m => {
    if (m.meta?.location) sharedLocations.unshift(m.meta.location)
    const displayed = {
      ...m,
      content: m.role === 'assistant'
        ? describeChatLocation(m.content, sharedLocations)
        : m.content,
      _replyTo: displayedMessages.get(m.reply_to_id) || null,
    }
    displayedMessages.set(m.id, displayed)
    return displayed
  })
  const prompts = suggestPrompts(messages, quickPrompts)
  const report = reportFromMessages(messages)

  if (unavailable) {
    return (
      <div className="flex flex-col flex-1 min-h-0 h-full items-center justify-center bg-canvas px-6 text-center">
        <Bot className="w-10 h-10 mb-3 text-zinc-600" />
        <p className="text-base text-zinc-400">El asistente estará disponible muy pronto.</p>
      </div>
    )
  }

  const submit = () => {
    const t = text.trim()
    if ((!t && !pendingAtts.length && !pendingLoc) || sending || uploading) return
    const atts = pendingAtts
    const loc = pendingLoc
    setText('')
    setPendingAtts([])
    setPendingLoc(null)
    send(t || (loc ? chatLocationLabel(loc) : 'Archivo adjunto'), { attachments: atts, location: loc })
  }

  const onPickFiles = async (e) => {
    const files = Array.from(e.target.files || [])
    e.target.value = ''
    if (!files.length) return
    setUploading(true)
    for (const f of files.slice(0, 5)) {
      try {
        const { data } = await assistantApi.uploadAttachment(f)
        setPendingAtts((prev) => [...prev, data].slice(0, 5))
      } catch {
        setPendingAtts((prev) => [
          ...prev,
          { key: `err-${Date.now()}`, name: `${f.name} (falló)`, content_type: f.type, _error: true },
        ])
      }
    }
    setUploading(false)
  }

  const pickLocation = () => {
    if (!navigator.geolocation) return
    navigator.geolocation.getCurrentPosition(
      (pos) =>
        setPendingLoc({
          lat: Number(pos.coords.latitude.toFixed(6)),
          lon: Number(pos.coords.longitude.toFixed(6)),
        }),
      () => {},
      { timeout: 8000 }
    )
  }

  // Nota de voz: transcripción EN VIVO con Web Speech API (gratis,
  // es-PE); al parar, el texto queda en el input editable y se envía
  // como mensaje de texto — el .webm NO se adjunta (si el usuario
  // edita la transcripción, el audio la contradiría). Solo cuando el
  // navegador no tiene SpeechRecognition se conserva el flujo
  // antiguo (audio como adjunto) para no dejar el micrófono muerto.
  const flushTranscript = () => {
    const t = transcriptRef.current.trim()
    transcriptRef.current = ''
    setLiveTranscript('')
    if (t) setText((prev) => (prev ? `${prev} ${t}` : t))
  }

  const toggleVoiceNote = async () => {
    if (mediaRecRef.current?.state === 'recording') {
      mediaRecRef.current.stop()
      speechRecRef.current?.stop()
      // Flush inmediato: sin esto el texto llegaba recién en sr.onend
      // (async) y el clic en enviar caía en un input vacío/bloqueado.
      flushTranscript()
      setVoiceRec(false)
      return
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const rec = new MediaRecorder(stream)
      const chunks = []
      rec.ondataavailable = (e) => e.data.size && chunks.push(e.data)
      rec.onstop = async () => {
        setVoiceRec(false)
        stream.getTracks().forEach((t) => t.stop())
        if (speechRecRef.current) return // transcript → input, audio se descarta
        const blob = new Blob(chunks, { type: rec.mimeType || 'audio/webm' })
        const file = new File([blob], `nota-voz-${Date.now()}.webm`, {
          type: blob.type,
        })
        setUploading(true)
        try {
          const { data } = await assistantApi.uploadAttachment(file)
          setPendingAtts((prev) => [...prev, data].slice(0, 5))
        } catch {
          /* adjunto falló — el usuario puede reintentar */
        }
        setUploading(false)
      }
      rec.start()
      mediaRecRef.current = rec
      setVoiceRec(true)

      // Transcripción en vivo — el usuario ve el texto mientras habla.
      const SR = window.SpeechRecognition || window.webkitSpeechRecognition
      speechRecRef.current = null
      transcriptRef.current = ''
      if (SR) {
        try {
          const sr = new SR()
          sr.lang = 'es-PE'
          sr.continuous = true
          sr.interimResults = true
          sr.onresult = (e) => {
            const t = Array.from(e.results)
              .map((r) => r[0]?.transcript || '')
              .join(' ')
              .trim()
            if (t) {
              transcriptRef.current = t
              setLiveTranscript(t)
            }
          }
          sr.onend = flushTranscript
          sr.start()
          speechRecRef.current = sr
        } catch { /* Web Speech no disponible — solo queda el audio */ }
      }
    } catch { /* permiso de mic denegado */ }
  }

  const voiceNoteSupported = typeof window !== 'undefined' &&
    navigator.mediaDevices?.getUserMedia && window.MediaRecorder
  const recordingVoice = voiceRec

  return (
    <div className="flex flex-col h-full min-h-0 flex-1 bg-canvas">
      {/* Header propio — solo en widget/página simple; en modo bare
          el layout padre aporta header y sidebar (estilo ChatGPT) */}
      {!bare && (
      <div className="flex items-center gap-2 px-3 py-2 border-b border-zinc-800">
        <Link to={homeTo} title="Ir al inicio" className="flex items-center gap-2 min-w-0 flex-1 group">
          <Bot className="w-5 h-5 text-primary-400 shrink-0" />
          <div className="flex-1 min-w-0">
            <div className="text-base font-semibold text-white group-hover:text-primary-300 transition">Asistente AmasuIA</div>
            <div className="hidden min-[360px]:block text-[11px] text-zinc-400">Soporte · Instalación · Denuncias · Ventas</div>
          </div>
        </Link>
        <button
          onClick={async () => {
            await useAssistant.getState().refreshSessions()
            setSessions(useAssistant.getState().sessions)
            setListOpen((v) => !v)
          }}
          className="p-1.5 rounded-lg text-zinc-400 hover:text-white hover:bg-zinc-800"
          title="Conversaciones"
        >
          <MessageSquare className="w-4 h-4" />
        </button>
      </div>
      )}

      {!bare && listOpen && (
        <div className="max-h-[min(10rem,20dvh)] overflow-y-auto border-b border-zinc-800 bg-canvas">
          <button
            onClick={async () => {
              await useAssistant.getState().newSession()
              setListOpen(false)
            }}
            className="w-full text-left px-3 py-2 text-sm text-primary-400 hover:bg-zinc-800"
          >
            + Nueva conversación
          </button>
          {sessions.map((s) => (
            <button
              key={s.id}
              onClick={async () => {
                await useAssistant.getState().openSession(s.id)
                setListOpen(false)
              }}
              className="w-full text-left px-3 py-2 text-sm text-zinc-300 hover:bg-zinc-800 truncate"
            >
              {s.title || 'Conversación'} · {AGENT_LABEL[s.agent_target] || ''}
            </button>
          ))}
        </div>
      )}

      {/* Mensajes — en full la columna se centra como ChatGPT */}
      <div className="flex-1 min-h-0 overflow-y-auto overscroll-contain">
      <div className={full ? 'max-w-3xl mx-auto w-full px-4 py-6 space-y-4' : 'px-3 py-3 space-y-3'}>
        {enriched.length === 0 && !sending && (
          <div className="text-center text-zinc-400 text-base mt-10 px-4">
            <Bot className="w-10 h-10 mx-auto mb-3 text-zinc-600" />
            <p>Hola, soy el asistente de AmasuIA.</p>
            <p className="mt-1 text-sm">
              Puedo ayudarte con soporte técnico, instalación, denuncias,
              información comercial — y entender fotos, audios y documentos.
            </p>
          </div>
        )}
        {enriched.map((m) => (
          <Bubble key={m.id} m={m} onReply={(msg) => setReplyTo(msg)} />
        ))}
        {sessionId && report && (
          <ReportPhone key={report.folio} sid={sessionId} report={report} />
        )}
        {sending && (
          <div className="flex justify-start">
            <div className="bg-zinc-800 rounded-2xl rounded-bl-sm px-3 py-2 flex gap-1">
              {[0, 1, 2].map((i) => (
                <span
                  key={i}
                  className="w-1.5 h-1.5 bg-zinc-400 rounded-full animate-bounce"
                  style={{ animationDelay: `${i * 0.15}s` }}
                />
              ))}
            </div>
          </div>
        )}
        {error && (
          <div className="text-center text-sm text-red-400 bg-red-950/40 rounded-lg py-2 px-3">
            {error}
          </div>
        )}
        <div ref={bottomRef} />
      </div>
      </div>

      {replyTo && (
        <div className="flex items-center gap-2 px-3 py-1.5 bg-zinc-800 border-t border-zinc-700 text-sm text-zinc-300">
          <span className="truncate flex-1">
            Respondiendo a: {replyTo.content?.slice(0, 60)}
          </span>
          <button onClick={() => setReplyTo(null)} className="text-zinc-400 hover:text-white">
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* Chips de adjuntos/ubicación pendientes */}
      {(pendingAtts.length > 0 || pendingLoc || uploading || liveTranscript) && (
        <div className="flex flex-wrap gap-1.5 px-3 py-1.5 bg-canvas border-t border-zinc-800">
          {uploading && (
            <span className="text-[11px] text-zinc-400 flex items-center gap-1">
              <Loader2 className="w-3 h-3 animate-spin" /> subiendo…
            </span>
          )}
          {pendingAtts.map((a) => (
            <span
              key={a.key}
              className={`text-[11px] px-2 py-0.5 rounded-full flex items-center gap-1 ${
                a._error ? 'bg-red-950 text-red-300' : 'bg-zinc-800 text-zinc-300'
              }`}
            >
              <FileText className="w-3 h-3" /> {a.name}
              {!a._error && (
                <button
                  onClick={() => setPendingAtts((p) => p.filter((x) => x.key !== a.key))}
                  className="text-zinc-400 hover:text-white"
                >
                  <X className="w-3 h-3" />
                </button>
              )}
            </span>
          ))}
          {pendingLoc && (
            <span className="text-[11px] px-2 py-0.5 rounded-full bg-orange-950 text-accent-300 flex items-center gap-1">
              <MapPin className="w-3 h-3" /> {chatLocationLabel(pendingLoc)}
              <button onClick={() => setPendingLoc(null)} className="text-accent-500 hover:text-white">
                <X className="w-3 h-3" />
              </button>
            </span>
          )}
          {liveTranscript && (
            <span className="text-[11px] px-2 py-0.5 rounded-full bg-green-950 text-green-300 flex items-center gap-1 animate-pulse">
              <Mic className="w-3 h-3" /> {liveTranscript}
            </span>
          )}
        </div>
      )}

      {/* Chips de sugerencia: wrap dentro del contenedor (sin scroll
          horizontal) y dinámicos — tras la primera pregunta predicen
          la siguiente consulta probable según el tema. */}
      {prompts.length > 0 && (
        <div className={`flex flex-wrap gap-1.5 py-2 max-h-[20dvh] overflow-y-auto overscroll-contain ${full ? 'max-w-3xl mx-auto w-full px-4 border-t-0' : 'px-3 border-t border-zinc-800 bg-canvas'}`}>
          {prompts.map((p) => (
            <button
              key={p}
              onClick={() => !sending && !uploading && send(p)}
              disabled={sending || uploading}
              className="text-[11px] px-3 py-1.5 rounded-full border border-primary-500/40 text-primary-300 hover:bg-primary-500/15 hover:border-primary-400 disabled:opacity-40 transition"
            >
              {p}
            </button>
          ))}
        </div>
      )}

      {/* Composer — en full es una sola caja redondeada centrada (ChatGPT) */}
      <div className={full ? 'px-4 pb-3 pt-1' : 'border-t border-zinc-800 p-2'}>
      <div className={full ? 'max-w-3xl mx-auto w-full flex items-end gap-1 rounded-3xl border border-zinc-700 bg-zinc-800/80 px-3 py-1.5 shadow-lg' : 'flex items-end gap-1 sm:gap-2'}>
        <input
          ref={fileRef}
          type="file"
          multiple
          accept="image/*,audio/*,.pdf,.docx,.xlsx,.txt,.csv"
          className="hidden"
          onChange={onPickFiles}
        />
        <button
          onClick={() => fileRef.current?.click()}
          disabled={uploading}
          className="p-2 text-zinc-400 hover:text-white hover:bg-zinc-800 disabled:opacity-40"
          title="Adjuntar imagen, audio o documento"
        >
          <Paperclip className="w-4 h-4" />
        </button>
        <button
          onClick={pickLocation}
          className="p-2 text-zinc-400 hover:text-white hover:bg-zinc-800"
          title="Compartir ubicación"
        >
          <MapPin className="w-4 h-4" />
        </button>
        <textarea
          ref={taRef}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault()
              submit()
            }
          }}
          rows={1}
          placeholder={full ? 'Pregunta lo que sea' : 'Mensaje'}
          className={`min-w-0 flex-1 resize-none px-3 py-2 text-base text-white placeholder-zinc-400 focus:outline-none max-h-[min(7rem,15dvh)] ${full ? 'bg-transparent' : 'bg-zinc-800 rounded-xl focus:ring-1 focus:ring-primary-500'}`}
        />
        {voiceNoteSupported && (
          <button
            onClick={toggleVoiceNote}
            className={`p-2 rounded-xl ${recordingVoice ? 'bg-red-600 text-white animate-pulse' : 'text-zinc-400 hover:text-white hover:bg-zinc-800'}`}
            title={recordingVoice ? 'Detener nota de voz' : 'Grabar nota de voz'}
          >
            {recordingVoice ? <Square className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
          </button>
        )}
        <button
          onClick={submit}
          disabled={sending || uploading || (!text.trim() && !pendingAtts.length && !pendingLoc)}
          className="p-2 rounded-full bg-primary-600 text-white hover:bg-primary-500 disabled:opacity-40 disabled:cursor-not-allowed"
        >
          <Send className="w-4 h-4" />
        </button>
      </div>
      {full && (
        <p className="max-w-3xl mx-auto w-full text-center text-[11px] text-zinc-600 pt-2">
          El asistente puede cometer errores. Verifica la información importante.
        </p>
      )}
      </div>
    </div>
  )
}

