import { useState } from 'react'
import { assistantApi } from '../../services/assistantApi'
import { peruvianMobile } from '../../lib/reportPhone'

export default function ReportPhone({ sid, report }) {
  const [phone, setPhone] = useState('')
  const [channel, setChannel] = useState('whatsapp')
  const [sent, setSent] = useState(null)
  const [code, setCode] = useState('')
  const [verified, setVerified] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const done = verified || (report.phone_verified_at && report)
  if (done) return <p role="status" className="text-sm text-emerald-300">
    Teléfono terminado en {done.phone_last4} verificado para {report.folio}.
  </p>

  async function submit(event) {
    event.preventDefault()
    if (busy) return
    setBusy(true)
    setError('')
    try {
      if (sent) {
        const { data } = await assistantApi.confirmReportCode(sid, report.folio, code)
        if (!data.phone_verified_at) throw new Error()
        setVerified(data)
        setPhone('')
      } else {
        const { data } = await assistantApi.requestReportCode(sid, report.folio, phone, channel)
        if (data.status !== 'pending') throw new Error()
        setSent(data)
      }
    } catch (e) {
      const status = e.response?.status
      if (status === 410) setSent(null)
      setError({
        400: 'Código inválido. Revísalo e intenta otra vez.',
        409: 'Este folio ya fue verificado. Vuelve a abrir el chat.',
        410: 'El código venció. Solicita uno nuevo.',
        429: 'Demasiados intentos. Espera antes de volver a probar.',
      }[status] || 'No se pudo verificar el teléfono. Tu folio sigue guardado.')
    } finally {
      setCode('')
      setBusy(false)
    }
  }

  return <form onSubmit={submit} className="space-y-2 rounded-xl border border-slate-700 bg-slate-900 p-3 text-sm">
    <p className="font-semibold">Verifica tu teléfono para {report.folio}</p>
    <p className="text-slate-300">Esta verificación solo vale para este reporte. No escribas el código en el chat.</p>
    <fieldset disabled={busy} className="flex flex-wrap gap-2">
      {sent ? <>
        <p className="w-full">Código enviado al número terminado en {sent.last4}. Vence en {sent.expires_in / 60} minutos.</p>
        <input required inputMode="numeric" autoComplete="one-time-code" aria-label="Código de seis dígitos"
          className="w-40 rounded bg-slate-800 p-2" placeholder="6 dígitos" pattern="[0-9]{6}"
          maxLength={6} value={code} onChange={e => setCode(e.target.value.replace(/\D/g, ''))} />
      </> : <>
        <label className="flex items-center gap-1">+51
          <input required type="tel" autoComplete="tel-national" aria-label="Celular peruano"
            className="w-32 rounded bg-slate-800 p-2" placeholder="9 dígitos" pattern="9[0-9]{8}"
            value={phone} onChange={e => setPhone(peruvianMobile(e.target.value))} />
        </label>
        <select aria-label="Canal de verificación" className="rounded bg-slate-800 p-2"
          value={channel} onChange={e => setChannel(e.target.value)}>
          <option value="whatsapp">WhatsApp</option><option value="sms">SMS</option>
        </select>
      </>}
      <button className="rounded bg-red-600 px-3 py-2" type="submit">
        {busy ? 'Procesando…' : sent ? 'Verificar código' : 'Enviar código'}
      </button>
      {sent && <button className="underline" type="button"
        onClick={() => { setSent(null); setCode(''); setError('') }}>Cambiar número o reenviar</button>}
    </fieldset>
    {error && <p role="alert" className="text-red-300">{error}</p>}
  </form>
}
