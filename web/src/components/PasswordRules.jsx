import { Check, Circle } from 'lucide-react'
import { PASSWORD_RULES } from '../lib/passwordRules'

export default function PasswordRules({ password, labels }) {
  return (
    <ul className="mt-2 space-y-1" aria-live="polite">
      {PASSWORD_RULES.map((rule) => {
        const ok = rule.test(password)
        return (
          <li key={rule.id}
            className={`flex items-center gap-2 text-xs transition ${ok ? 'text-emerald-400' : 'text-zinc-500'}`}>
            {ok ? <Check className="w-3.5 h-3.5 shrink-0" /> : <Circle className="w-3.5 h-3.5 shrink-0 opacity-40" />}
            {labels[rule.id]}
          </li>
        )
      })}
    </ul>
  )
}
