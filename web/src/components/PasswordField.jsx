import { useState } from 'react'
import { Eye, EyeOff } from 'lucide-react'

export default function PasswordField({ className = '', wrapperClassName = '', ...props }) {
  const [show, setShow] = useState(false)
  return (
    <div className={`relative ${wrapperClassName}`}>
      <input {...props} type={show ? 'text' : 'password'}
        className={`${className} pr-11`} />
      <button type="button" onClick={() => setShow((s) => !s)}
        aria-label={show ? 'Ocultar contraseña' : 'Mostrar contraseña'}
        className="absolute right-3 top-1/2 -translate-y-1/2 text-zinc-400 hover:text-white transition">
        {show ? <EyeOff className="w-5 h-5" /> : <Eye className="w-5 h-5" />}
      </button>
    </div>
  )
}
