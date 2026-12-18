import { useState } from 'react'
import { Lock } from 'lucide-react'
import toast from 'react-hot-toast'

import { authAPI } from '../services/api'
import { authErrorMessage } from '../lib/authErrors'

// Cambio de contraseña — vive en /perfil (el usuario lo asocia a su
// cuenta, no a "ajustes"). Al guardar, identity revoca las demás
// sesiones automáticamente.
export default function ChangePassword() {
  const [pwd, setPwd] = useState({ current: '', next: '', confirm: '' })
  const [busy, setBusy] = useState(false)

  const changePassword = async (e) => {
    e.preventDefault()
    if (pwd.next !== pwd.confirm) {
      toast.error('Las contraseñas nuevas no coinciden')
      return
    }
    setBusy(true)
    try {
      await authAPI.passwordChange({
        current_password: pwd.current,
        new_password: pwd.next,
        revoke_other_sessions: true,
      })
      toast.success('Contraseña actualizada — se cerraron tus otras sesiones')
      setPwd({ current: '', next: '', confirm: '' })
    } catch (err) {
      toast.error(authErrorMessage(err, 'No se pudo cambiar la contraseña'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="glass rounded-2xl p-6 border border-white/10">
      <h2 className="text-lg font-semibold mb-4 flex items-center gap-2">
        <Lock className="w-5 h-5 text-primary-400" /> Cambiar contraseña
      </h2>
      <form onSubmit={changePassword} className="grid sm:grid-cols-4 gap-3">
        <input type="password" required placeholder="Contraseña actual" value={pwd.current}
          onChange={e => setPwd({ ...pwd, current: e.target.value })}
          className="px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-white placeholder-gray-500 focus:border-primary-500 outline-none focusable" />
        <input type="password" required minLength={8} placeholder="Nueva" value={pwd.next}
          onChange={e => setPwd({ ...pwd, next: e.target.value })}
          className="px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-white placeholder-gray-500 focus:border-primary-500 outline-none focusable" />
        <input type="password" required placeholder="Confirmar nueva" value={pwd.confirm}
          onChange={e => setPwd({ ...pwd, confirm: e.target.value })}
          className="px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-white placeholder-gray-500 focus:border-primary-500 outline-none focusable" />
        <button type="submit" disabled={busy}
          className="bg-linear-to-r from-primary-500 to-accent-500 text-white font-medium py-2 rounded-full text-sm disabled:opacity-50">
          {busy ? 'Guardando…' : 'Cambiar contraseña'}
        </button>
      </form>
    </div>
  )
}
