import Brand from '../components/Brand'
import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { AlertCircle } from 'lucide-react'
import toast from 'react-hot-toast'
import { authAPI } from '../services/api'
import GoogleButton from '../components/GoogleButton'
import { evidenceLinkDestination } from '../lib/e2eLink'
import { isPlatformToken, isStaffToken } from '../lib/jwt'
import useStore from '../store/useStore'

export default function Login() {
  const navigate = useNavigate()
  const { hash, state } = useLocation()
  const { setToken, setRefreshToken, setUser } = useStore()
  const [loading, setLoading] = useState(false)
  const [credentials, setCredentials] = useState({
    username: '',
    password: ''
  })

  const handleSubmit = async (e) => {
    e.preventDefault()
    setLoading(true)

    try {
      const response = await authAPI.login({
        email: credentials.username,
        password: credentials.password,
      })
      const { access_token, refresh_token } = response.data

      setToken(access_token)
      if (refresh_token) setRefreshToken(refresh_token)

      // Perfil desde claims JWT (amasuia-api /public/auth/profile/)
      try {
        const profile = await authAPI.getProfile()
        setUser(profile.data)
      } catch {
        setUser({ username: credentials.username })
      }

      toast.success('Sesión iniciada correctamente')
      // Staff (producto 'amasuia' en el JWT) → dashboard operativo;
      // ciudadanía registrada → portal de sus cámaras.
      if (state?.fromAdmin && isPlatformToken(access_token)) {
        navigate('/admin', { replace: true })
        return
      }
      navigate(isStaffToken(access_token) ? '/dashboard'
        : evidenceLinkDestination(hash) || '/mi-cuenta')
    } catch (error) {
      toast.error('Credenciales inválidas')
      // No loguear el objeto axios completo: puede arrastrar el body
      // de la respuesta (datos del intento de login).
      console.error('Login error:', error.response?.status ?? error.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-dvh bg-canvas flex items-center justify-center px-4 py-6 text-white">
      <div className="max-w-lg w-full">
        {/* Logo */}
        <div className="text-center mb-4">
          <h1><Brand className="w-48 max-w-full mx-auto mb-1.5" /></h1>
          <p className="text-sm text-gray-400">Vigilancia ciudadana inteligente</p>
        </div>

        {/* Login Form */}
        <div className="bg-surface rounded-2xl p-5 sm:p-6 border border-white/10">
          <h2 className="text-2xl font-bold mb-4">
            Iniciar Sesión
          </h2>

          <form onSubmit={handleSubmit} className="space-y-3.5">
            <div>
              <label htmlFor="username" className="block text-sm font-medium text-gray-300 mb-2">
                Usuario
              </label>
              <input
                id="username"
                type="text"
                required
                value={credentials.username}
                onChange={(e) => setCredentials({ ...credentials, username: e.target.value })}
                className="w-full px-4 py-3 rounded-lg bg-white/5 border border-white/10 text-white placeholder-zinc-400 focus:border-primary-500 outline-none focusable transition"
                placeholder="tu@correo.com"
              />
            </div>

            <div>
              <label htmlFor="password" className="block text-sm font-medium text-gray-300 mb-2">
                Contraseña
              </label>
              <input
                id="password"
                type="password"
                required
                value={credentials.password}
                onChange={(e) => setCredentials({ ...credentials, password: e.target.value })}
                className="w-full px-4 py-3 rounded-lg bg-white/5 border border-white/10 text-white placeholder-zinc-400 focus:border-primary-500 outline-none focusable transition"
                placeholder="••••••••"
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full bg-linear-to-r from-primary-500 to-accent-500 text-white font-semibold py-3 px-4 rounded-full hover:shadow-lg hover:shadow-primary-500/40 transition disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {loading ? 'Iniciando sesión...' : 'Ingresar'}
            </button>
          </form>

          <div className="flex items-center gap-3 mt-3.5">
            <span className="flex-1 h-px bg-white/10" />
            <span className="text-xs text-gray-500">o</span>
            <span className="flex-1 h-px bg-white/10" />
          </div>
          <div className="mt-3.5">
            <GoogleButton />
          </div>

          <div className="mt-3.5 flex flex-wrap gap-2 items-center justify-between text-sm">
            <Link to="/recuperar" className="text-primary-400 hover:text-primary-300 transition">
              ¿Olvidaste tu contraseña?
            </Link>
            <Link to="/registro" className="text-primary-400 hover:text-primary-300 transition">
              Crear cuenta
            </Link>
          </div>

          {/* Info */}
          <div className="mt-3.5 p-3 rounded-lg bg-white/5 border border-white/10 flex items-start">
            <AlertCircle className="w-5 h-5 text-primary-400 mt-0.5 mr-3 shrink-0" />
            <div className="text-sm text-gray-300">
              <p className="font-medium mb-1 text-white">Acceso con cuenta registrada</p>
              <p>Personal policial/municipal va al centro de operaciones; la ciudadanía registrada entra a su portal de cámaras.</p>
            </div>
          </div>
        </div>

        {/* Footer */}
        <p className="text-center text-zinc-400 text-xs mt-3 px-6">
          AmasuIA — las cámaras que ya existen, una sola red de inteligencia
        </p>
      </div>
    </div>
  )
}
