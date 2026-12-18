import { useEffect, useMemo, useState } from 'react'
import { Navigate } from 'react-router-dom'
import {
  Shield, MapPin, Trash2, Plus, Building2, Landmark, RefreshCw, ScrollText,
  Users, CheckCircle2, XCircle, FileSearch, Ban, UserCheck,
} from 'lucide-react'
import toast from 'react-hot-toast'
import { authAPI, vigilanciaAPI, waitForSession } from '../services/api'
import DistrictPicker from '../components/DistrictPicker'
import useStore from '../store/useStore'
import { decodeJwt, isPlatformToken, isRegistrationAdmin } from '../lib/jwt'
import { roleChipCls, roleChips } from '../lib/roleLabels'
import ContactInbox from '../components/ContactInbox'
import { formatTime } from '../lib/utils'
import IntranetNavbar from '../components/IntranetNavbar'
import Spinner from '../components/Spinner'
import ReportAppealQueue from '../components/ReportAppealQueue'

const AUTH_KINDS = [
  { v: 'pnp_comisaria', label: 'Comisaría PNP' },
  { v: 'serenazgo', label: 'Serenazgo' },
  { v: 'seguridad_ciudadana', label: 'Seguridad ciudadana' },
]

const inputCls = 'focusable w-full px-3 py-2 rounded-lg bg-white/5 border border-white/10 text-sm text-white placeholder-gray-500 focus:border-primary-500 outline-none'

