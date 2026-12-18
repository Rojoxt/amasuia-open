import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { Copy, Gift, Share2, Users } from 'lucide-react'
import { vigilanciaAPI } from '../../services/api'

const inputCls = 'w-full px-3 py-2 rounded-lg bg-white/5 border border-white/10 text-sm text-white placeholder-gray-500 focus:border-primary-500 outline-none focusable'

// Referidos (R44/T105): el vecino comparte su código por WhatsApp —
// referrals-service despacha las invitaciones vía comms-gateway.
// Fail-soft: si el servicio no está configurado, el panel se oculta.
export default function ReferralsPanel() {
  const [data, setData] = useState(null)
  const [rewards, setRewards] = useState([])
  const [contacts, setContacts] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    vigilanciaAPI.getMyReferrals()
      .then(r => setData(r.data))
      .catch(() => setData({ enabled: false }))
    vigilanciaAPI.getMyReferralRewards()
      .then(r => setRewards(r.data?.items || []))
      .catch(() => {})
  }, [])

  if (!data?.enabled) return null

  const copyLink = async () => {
    try {
      await navigator.clipboard.writeText(data.link)
      toast.success('Link copiado')
    } catch {
      toast.error('No se pudo copiar')
    }
  }

  const shareWhatsApp = () => {
    const msg = `Te invito a AmasuIA — cámaras vecinales con evidencia verificable. Regístrate con mi código ${data.code}: ${data.link}`
    window.open(`https://wa.me/?text=${encodeURIComponent(msg)}`, '_blank')
  }

  const sendInvites = async () => {
    const list = contacts.split(/[\s,;]+/).map(c => c.trim()).filter(Boolean)
    if (!list.length) return toast.error('Ingresa al menos un contacto')
    setBusy(true)
    try {
      await vigilanciaAPI.createReferralInvites({ channel: 'whatsapp', contacts: list })
      toast.success(`${list.length} invitación(es) enviada(s)`)
      setContacts('')
    } catch (e) {
      toast.error(e?.response?.data?.detail || 'No se pudieron enviar las invitaciones')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="glass rounded-2xl p-5 border border-white/10">
      <div className="flex items-center gap-2 mb-1">
        <Gift className="w-5 h-5 text-primary-400" />
        <h3 className="font-semibold text-white">Invita a tus vecinos</h3>
      </div>
      <p className="text-sm text-gray-400 mb-4">
        Comparte tu código — cuando un vecino se registre con él, ambos ganan.
      </p>

      <div className="flex items-center gap-2 mb-4">
        <code className="flex-1 px-3 py-2 rounded-lg bg-white/5 border border-white/10 text-sm text-primary-300 font-mono">
          {data.code}
        </code>
        <button onClick={copyLink}
          className="p-2 rounded-lg bg-white/5 border border-white/10 hover:border-primary-500/50 transition"
          title="Copiar link">
          <Copy className="w-4 h-4 text-gray-300" />
        </button>
        <button onClick={shareWhatsApp}
          className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-primary-600/80 hover:bg-primary-600 text-sm text-white transition">
          <Share2 className="w-4 h-4" /> Compartir
        </button>
      </div>

      <div className="flex gap-2">
        <input value={contacts} onChange={e => setContacts(e.target.value)}
          placeholder="Teléfonos separados por coma (+51…)"
          className={inputCls} />
        <button onClick={sendInvites} disabled={busy}
          className="px-4 py-2 rounded-lg bg-white/10 hover:bg-white/15 border border-white/10 text-sm text-white transition disabled:opacity-50 whitespace-nowrap">
          {busy ? 'Enviando…' : 'Invitar'}
        </button>
      </div>
      <p className="text-xs text-gray-500 mt-2">
        Enviaremos la invitación por WhatsApp a cada número (máx. 20 por envío).
      </p>

      {(data.stats?.invited > 0 || rewards.length > 0) && (
        <div className="mt-4 pt-4 border-t border-white/10 flex items-center gap-4 text-sm">
          <span className="flex items-center gap-1.5 text-gray-300">
            <Users className="w-4 h-4 text-primary-400" />
            {data.stats.invited} invitado(s)
          </span>
          <span className="flex items-center gap-1.5 text-gray-300">
            <Gift className="w-4 h-4 text-amber-400" />
            {rewards.length} recompensa(s)
          </span>
        </div>
      )}
    </div>
  )
}
