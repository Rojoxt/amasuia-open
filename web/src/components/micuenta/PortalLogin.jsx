import { Shield } from 'lucide-react'

// Login del portal ciudadano (cuando no hay token en la sesión).
export default function PortalLogin({ loginForm, setLoginForm, loading, onSubmit }) {
  return (
    <div className="min-h-screen bg-linear-to-br from-slate-950 via-slate-900 to-slate-950 flex items-center justify-center p-4 text-white">
      <div className="max-w-md w-full glass rounded-2xl p-8 border border-white/10">
        <div className="text-center mb-6">
          <div className="inline-flex items-center justify-center w-14 h-14 rounded-xl bg-linear-to-br from-primary-500 to-accent-500 mb-3 alert-glow">
            <Shield className="w-7 h-7 text-white" />
          </div>
          <h1 className="text-2xl font-bold">Portal Ciudadano</h1>
          <p className="text-gray-400 text-sm mt-1">Registra tus cámaras en la red AmasuIA</p>
        </div>
        <form onSubmit={onSubmit} className="space-y-4">
          <input type="email" required placeholder="Correo electrónico"
            value={loginForm.email} onChange={e => setLoginForm({ ...loginForm, email: e.target.value })}
            className="w-full px-4 py-3 rounded-lg bg-white/5 border border-white/10 text-white placeholder-gray-500 focus:border-primary-500 outline-none focusable" />
          <input type="password" required placeholder="Contraseña"
            value={loginForm.password} onChange={e => setLoginForm({ ...loginForm, password: e.target.value })}
            className="w-full px-4 py-3 rounded-lg bg-white/5 border border-white/10 text-white placeholder-gray-500 focus:border-primary-500 outline-none focusable" />
          <button type="submit" disabled={loading}
            className="w-full bg-linear-to-r from-primary-500 to-accent-500 text-white font-semibold py-3 rounded-full hover:shadow-lg hover:shadow-primary-500/40 transition disabled:opacity-50">
            {loading ? 'Ingresando...' : 'Ingresar'}
          </button>
        </form>
      </div>
    </div>
  )
}
