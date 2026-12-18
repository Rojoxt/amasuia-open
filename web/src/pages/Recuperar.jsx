import Brand from '../components/Brand'
import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { MailCheck, KeyRound } from 'lucide-react'
import toast from 'react-hot-toast'
import { authAPI } from '../services/api'
import { authErrorMessage } from '../lib/authErrors'
import PasswordRules from '../components/PasswordRules'
import PasswordField from '../components/PasswordField'
import { passwordMeetsRules } from '../lib/passwordRules'

const PASSWORD_RULES_LABELS = {
  length: 'Mínimo 8 caracteres',
  upper: 'Una mayúscula',
  lower: 'Una minúscula',
  digit: 'Un número',
  symbol: 'Un símbolo (!@#$…)',
}

// /recuperar           → pide el correo, identity envía el enlace
// /recuperar?token=…   → formulario de nueva contraseña (enlace del correo)
export default function Recuperar() {
  const [params] = useSearchParams()
  const token = params.get('token')
  const navigate = useNavigate()

  const [email, setEmail] = useState('')
  const [passwords, setPasswords] = useState({ pwd: '', confirm: '' })
  const [loading, setLoading] = useState(false)
  const [sent, setSent] = useState(false)

  const requestReset = async (e) => {
    e.preventDefault()
    setLoading(true)
    try {
      await authAPI.passwordReset(email)
      setSent(true)
    } catch (error) {
      toast.error(authErrorMessage(error))
    } finally {
      setLoading(false)
    }
  }

  const confirmReset = async (e) => {
    e.preventDefault()
    if (passwords.pwd !== passwords.confirm) {
      toast.error('Las contraseñas no coinciden')
      return
    }
    setLoading(true)
    try {
      await authAPI.passwordResetConfirm(token, passwords.pwd)
      toast.success('Contraseña actualizada — inicia sesión')
      navigate('/login')
    } catch (error) {
      toast.error(authErrorMessage(error, 'No se pudo actualizar la contraseña'))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-dvh bg-canvas flex items-center justify-center px-4 py-6 text-white">
      <div className="max-w-lg w-full">
        <div className="text-center mb-5">
          <h1><Brand className="w-48 max-w-full mx-auto" /></h1>
        </div>

        <div className="bg-surface rounded-2xl p-5 sm:p-6 border border-white/10">
          {token ? (
            <>
              <h2 className="text-2xl font-bold mb-2 flex items-center gap-2">
                <KeyRound className="w-6 h-6 text-primary-400" /> Nueva contraseña
              </h2>
              <p className="text-sm text-gray-400 mb-6">Elige una contraseña nueva para tu cuenta.</p>
              <form onSubmit={confirmReset} className="space-y-5">
                <div>
                  <PasswordField required minLength={8} value={passwords.pwd}
                    onChange={e => setPasswords({ ...passwords, pwd: e.target.value })}
                    className="w-full px-4 py-3 rounded-lg bg-white/5 border border-white/10 text-white placeholder-zinc-400 focus:border-primary-500 outline-none focusable transition"
                    placeholder="Nueva contraseña" />
                  {passwords.pwd && <PasswordRules password={passwords.pwd} labels={PASSWORD_RULES_LABELS} />}
                </div>
                <div>
                  <PasswordField required value={passwords.confirm}
                    onChange={e => setPasswords({ ...passwords, confirm: e.target.value })}
                    className="w-full px-4 py-3 rounded-lg bg-white/5 border border-white/10 text-white placeholder-zinc-400 focus:border-primary-500 outline-none focusable transition"
                    placeholder="Confirmar contraseña" />
                  {passwords.confirm && passwords.confirm !== passwords.pwd && (
                    <p role="alert" className="mt-1 text-xs text-primary-300">Las contraseñas no coinciden</p>
                  )}
                </div>
                <button type="submit" disabled={loading || !passwordMeetsRules(passwords.pwd) || passwords.pwd !== passwords.confirm}
                  className="w-full bg-linear-to-r from-primary-500 to-accent-500 text-white font-semibold py-3 rounded-full hover:shadow-lg hover:shadow-primary-500/40 transition disabled:opacity-50">
                  {loading ? 'Actualizando…' : 'Cambiar contraseña'}
                </button>
              </form>
            </>
          ) : sent ? (
            <div className="text-center space-y-4">
              <MailCheck className="w-14 h-14 text-green-400 mx-auto" />
              <h2 className="text-2xl font-bold">Revisa tu correo</h2>
              <p className="text-sm text-gray-300">
                Si <span className="text-white font-medium">{email}</span> está registrado,
                te enviamos un enlace para restablecer tu contraseña.
              </p>
              <Link to="/login" className="inline-block text-primary-400 hover:text-primary-300 text-sm transition">
                Volver a iniciar sesión
              </Link>
            </div>
          ) : (
            <>
              <h2 className="text-2xl font-bold mb-2">Recuperar contraseña</h2>
              <p className="text-sm text-gray-400 mb-6">Te enviaremos un enlace de restablecimiento a tu correo.</p>
              <form onSubmit={requestReset} className="space-y-5">
                <input type="email" required value={email}
                  onChange={e => setEmail(e.target.value)}
                  className="w-full px-4 py-3 rounded-lg bg-white/5 border border-white/10 text-white placeholder-zinc-400 focus:border-primary-500 outline-none focusable transition"
                  placeholder="tu@correo.com" />
                <button type="submit" disabled={loading}
                  className="w-full bg-linear-to-r from-primary-500 to-accent-500 text-white font-semibold py-3 rounded-full hover:shadow-lg hover:shadow-primary-500/40 transition disabled:opacity-50">
                  {loading ? 'Enviando…' : 'Enviar enlace'}
                </button>
              </form>
              <p className="mt-4 text-center text-sm">
                <Link to="/login" className="text-primary-400 hover:text-primary-300 transition">
                  Volver a iniciar sesión
                </Link>
              </p>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
