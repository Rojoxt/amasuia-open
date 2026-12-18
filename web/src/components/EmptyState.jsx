import { Inbox } from 'lucide-react'

// Estado vacío consistente: icono + título + pista + acción opcional
// (Link o <button>). Uso: <EmptyState icon={Video} title="…" hint="…" action={…} />
export default function EmptyState({ icon: Icon = Inbox, title, hint, action, className = '' }) {
  return (
    <div className={`glass rounded-2xl p-8 border border-white/10 text-center ${className}`}>
      <Icon className="w-10 h-10 mx-auto mb-3 text-gray-500" />
      <p className="text-gray-300 font-medium">{title}</p>
      {hint && <p className="text-sm text-gray-500 mt-2 max-w-md mx-auto">{hint}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}