function ScopesTab() {
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(true)
  const [userSub, setUserSub] = useState('')
  const [district, setDistrict] = useState(null)
  const [busy, setBusy] = useState(false)

  const load = () => {
    setLoading(true)
    vigilanciaAPI.getScopes()
      .then(r => setRows(r.data))
      .catch(() => toast.error('No se pudo cargar jurisdicciones'))
      .finally(() => setLoading(false))
  }
  useEffect(load, [])

  const grant = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      await vigilanciaAPI.grantScope({ user_sub: userSub.trim(), district_code: district.code })
      toast.success('Jurisdicción asignada')
      setUserSub(''); setDistrict(null)
      load()
    } catch (err) {
      toast.error(err.response?.data?.detail || 'No se pudo asignar')
    } finally { setBusy(false) }
  }

  const revoke = async (id) => {
    try {
      await vigilanciaAPI.revokeScope(id)
      toast.success('Jurisdicción revocada')
      setRows(rs => rs.filter(r => r.id !== id))
    } catch {
      toast.error('No se pudo revocar')
    }
  }

  // Agrupado por operador para lectura rápida de "quién cubre qué"
  const byUser = useMemo(() => rows.reduce((acc, r) => {
    (acc[r.user_sub] = acc[r.user_sub] || []).push(r)
    return acc
  }, {}), [rows])

  return (
    <div className="space-y-5">
      <form onSubmit={grant} className="glass rounded-xl p-4 border border-white/10 grid sm:grid-cols-[1fr_1fr_auto] gap-3">
        <input required value={userSub} onChange={e => setUserSub(e.target.value)}
          placeholder="user_sub del operador (sub del JWT)"
          className={inputCls} />
        <DistrictPicker value={district} onChange={setDistrict} />
        <button type="submit" disabled={busy || !district || !userSub.trim()}
          className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-primary-500/20 text-primary-300 border border-primary-500/40 text-sm font-medium hover:bg-primary-500/30 transition disabled:opacity-40">
          <Plus className="w-4 h-4" /> Asignar
        </button>
      </form>

      {loading ? <Spinner className="py-2" /> : (
        <div className="space-y-4">
          {Object.keys(byUser).length === 0 && (
            <p className="text-sm text-gray-500">Sin jurisdicciones asignadas — la autoridad no ve nada hasta tener al menos un distrito.</p>
          )}
          {Object.entries(byUser).map(([user, items]) => (
            <div key={user} className="glass rounded-xl p-4 border border-white/10">
              <p className="text-sm font-semibold text-white mb-2 flex items-center gap-2">
                <Shield className="w-4 h-4 text-accent-400" /> {user}
              </p>
              <ul className="space-y-1.5">
                {items.map(r => (
                  <li key={r.id} className="flex items-center justify-between text-sm">
                    <span className="text-gray-300 flex items-center gap-1.5">
                      <MapPin className="w-3.5 h-3.5 text-primary-400" />
                      {r.district_name || r.district_code}
                      <span className="text-gray-500 text-xs">({r.district_code})</span>
                    </span>
                    <button type="button" onClick={() => revoke(r.id)} title="Revocar"
                      className="p-1.5 text-gray-500 hover:text-red-400 transition">
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function AgreementsTab() {
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(true)
  const [form, setForm] = useState({ municipality_name: '', legal_basis: '' })
  const [district, setDistrict] = useState(null)
  const [busy, setBusy] = useState(false)

  const load = () => {
    setLoading(true)
    vigilanciaAPI.getAgreements()
      .then(r => setRows(r.data))
      .catch(() => toast.error('No se pudo cargar convenios'))
      .finally(() => setLoading(false))
  }
  useEffect(load, [])

  const create = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      await vigilanciaAPI.createAgreement({
        district_code: district.code,
        municipality_name: form.municipality_name.trim(),
        legal_basis: form.legal_basis.trim() || undefined,
      })
      toast.success('Convenio registrado')
      setForm({ municipality_name: '', legal_basis: '' }); setDistrict(null)
      load()
    } catch (err) {
      toast.error(err.response?.data?.detail || 'No se pudo crear el convenio')
    } finally { setBusy(false) }
  }

  return (
    <div className="space-y-5">
      <form onSubmit={create} className="glass rounded-xl p-4 border border-white/10 grid sm:grid-cols-3 gap-3">
        <DistrictPicker value={district} onChange={setDistrict} />
        <input required value={form.municipality_name}
          onChange={e => setForm(f => ({ ...f, municipality_name: e.target.value }))}
          placeholder="Municipalidad (razón social)" className={inputCls} />
        <input value={form.legal_basis}
          onChange={e => setForm(f => ({ ...f, legal_basis: e.target.value }))}
          placeholder="Base legal (ordenanza/convenio)" className={inputCls} />
        <button type="submit" disabled={busy || !district || form.municipality_name.trim().length < 3}
          className="sm:col-span-3 inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-primary-500/20 text-primary-300 border border-primary-500/40 text-sm font-medium hover:bg-primary-500/30 transition disabled:opacity-40">
          <Plus className="w-4 h-4" /> Registrar convenio
        </button>
      </form>

      {loading ? <Spinner className="py-2" /> : (
        <ul className="space-y-2">
          {rows.length === 0 && (
            <p className="text-sm text-gray-500">Sin convenios — el feed municipal solo fluye a distritos con convenio activo.</p>
          )}
          {rows.map(a => (
            <li key={a.id} className="glass rounded-xl p-4 border border-white/10 flex items-center justify-between">
              <div>
                <p className="text-sm font-semibold text-white flex items-center gap-2">
                  <Landmark className="w-4 h-4 text-primary-400" /> {a.municipality_name}
                </p>
                <p className="text-xs text-gray-400 mt-0.5">
                  {a.district_name || a.district_code}
                  {a.legal_basis && ` · ${a.legal_basis}`}
                </p>
              </div>
              <span className={`text-xs px-2 py-1 rounded ${
                a.status === 'active'
                  ? 'bg-green-500/15 text-green-300'
                  : 'bg-amber-500/15 text-amber-300'}`}>
                {a.status}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function AuthoritiesTab() {
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(true)
  const [form, setForm] = useState({ kind: 'pnp_comisaria', name: '', lat: '', lon: '', phone: '' })
  const [busy, setBusy] = useState(false)

  const load = () => {
    setLoading(true)
    vigilanciaAPI.getAuthorities()
      .then(r => setRows(r.data))
      .catch(() => toast.error('No se pudo cargar autoridades'))
      .finally(() => setLoading(false))
  }
  useEffect(load, [])

  const create = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      await vigilanciaAPI.createAuthority({
        kind: form.kind,
        name: form.name.trim(),
        lat: form.lat ? parseFloat(form.lat) : undefined,
        lon: form.lon ? parseFloat(form.lon) : undefined,
        contact_channels: form.phone.trim() ? { phone: form.phone.trim() } : undefined,
      })
      toast.success('Autoridad registrada')
      setForm({ kind: 'pnp_comisaria', name: '', lat: '', lon: '', phone: '' })
      load()
    } catch (err) {
      toast.error(err.response?.data?.detail || 'No se pudo registrar')
    } finally { setBusy(false) }
  }

  return (
    <div className="space-y-5">
      <form onSubmit={create} className="glass rounded-xl p-4 border border-white/10 grid sm:grid-cols-2 gap-3">
        <select value={form.kind} onChange={e => setForm(f => ({ ...f, kind: e.target.value }))} className={inputCls}>
          {AUTH_KINDS.map(k => <option key={k.v} value={k.v} className="bg-slate-900">{k.label}</option>)}
        </select>
        <input required value={form.name} onChange={e => setForm(f => ({ ...f, name: e.target.value }))}
          placeholder="Nombre (Comisaría de Miraflores)" className={inputCls} />
        <input value={form.lat} onChange={e => setForm(f => ({ ...f, lat: e.target.value }))}
          placeholder="Latitud (opcional)" className={inputCls} />
        <input value={form.lon} onChange={e => setForm(f => ({ ...f, lon: e.target.value }))}
          placeholder="Longitud (opcional)" className={inputCls} />
        <input value={form.phone} onChange={e => setForm(f => ({ ...f, phone: e.target.value }))}
          placeholder="Teléfono de contacto (opcional)" className={inputCls} />
        <button type="submit" disabled={busy || form.name.trim().length < 3}
          className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-primary-500/20 text-primary-300 border border-primary-500/40 text-sm font-medium hover:bg-primary-500/30 transition disabled:opacity-40">
          <Plus className="w-4 h-4" /> Registrar
        </button>
      </form>

      {loading ? <Spinner className="py-2" /> : (
        <ul className="space-y-2">
          {rows.length === 0 && (
            <p className="text-sm text-gray-500">Sin autoridades — /authorities/nearby/ no sugerirá destinos de derivación.</p>
          )}
          {rows.map(a => (
            <li key={a.id} className="glass rounded-xl p-4 border border-white/10 flex items-center justify-between">
              <div>
                <p className="text-sm font-semibold text-white flex items-center gap-2">
                  <Building2 className="w-4 h-4 text-accent-400" /> {a.name}
                </p>
                <p className="text-xs text-gray-400 mt-0.5">
                  {AUTH_KINDS.find(k => k.v === a.kind)?.label || a.kind}
                  {a.contact_channels?.phone && ` · ${a.contact_channels.phone}`}
                </p>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function AuditTab() {
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(true)
  const [q, setQ] = useState('')

  const load = () => {
    setLoading(true)
    vigilanciaAPI.getAuditLog(200)
      .then(r => setRows(r.data))
      .catch(() => toast.error('No se pudo cargar la bitácora'))
      .finally(() => setLoading(false))
  }
  useEffect(load, [])

  // Filtro local — el endpoint devuelve el log crudo reciente; el
  // filtro por actor/acción/recurso es de solo-lectura, no necesita API.
  const filtered = q.trim()
    ? rows.filter(r =>
        [r.actor, r.action, r.resource, r.resource_id]
          .filter(Boolean)
          .join(' ')
          .toLowerCase()
          .includes(q.trim().toLowerCase()))
    : rows

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3">
        <input value={q} onChange={e => setQ(e.target.value)}
          placeholder="Filtrar por actor, acción o recurso…"
          className={`${inputCls} flex-1`} />
        <button type="button" onClick={load} className="p-2 text-gray-400 hover:text-white" title="Actualizar">
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
        </button>
      </div>
      <p className="text-[11px] text-gray-500 flex items-center gap-1.5">
        <ScrollText className="w-3.5 h-3.5" />
        Bitácora de acciones sensibles (N7): exports de evidencia, live-view,
        revocaciones, resoluciones — solo lectura, append-only.
      </p>
      {loading ? <Spinner className="py-2" /> : (
        <ul className="space-y-1.5">
          {filtered.length === 0 && (
            <p className="text-sm text-gray-500">Sin entradas.</p>
          )}
          {filtered.map(a => (
            <li key={a.id} className="glass rounded-lg px-3 py-2 border border-white/10 flex items-center justify-between gap-3 text-xs">
              <div className="min-w-0 flex items-center gap-3">
                <span className="text-gray-500 w-32 shrink-0">{formatTime(a.ts)}</span>
                <span className="font-mono text-primary-300 truncate max-w-40" title={a.actor}>{a.actor}</span>
                <span className="text-gray-200 shrink-0">{a.action}</span>
                <span className="text-gray-500 truncate">{a.resource}{a.resource_id ? ` #${a.resource_id}` : ''}</span>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

const LEVEL_LABEL = {
  0: 'Sin perfil',
  1: 'Registrado',
  2: 'Teléfono ✓',
  3: 'Documento ✓',
}

// T100: cola de verificaciones (documentos) + directorio de usuarios.
// Los roles RBAC viven en identity-service — aquí se muestra el estado
// de dominio (nivel, suspensión, distritos) y las acciones de
// verificación/suspensión; la asignación de roles queda manual en
// identity hasta que exponga endpoints admin.
function RegistrationSwitch() {
  const [enabled, setEnabled] = useState(null)
  const [saving, setSaving] = useState(false)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let active = true
    authAPI.registrationStatus().then(({ data }) => {
      if (typeof data.enabled !== 'boolean') throw new Error()
      if (active) setEnabled(data.enabled)
    }).catch(() => { if (active) setFailed(true) })
    return () => { active = false }
  }, [])

  async function toggle() {
    setSaving(true)
    try {
      const { data } = await authAPI.setRegistration(!enabled)
      if (data.enabled !== !enabled) throw new Error()
      setEnabled(data.enabled)
      toast.success(data.enabled ? 'Registro abierto' : 'Registro cerrado')
    } catch {
      setFailed(true)
      toast.error('No se pudo confirmar el cambio. Recarga para verificarlo.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="flex items-center gap-4 rounded-2xl border border-white/10 bg-surface p-4">
      <div className="flex-1">
        <h2 className="font-semibold">Registro público</h2>
        <p className="text-sm text-zinc-400" aria-live="polite">
          {failed ? 'Estado desconocido. Recarga la página.' : saving ? 'Guardando…' :
            enabled === null ? 'Consultando…' : enabled ? 'Abierto. Se puede crear una cuenta por correo.' :
              'Cerrado. Se muestra el aviso del piloto.'}
        </p>
        <p className="text-xs text-zinc-400 mt-1">El alta con cámara sigue disponible.</p>
      </div>
      <button type="button" role="switch" aria-label="Registro público"
        aria-checked={enabled === true} disabled={failed || enabled === null || saving}
        onClick={toggle}
        className={`rounded-full w-12 h-7 p-1 shrink-0 disabled:opacity-50 ${enabled ? 'bg-primary-500' : 'bg-zinc-600'}`}>
        <span className={`block size-5 bg-white rounded-full transition-transform ${enabled ? 'translate-x-5' : ''}`} />
      </button>
    </section>
  )
}

function UsersTab() {
  const [verifs, setVerifs] = useState([])
  const [docs, setDocs] = useState([])
  const [users, setUsers] = useState([])
  const [loading, setLoading] = useState(true)
  const [q, setQ] = useState('')
  const [noteFor, setNoteFor] = useState({}) // {id: 'note'} para rechazos
  const [ocrFor, setOcrFor] = useState({})   // {id: 'texto'} resultado OCR
  const [busy, setBusy] = useState(null)

  const load = () => {
    setLoading(true)
    Promise.all([
      vigilanciaAPI.getVerifications({ status: 'pending' }),
      vigilanciaAPI.getVerifications({ status: 'all', kind: 'document' }).catch(() => ({ data: [] })),
      vigilanciaAPI.getUsers(q.trim() ? { q: q.trim() } : {}),
    ])
      .then(([pending, docs, dir]) => {
        setVerifs(pending.data)
        setUsers(dir.data)
        // historial documental reciente para contexto (no pending)
        setDocs(docs.data.filter(d => d.status !== 'pending').slice(0, 10))
      })
      .catch(() => toast.error('No se pudo cargar usuarios'))
      .finally(() => setLoading(false))
  }
  useEffect(load, []) // eslint-disable-line react-hooks/exhaustive-deps

  const review = async (v, decision) => {
    const note = (noteFor[v.id] || '').trim()
    if (decision === 'reject' && !note) {
      toast.error('El rechazo requiere una nota')
      return
    }
    setBusy(v.id)
    try {
      await vigilanciaAPI.reviewVerification(v.id, { decision, note: note || undefined })
      toast.success(decision === 'approve' ? 'Verificación aprobada' : 'Verificación rechazada')
      load()
    } catch (err) {
      toast.error(err.response?.data?.detail || 'No se pudo revisar')
    } finally { setBusy(null) }
  }

  const extract = async (v) => {
    setBusy(`ocr-${v.id}`)
    try {
      const r = await vigilanciaAPI.extractVerification(v.id)
      setOcrFor(o => ({ ...o, [v.id]: r.data.ocr_text }))
      toast.success('OCR extraído — revísalo antes de decidir')
    } catch (err) {
      toast.error(err.response?.data?.detail || 'OCR no disponible')
    } finally { setBusy(null) }
  }

  const toggleStatus = async (u) => {
    const next = u.status === 'suspended' ? 'active' : 'suspended'
    setBusy(`u-${u.sub}`)
    try {
      await vigilanciaAPI.setUserStatus(u.sub, next)
      toast.success(next === 'suspended' ? 'Cuenta suspendida' : 'Cuenta reactivada')
      load()
    } catch (err) {
      toast.error(err.response?.data?.detail || 'No se pudo cambiar el estado')
    } finally { setBusy(null) }
  }

  return (
    <div className="space-y-6">
      {/* Cola de verificaciones */}
      <section className="space-y-3">
        <h2 className="text-sm font-semibold text-gray-300 flex items-center gap-2">
          <FileSearch className="w-4 h-4 text-primary-400" />
          Verificaciones pendientes
          {verifs.length > 0 && (
            <span className="text-[11px] px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300">
              {verifs.length}
            </span>
          )}
        </h2>
        {loading ? <Spinner className="py-2" /> : verifs.length === 0 ? (
          <p className="text-sm text-gray-500">Sin verificaciones pendientes.</p>
        ) : (
          <ul className="space-y-2">
            {verifs.map(v => (
              <li key={v.id} className="glass rounded-xl p-4 border border-white/10 space-y-2">
                <div className="flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <p className="text-sm font-semibold text-white">
                      {v.kind === 'document' ? 'Documento' : 'Teléfono'} · {v.user_sub}
                    </p>
                    <p className="text-xs text-gray-400">
                      {v.payload?.doc_kind && `${v.payload.doc_kind} · `}
                      {v.requested_at ? formatTime(v.requested_at) : ''}
                      {v.document_key ? ' · con adjunto' : ''}
                    </p>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    {v.document_key && (
                      <button type="button" onClick={() => extract(v)} disabled={busy === `ocr-${v.id}`}
                        title="Extraer datos del documento (OCR)"
                        className="px-2.5 py-1.5 rounded-lg bg-accent-500/15 text-accent-300 border border-accent-500/30 text-xs hover:bg-accent-500/25 transition disabled:opacity-40">
                        {busy === `ocr-${v.id}` ? 'OCR…' : 'OCR'}
                      </button>
                    )}
                    <button type="button" onClick={() => review(v, 'approve')} disabled={busy === v.id}
                      title="Aprobar"
                      className="p-1.5 rounded-lg bg-green-500/15 text-green-300 border border-green-500/30 hover:bg-green-500/25 transition disabled:opacity-40">
                      <CheckCircle2 className="w-4 h-4" />
                    </button>
                    <button type="button" onClick={() => review(v, 'reject')} disabled={busy === v.id}
                      title="Rechazar"
                      className="p-1.5 rounded-lg bg-red-500/15 text-red-300 border border-red-500/30 hover:bg-red-500/25 transition disabled:opacity-40">
                      <XCircle className="w-4 h-4" />
                    </button>
                  </div>
                </div>
                {ocrFor[v.id] && (
                  <pre className="text-[11px] text-gray-300 bg-black/30 rounded-lg p-2.5 whitespace-pre-wrap max-h-32 overflow-y-auto">
                    {ocrFor[v.id]}
                  </pre>
                )}
                <input value={noteFor[v.id] || ''}
                  onChange={e => setNoteFor(n => ({ ...n, [v.id]: e.target.value }))}
                  placeholder="Nota (obligatoria para rechazar)"
                  className="w-full px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-xs text-white placeholder-gray-500 focus:border-primary-500 outline-none focusable" />
              </li>
            ))}
          </ul>
        )}
        {docs.length > 0 && (
          <details className="text-xs text-gray-500">
            <summary className="cursor-pointer hover:text-gray-300">Historial documental reciente ({docs.length})</summary>
            <ul className="mt-2 space-y-1">
              {docs.map(d => (
                <li key={d.id} className="flex gap-2">
                  <span className="text-gray-600">#{d.id}</span>
                  <span>{d.user_sub}</span>
                  <span className={d.status === 'approved' ? 'text-green-400' : 'text-red-400'}>{d.status}</span>
                  {d.review_note && <span className="text-gray-500">— {d.review_note}</span>}
                </li>
              ))}
            </ul>
          </details>
        )}
      </section>

      {/* Directorio de usuarios */}
      <section className="space-y-3">
        <div className="flex items-center gap-3">
          <h2 className="text-sm font-semibold text-gray-300 flex items-center gap-2">
            <Users className="w-4 h-4 text-primary-400" /> Directorio
          </h2>
          <input value={q} onChange={e => setQ(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && load()}
            placeholder="Buscar por email, teléfono, nombre o sub…"
            className={`${inputCls} flex-1`} />
          <button type="button" onClick={load} className="p-2 text-gray-400 hover:text-white" title="Actualizar">
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </div>
        {loading ? <Spinner className="py-2" /> : users.length === 0 ? (
          <p className="text-sm text-gray-500">Sin usuarios{q ? ' para esa búsqueda' : ''}.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-gray-500 border-b border-white/10">
                  <th className="py-2 pr-3">Usuario</th>
                  <th className="py-2 pr-3">Rol</th>
                  <th className="py-2 pr-3">Nivel</th>
                  <th className="py-2 pr-3">Estado</th>
                  <th className="py-2 pr-3">Sitios</th>
                  <th className="py-2 pr-3">Cámaras</th>
                  <th className="py-2 pr-3">Distritos</th>
                  <th className="py-2" />
                </tr>
              </thead>
              <tbody>
                {users.map(u => (
                  <tr key={u.sub} className="border-b border-white/5">
                    <td className="py-2.5 pr-3">
                      <p className="text-white font-medium truncate max-w-48" title={u.email || u.sub}>
                        {u.display_name || u.email || u.sub}
                      </p>
                      <p className="text-[11px] text-gray-500 font-mono truncate max-w-48">{u.sub}</p>
                    </td>
                    <td className="py-2.5 pr-3">
                      <div className="flex flex-wrap gap-1 max-w-52">
                        {roleChips(u.organizations).length ? roleChips(u.organizations).map(c => (
                          <span key={`${c.role}|${c.org || ''}`} title={c.org ? `${c.label} en ${c.org}` : c.label}
                            className={`text-[10px] px-2 py-0.5 rounded-full border whitespace-nowrap ${roleChipCls(c.role)}`}>
                            {c.label}{c.org ? ` · ${c.org}` : ''}
                          </span>
                        )) : <span className="text-xs text-gray-500">—</span>}
                      </div>
                    </td>
                    <td className="py-2.5 pr-3">
                      <span className={`text-xs px-2 py-0.5 rounded ${
                        u.verification_level >= 3 ? 'bg-green-500/15 text-green-300'
                        : u.verification_level === 2 ? 'bg-accent-500/15 text-accent-300'
                        : 'bg-white/5 text-gray-400'}`}>
                        {LEVEL_LABEL[u.verification_level] || '—'}
                      </span>
                      {u.pending_verification && (
                        <span className="ml-1 text-[10px] text-amber-400">pendiente</span>
                      )}
                    </td>
                    <td className="py-2.5 pr-3">
                      <span className={`text-xs px-2 py-0.5 rounded ${
                        u.status === 'suspended' ? 'bg-red-500/15 text-red-300' : 'bg-green-500/15 text-green-300'}`}>
                        {u.status === 'suspended' ? 'suspendido' : 'activo'}
                      </span>
                    </td>
                    <td className="py-2.5 pr-3 text-gray-300">{u.sites}</td>
                    <td className="py-2.5 pr-3 text-gray-300">{u.cameras}</td>
                    <td className="py-2.5 pr-3 text-gray-400 text-xs">
                      {u.districts.length ? u.districts.join(', ') : '—'}
                    </td>
                    <td className="py-2.5 text-right">
                      <button type="button" onClick={() => toggleStatus(u)} disabled={busy === `u-${u.sub}`}
                        title={u.status === 'suspended' ? 'Reactivar' : 'Suspender'}
                        className={`p-1.5 rounded-lg border transition disabled:opacity-40 ${
                          u.status === 'suspended'
                            ? 'bg-green-500/10 text-green-300 border-green-500/30 hover:bg-green-500/20'
                            : 'bg-red-500/10 text-red-300 border-red-500/30 hover:bg-red-500/20'}`}>
                        {u.status === 'suspended' ? <UserCheck className="w-4 h-4" /> : <Ban className="w-4 h-4" />}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  )
}

// Consola de plataforma: usuarios/verificaciones, jurisdicciones de
// autoridad, convenios municipales y autoridades de derivación —
// antes solo gestionables por SQL.
export default function Admin() {
  const [ready, setReady] = useState(false)
  const { token } = useStore()
  const [tab, setTab] = useState('users')
  const isPlatform = isPlatformToken(token)

  useEffect(() => {
    waitForSession().then(() => setReady(true))
  }, [])

  if (!ready) return <Spinner className="py-10" />
  if (!token) return <Navigate to="/login" state={{ fromAdmin: true }} replace />
  if (!isPlatform) {
    return (
      <div className="min-h-screen bg-slate-950 text-white flex items-center justify-center p-6">
        <div className="text-center max-w-sm">
          <Shield className="w-12 h-12 text-red-400 mx-auto mb-3" />
          <h1 className="text-xl font-bold">Solo plataforma</h1>
          <p className="text-sm text-gray-400 mt-2">
            La consola administra jurisdicciones y convenios — requiere un
            rol de plataforma, no de autoridad municipal.
          </p>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-slate-950 text-white">
      <IntranetNavbar />
      <div className="max-w-4xl mx-auto px-4 pt-28 pb-24 space-y-5">
        <div className="flex items-center justify-between">
          <h1 className="text-2xl font-bold flex items-center gap-2">
            <Shield className="w-6 h-6 text-primary-400" /> Administración
          </h1>
          <button type="button" onClick={() => window.location.reload()} className="p-2 text-gray-400 hover:text-white" title="Recargar">
            <RefreshCw className="w-4 h-4" />
          </button>
        </div>

        <div className="flex flex-wrap border-b border-white/10 gap-1">
          {[['users', 'Usuarios'], ['scopes', 'Jurisdicciones'], ['agreements', 'Convenios'], ['authorities', 'Autoridades'], ['audit', 'Bitácora'], ['appeals', 'Apelaciones'], ['contacts', 'Contactos y soporte']].map(([k, label]) => (
            <button key={k} type="button" onClick={() => setTab(k)}
              className={`px-4 py-2 text-sm font-medium rounded-t-lg transition ${
                tab === k
                  ? 'text-primary-300 bg-white/5 border-b-2 border-primary-400'
                  : 'text-gray-400 hover:text-gray-200'}`}>
              {label}
            </button>
          ))}
        </div>

        {tab === 'users' && isRegistrationAdmin(token) && <RegistrationSwitch />}
        {tab === 'users' && <UsersTab />}
        {tab === 'scopes' && <ScopesTab />}
        {tab === 'agreements' && <AgreementsTab />}
        {tab === 'authorities' && <AuthoritiesTab />}
        {tab === 'audit' && <AuditTab />}
        {tab === 'appeals' && <ReportAppealQueue />}
        {tab === 'contacts' && <ContactInbox key={decodeJwt(token)?.sub} />}
      </div>
    </div>
  )
}
