import { useEffect, useRef, useState } from 'react'
import toast from 'react-hot-toast'
import { BadgeCheck, FileImage, Phone, ShieldCheck } from 'lucide-react'
import { vigilanciaAPI } from '../../services/api'
import { formatTime } from '../../lib/utils'

const LEVEL_LABEL = {
  0: 'Sin perfil',
  1: 'Registrado',
  2: 'Teléfono verificado',
  3: 'Documento verificado',
}
const DOC_KINDS = [
  { v: 'dni', label: 'DNI' },
  { v: 'licencia', label: 'Licencia de conducir' },
  { v: 'carnet', label: 'Carnet / otro documento' },
]
const STATUS_LABEL = {
  pending: 'en revisión',
  approved: 'aprobado',
  rejected: 'rechazado',
  expired: 'expirado',
}
const inputCls = 'w-full px-3 py-2 rounded-lg bg-white/5 border border-white/10 text-sm text-white placeholder-gray-500 focus:border-primary-500 outline-none focusable'

// Verificación ciudadana (T99/R42-R43): el vecino sube su nivel con
// OTP de teléfono (comms-gateway) y documento (revisión humana en
// /admin → tab Usuarios). Nada se aprueba automáticamente.
export default function VerificationPanel() {
  const [profile, setProfile] = useState(null)
  const [data, setData] = useState(null)
  const [phone, setPhone] = useState('')
  const [channel, setChannel] = useState('sms')
  const [otpSession, setOtpSession] = useState(null) // {session_id, whatsapp_url}
  const [code, setCode] = useState('')
  const [docKind, setDocKind] = useState('dni')
  const [docNote, setDocNote] = useState('')
  const [docFile, setDocFile] = useState(null)
  const [docNumber, setDocNumber] = useState('')
  const [reniecNombre, setReniecNombre] = useState(null) // null | 'loading' | 'notfound' | nombre
  const [busy, setBusy] = useState(null)
  const fileRef = useRef(null)

  // Autocomplete RENIEC (reniec-gateway vía amasuia-api): al completar
  // 8 dígitos consulta el padrón y muestra los nombres reales — el
  // nombre viaja en la solicitud para la revisión humana.
  useEffect(() => {
    const dni = docNumber.trim()
    if (docKind !== 'dni' || !/^\d{8}$/.test(dni)) {
      setReniecNombre(null)
      return
    }
    setReniecNombre('loading')
    const t = setTimeout(() => {
      vigilanciaAPI.lookupDni(dni)
        .then(r => {
          const d = r.data || {}
          const nombre = [d.nombres, d.apellido_paterno, d.apellido_materno]
            .filter(Boolean).join(' ').trim()
          setReniecNombre(nombre || 'notfound')
        })
        .catch(e => setReniecNombre(e.response?.status === 404 ? 'notfound' : null))
    }, 400)
    return () => clearTimeout(t)
  }, [docNumber, docKind])

  const load = () => {
    Promise.all([
      vigilanciaAPI.getMyProfile().catch(() => null),
      vigilanciaAPI.getMyVerifications().catch(() => null),
    ]).then(([p, v]) => {
      setProfile(p?.data || null)
      setData(v?.data || null)
      setPhone(p?.data?.phone || '')
    })
  }
  useEffect(load, [])

  if (!data) return null

  const level = data.level ?? 1
  const phoneVerified = data.phone_verified
  const docApproved = (data.verifications || []).some(
    v => v.kind === 'document' && v.status === 'approved'
  )
  const phonePending = (data.verifications || []).find(
    v => v.kind === 'phone' && v.status === 'pending'
  )
  const docPending = (data.verifications || []).find(
    v => v.kind === 'document' && v.status === 'pending'
  )

  const savePhone = async () => {
    setBusy('phone-save')
    try {
      await vigilanciaAPI.updateMyProfile({ phone: phone.trim() })
      toast.success('Teléfono guardado')
      load()
    } catch { toast.error('No se pudo guardar el teléfono') }
    finally { setBusy(null) }
  }

  const requestOtp = async () => {
    setBusy('otp')
    try {
      const r = await vigilanciaAPI.requestPhoneVerification(channel)
      const v = r.data?.verification
      setOtpSession(v ? { session_id: v.payload?.session_id, whatsapp_url: v.payload?.whatsapp_url } : null)
      setCode('')
      toast.success(channel === 'whatsapp'
        ? 'Revisa WhatsApp — te llegó el código'
        : 'Te enviamos un SMS con el código')
      load()
    } catch (e) {
      toast.error(e.response?.data?.detail || 'No se pudo enviar el código')
    } finally { setBusy(null) }
  }

  const confirmOtp = async () => {
    if (!otpSession?.session_id || code.trim().length < 4) return
    setBusy('otp-confirm')
    try {
      await vigilanciaAPI.confirmPhoneVerification(otpSession.session_id, code.trim())
      toast.success('¡Teléfono verificado!')
      setOtpSession(null)
      setCode('')
      load()
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Código inválido')
    } finally { setBusy(null) }
  }

  const submitDoc = async () => {
    if (!docFile) { toast.error('Adjunta una foto del documento'); return }
    if (docKind === 'dni' && !/^\d{8}$/.test(docNumber.trim())) {
      toast.error('Ingresa tu número de DNI (8 dígitos)')
      return
    }
    setBusy('doc')
    try {
      const b64 = await new Promise((res, rej) => {
        const fr = new FileReader()
        fr.onload = () => res(String(fr.result).split(',')[1])
        fr.onerror = rej
        fr.readAsDataURL(docFile)
      })
      await vigilanciaAPI.requestDocumentVerification({
        kind: 'document',
        doc_kind: docKind,
        note: docNote.trim() || undefined,
        document_b64: b64,
        doc_mime: docFile.type || 'image/jpeg',
        doc_number: docKind === 'dni' ? docNumber.trim() : undefined,
        reniec_nombre: docKind === 'dni' && reniecNombre && reniecNombre !== 'loading' && reniecNombre !== 'notfound'
          ? reniecNombre : undefined,
      })
      toast.success('Documento enviado — lo revisará el equipo AmasuIA')
      setDocFile(null); setDocNote(''); setDocNumber(''); setReniecNombre(null)
      if (fileRef.current) fileRef.current.value = ''
      load()
    } catch (e) {
      toast.error(e.response?.data?.detail || 'No se pudo enviar el documento')
    } finally { setBusy(null) }
  }

  return (
    <div className="glass rounded-2xl p-6 border border-white/10">
      <h2 className="text-xl font-semibold mb-1 flex items-center gap-2">
        <ShieldCheck className="w-5 h-5 text-primary-400" /> Verificación
      </h2>
      <p className="text-xs text-gray-500 mb-4">
        Nivel actual: <span className="text-primary-300 font-medium">{LEVEL_LABEL[level] || '—'}</span>
        {data.account_status === 'suspended' && (
          <span className="ml-2 text-red-400 font-medium">· cuenta suspendida</span>
        )}
      </p>

      {/* Teléfono */}
      <div className="rounded-xl bg-white/5 border border-white/10 p-3 mb-3">
        <p className="text-sm font-medium flex items-center gap-1.5 mb-2">
          <Phone className="w-4 h-4 text-primary-400" /> Teléfono
          {phoneVerified && <BadgeCheck className="w-4 h-4 text-green-400" />}
        </p>
        {phoneVerified ? (
          <p className="text-xs text-green-400">✓ {profile?.phone || 'verificado'}</p>
        ) : (
          <div className="space-y-2">
            <div className="flex gap-2">
              <input value={phone} onChange={e => setPhone(e.target.value)}
                placeholder="+51 999 888 777" className={inputCls} />
              <button onClick={savePhone} disabled={busy === 'phone-save' || !phone.trim()}
                className="px-3 py-2 rounded-lg bg-white/10 text-xs text-gray-200 hover:bg-white/15 transition disabled:opacity-40 shrink-0">
                Guardar
              </button>
            </div>
            {profile?.phone ? (
              otpSession ? (
                <div className="space-y-2">
                  {otpSession.whatsapp_url && (
                    <a href={otpSession.whatsapp_url} target="_blank" rel="noreferrer"
                      className="block text-xs text-accent-300 hover:underline">
                      Abrir WhatsApp con el código →
                    </a>
                  )}
                  <div className="flex gap-2">
                    <input value={code} onChange={e => setCode(e.target.value)}
                      placeholder="Código recibido" inputMode="numeric"
                      className={inputCls} />
                    <button onClick={confirmOtp} disabled={busy === 'otp-confirm' || code.trim().length < 4}
                      className="px-3 py-2 rounded-lg bg-primary-500/20 text-primary-300 border border-primary-500/40 text-xs hover:bg-primary-500/30 transition disabled:opacity-40 shrink-0">
                      Confirmar
                    </button>
                  </div>
                  <p className="text-[11px] text-gray-500">
                    El código llega a tu teléfono por {channel === 'whatsapp' ? 'WhatsApp' : 'SMS'} — no se muestra en la web.
                  </p>
                  <button onClick={requestOtp} disabled={busy === 'otp'}
                    className="text-[11px] text-gray-500 hover:text-gray-300">
                    Reenviar código ({channel})
                  </button>
                </div>
              ) : (
                <div className="flex items-center gap-2">
                  <select value={channel} onChange={e => setChannel(e.target.value)}
                    className={`${inputCls} !w-auto`}>
                    <option value="sms" className="bg-slate-900">SMS</option>
                    <option value="whatsapp" className="bg-slate-900">WhatsApp</option>
                  </select>
                  <button onClick={requestOtp} disabled={busy === 'otp' || phonePending}
                    className="px-3 py-2 rounded-lg bg-primary-500/20 text-primary-300 border border-primary-500/40 text-xs font-medium hover:bg-primary-500/30 transition disabled:opacity-40">
                    {phonePending ? 'Código pendiente — revisa tu teléfono' : 'Enviar código'}
                  </button>
                </div>
              )
            ) : (
              <p className="text-[11px] text-gray-500">Guarda tu teléfono para verificarlo.</p>
            )}
          </div>
        )}
      </div>

      {/* Documento */}
      <div className="rounded-xl bg-white/5 border border-white/10 p-3">
        <p className="text-sm font-medium flex items-center gap-1.5 mb-2">
          <FileImage className="w-4 h-4 text-primary-400" /> Documento de identidad
          {docApproved && <BadgeCheck className="w-4 h-4 text-green-400" />}
        </p>
        {docApproved ? (
          <p className="text-xs text-green-400">✓ Verificado — nivel máximo alcanzado</p>
        ) : docPending ? (
          <p className="text-xs text-amber-300">
            ⏳ Documento en revisión desde {formatTime(docPending.requested_at)}
          </p>
        ) : (
          <div className="space-y-2">
            <select value={docKind} onChange={e => setDocKind(e.target.value)}
              className={`${inputCls} !w-auto`}>
              {DOC_KINDS.map(d => <option key={d.v} value={d.v} className="bg-slate-900">{d.label}</option>)}
            </select>
            {docKind === 'dni' && (
              <div>
                <input value={docNumber} inputMode="numeric" maxLength={8}
                  onChange={e => setDocNumber(e.target.value.replace(/\D/g, ''))}
                  placeholder="Número de DNI (8 dígitos)"
                  className={inputCls} />
                {reniecNombre === 'loading' && (
                  <p className="text-[11px] text-gray-500 mt-1">Consultando RENIEC…</p>
                )}
                {reniecNombre === 'notfound' && (
                  <p className="text-[11px] text-amber-400 mt-1">DNI no encontrado en el padrón — revisa el número</p>
                )}
                {reniecNombre && reniecNombre !== 'loading' && reniecNombre !== 'notfound' && (
                  <p className="text-[11px] text-green-400 mt-1 flex items-center gap-1">
                    <BadgeCheck className="w-3.5 h-3.5" /> {reniecNombre}
                  </p>
                )}
              </div>
            )}
            <input ref={fileRef} type="file" accept="image/*" capture="environment"
              onChange={e => setDocFile(e.target.files?.[0] || null)}
              className="w-full min-w-0 text-xs text-gray-400 file:mr-2 file:px-2 file:py-1 file:rounded file:border-0 file:bg-white/10 file:text-gray-200" />
            <input value={docNote} onChange={e => setDocNote(e.target.value)}
              placeholder="Nota opcional (ej. número de trámite)"
              className={inputCls} />
            <button onClick={submitDoc} disabled={busy === 'doc' || !docFile}
              className="px-3 py-2 rounded-lg bg-primary-500/20 text-primary-300 border border-primary-500/40 text-xs font-medium hover:bg-primary-500/30 transition disabled:opacity-40">
              {busy === 'doc' ? 'Enviando…' : 'Enviar para revisión'}
            </button>
            <p className="text-[11px] text-gray-500">
              La foto se revisa manualmente — la aprobación habilita funciones de autoridad.
            </p>
          </div>
        )}
      </div>

      {/* Historial */}
      {(data.verifications || []).length > 0 && (
        <ul className="mt-3 space-y-1">
          {data.verifications.slice(0, 5).map(v => (
            <li key={v.id} className="text-[11px] text-gray-500 flex items-center gap-2">
              <span className={
                v.status === 'approved' ? 'text-green-400'
                : v.status === 'rejected' ? 'text-red-400'
                : v.status === 'pending' ? 'text-amber-400' : 'text-gray-500'}>
                {STATUS_LABEL[v.status] || v.status}
              </span>
              <span>{v.kind === 'phone' ? 'Teléfono' : `Documento (${v.payload?.doc_kind || '?'})`}</span>
              {v.review_note && <span className="truncate">— {v.review_note}</span>}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
