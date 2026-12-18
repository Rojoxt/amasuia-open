import Brand from '../components/Brand'
import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { CheckCircle2, XCircle } from 'lucide-react'
import { authAPI } from '../services/api'
import { authErrorMessage } from '../lib/authErrors'

// /verificar?token=… — destino del enlace del correo de verificación
export default function VerificarEmail() {
  const [params] = useSearchParams()
  const [state, setState] = useState({ status: 'loading', message: '' })

  useEffect(() => {
    const token = params.get('token')
    if (!token) {
      setState({ status: 'error', message: 'Falta el token del enlace' })
      return
    }
    authAPI.verifyEmail(token)
      .then(() => setState({ status: 'ok', message: '' }))
      .catch(e => setState({ status: 'error', message: authErrorMessage(e, 'No se pudo verificar') }))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  return (
    <div className="min-h-dvh bg-canvas flex items-center justify-center px-4 py-8 text-white">
      <div className="max-w-md w-full">
        <div className="text-center mb-5">
          <h1><Brand className="w-60 max-w-full mx-auto" /></h1>
        </div>
        <div className="bg-surface rounded-2xl p-5 sm:p-6 border border-white/10 text-center space-y-4">
          {state.status === 'loading' && <p className="text-gray-300">Verificando tu correo…</p>}
          {state.status === 'ok' && (
            <>
              <CheckCircle2 className="w-14 h-14 text-green-400 mx-auto" />
              <h2 className="text-2xl font-bold">Correo verificado</h2>
              <p className="text-sm text-gray-300">Tu cuenta está activa — ya puedes iniciar sesión.</p>
              <Link to="/login" className="inline-block text-primary-400 hover:text-primary-300 text-sm transition">
                Iniciar sesión
              </Link>
            </>
          )}
          {state.status === 'error' && (
            <>
              <XCircle className="w-14 h-14 text-red-400 mx-auto" />
              <h2 className="text-2xl font-bold">No se pudo verificar</h2>
              <p className="text-sm text-gray-300">{state.message}</p>
              <Link to="/login" className="inline-block text-primary-400 hover:text-primary-300 text-sm transition">
                Ir a iniciar sesión
              </Link>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
