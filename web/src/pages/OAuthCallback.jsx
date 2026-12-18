import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Loader2, XCircle } from 'lucide-react'
import toast from 'react-hot-toast'
import Brand from '../components/Brand'
import api, { authAPI } from '../services/api'
import { isStaffToken } from '../lib/jwt'
import { authErrorMessage } from '../lib/authErrors'
import useStore from '../store/useStore'

// Callback del OAuth de identity-service: los tokens llegan en el
// fragment (#access_token=…&refresh_token=…&email=…) — se leen una
// vez y el hash se limpia para no dejarlos en history.
export default function OAuthCallback() {
  const navigate = useNavigate()
  const { setToken, setUser } = useStore()
  const [error, setError] = useState('')

  useEffect(() => {
    const params = new URLSearchParams(window.location.hash.slice(1))
    const accessToken = params.get('access_token')
    const refreshToken = params.get('refresh_token')
    const email = params.get('email')
    const errorCode = params.get('error')
    // Limpia el hash antes de cualquier re-render — los tokens no
    // deben quedar en history ni en el DOM.
    window.history.replaceState(
      null, '', window.location.pathname + window.location.search
    )

    if (errorCode || !accessToken) {
      setError(
        authErrorMessage(
          { response: { data: { detail: { error: errorCode } } } },
          params.get('message') || 'No se pudo completar el acceso con Google'
        )
      )
      return
    }

    let cancelled = false
    ;(async () => {
      // Canjea el refresh del fragment por la cookie HttpOnly
      // `amasuia_rt` (X-Auth-Mode: cookie) — identity rota el par (RTR)
      // y la sesión sobrevive a un refresh de página. Sin esto el token
      // vivía solo en memoria y F5 cerraba la sesión.
      let token = accessToken
      if (refreshToken) {
        try {
          const { data } = await api.post(
            '/public/auth/refresh/',
            { refresh_token: refreshToken },
            { headers: { 'X-Auth-Mode': 'cookie' } }
          )
          if (data?.access_token) token = data.access_token
        } catch { /* sesión solo en memoria esta vez — no bloquear */ }
      }
      if (cancelled) return
      setToken(token)
      // Espejo de email en user_profiles — best-effort: si el endpoint
      // aún no existe en el API, el email del fragment queda en el store.
      authAPI.oauthSession({ access_token: token, email }).catch(() => {})
      authAPI.getProfile()
        .then(r => setUser({ ...(r.data || {}), email: r.data?.email || email }))
        .catch(() => setUser({ email }))

      const next = new URLSearchParams(window.location.search).get('next')
      const dest = next && next.startsWith('/') && !next.startsWith('//')
        ? next : '/mi-cuenta'
      toast.success('Sesión iniciada correctamente')
      navigate(isStaffToken(token) ? '/dashboard' : dest, { replace: true })
    })()
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  return (
    <div className="min-h-dvh bg-canvas flex items-center justify-center px-4 py-8 text-white">
      <div className="max-w-md w-full text-center">
        <h1><Brand className="w-60 max-w-full mx-auto mb-6" /></h1>
        {error ? (
          <div className="bg-surface rounded-2xl p-6 border border-white/10">
            <XCircle className="w-10 h-10 text-red-400 mx-auto mb-3" />
            <p className="text-gray-300 mb-4">{error}</p>
            <Link to="/login" className="text-primary-400 hover:text-primary-300 transition">
              Volver a iniciar sesión
            </Link>
          </div>
        ) : (
          <Loader2 className="w-8 h-8 text-primary-400 animate-spin mx-auto" />
        )}
      </div>
    </div>
  )
}
