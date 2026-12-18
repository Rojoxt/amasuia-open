import { useEffect, useState } from 'react'
import { authAPI } from '../services/api'
import Spinner from '../components/Spinner'
import Brand from '../components/Brand'
import { Link } from 'react-router-dom'
import PilotNotice from '../components/PilotNotice'
import GoogleButton from '../components/GoogleButton'
import PasswordRules from '../components/PasswordRules'
import PasswordField from '../components/PasswordField'
import { passwordMeetsRules } from '../lib/passwordRules'
import useStore from '../store/useStore'
import { useTranslations } from '../lib/translations'

export default function Registro() {
  const { language } = useStore()
  const t = useTranslations(language)
  const [status, setStatus] = useState('loading')
  const [error, setError] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const copy = t.registration

  useEffect(() => {
    let active = true
    authAPI.registrationStatus().then(({ data }) => {
      if (active) setStatus(data.enabled === true ? 'open' : 'closed')
    }).catch(() => { if (active) setStatus('closed') })
    return () => { active = false }
  }, [])

  const rulesOk = passwordMeetsRules(password)
  const matchOk = confirm.length > 0 && confirm === password
  const canSubmit = rulesOk && matchOk

  async function submit(event) {
    event.preventDefault()
    if (status !== 'open') return
    const form = new FormData(event.currentTarget)
    if (!canSubmit) {
      return setError(!rulesOk ? copy.rulesError : copy.mismatch)
    }
    setError('')
    setStatus('saving')
    try {
      await authAPI.register({ email: form.get('email').trim(), password })
      setStatus('verify')
    } catch (err) {
      if (err.response?.status === 403) return setStatus('closed')
      setError(err.response?.status === 409 ? copy.duplicate : copy.failure)
      setStatus('open')
    }
  }

  const inputCls = 'mt-2 w-full px-4 py-3 rounded-lg bg-white/5 border border-white/10 focus:border-primary-500 text-white outline-none transition'
  const pwdCls = 'w-full px-4 py-3 rounded-lg bg-white/5 border border-white/10 focus:border-primary-500 text-white outline-none transition'

  return (
    <div className="min-h-dvh bg-canvas flex items-center justify-center px-4 py-6 text-white">
      <div className="max-w-lg w-full">
        <div className="text-center mb-5">
          <h1><Brand className="w-48 max-w-full mx-auto mb-2" /></h1>
          <p className="text-gray-400">Vigilancia ciudadana inteligente</p>
        </div>

        {status === 'loading' && <Spinner className="py-10" />}
        {status === 'closed' && <PilotNotice />}
        {status === 'verify' && <p role="status" className="text-center">{copy.verify}</p>}
        {(status === 'open' || status === 'saving') && (
          <form onSubmit={submit} className="bg-surface rounded-2xl p-6 border border-white/10 space-y-4">
            <h2 className="text-2xl font-bold">{copy.title}</h2>
            <label className="block text-sm text-zinc-300">
              {copy.email}
              <input required name="email" type="email" autoComplete="email"
                minLength={5} maxLength={254} disabled={status === 'saving'}
                className={inputCls} />
            </label>
            <label className="block text-sm text-zinc-300">
              {copy.password}
              <PasswordField required name="password" autoComplete="new-password"
                minLength={8} maxLength={200} disabled={status === 'saving'}
                value={password} onChange={(e) => setPassword(e.target.value)}
                className={pwdCls} wrapperClassName="mt-2" />
              {password && <PasswordRules password={password} labels={copy.rules} />}
            </label>
            <label className="block text-sm text-zinc-300">
              {copy.confirm}
              <PasswordField required name="confirm" autoComplete="new-password"
                minLength={8} maxLength={200} disabled={status === 'saving'}
                value={confirm} onChange={(e) => setConfirm(e.target.value)}
                className={pwdCls} wrapperClassName="mt-2" />
              {confirm && confirm !== password && (
                <p role="alert" className="mt-1 text-xs text-primary-300">{copy.mismatch}</p>
              )}
            </label>
            {error && <p role="alert" className="text-primary-300 text-sm">{error}</p>}
            <button disabled={status === 'saving' || !canSubmit}
              className="w-full rounded-full bg-linear-to-r from-primary-500 to-accent-500 font-semibold py-3 disabled:opacity-50">
              {status === 'saving' ? copy.saving : copy.title}
            </button>
            <div className="flex items-center gap-3">
              <span className="flex-1 h-px bg-white/10" />
              <span className="text-xs text-gray-500">o</span>
              <span className="flex-1 h-px bg-white/10" />
            </div>
            <GoogleButton />
          </form>
        )}

        <p className="text-center text-sm text-gray-400 mt-6">
          {t.pilot.loginHint}{' '}
          <Link to="/login" className="text-primary-400 hover:text-primary-300 transition">
            {t.pilot.login}
          </Link>
        </p>
      </div>
    </div>
  )
}
