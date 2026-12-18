import { createPortal } from 'react-dom'
import { useEffect, useRef } from 'react'
import { X } from 'lucide-react'
import PilotNotice from './PilotNotice'
import useStore from '../store/useStore'
import { useTranslations } from '../lib/translations'

// Modal que intercepta el CTA "Registrarse" del navbar durante el
// piloto: en vez de navegar a /registro muestra el aviso con los datos
// del evento de lanzamiento.
//
// Accesibilidad: role=dialog + aria-modal, focus trap (Tab cicla
// dentro), focus inicial al botón de cerrar, scroll lock del body y
// restauración del focus al elemento que lo abrió.
export default function PilotModal({ open, onClose }) {
  const { language } = useStore()
  const t = useTranslations(language)
  const dialogRef = useRef(null)
  const closeRef = useRef(null)
  const returnFocusRef = useRef(null)

  useEffect(() => {
    if (!open) return

    returnFocusRef.current = document.activeElement
    const originalOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'

    // Focus inicial dentro del diálogo (al botón de cerrar — siempre
    // existe y es la acción segura).
    closeRef.current?.focus()

    const onKey = (e) => {
      if (e.key === 'Escape') {
        onClose()
        return
      }
      if (e.key !== 'Tab' || !dialogRef.current) return
      // Focus trap: cicla Tab/Shift+Tab entre los focuseables del modal.
      const focusables = dialogRef.current.querySelectorAll(
        'button, a[href], [tabindex]:not([tabindex="-1"])',
      )
      if (!focusables.length) return
      const first = focusables[0]
      const last = focusables[focusables.length - 1]
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault()
        last.focus()
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault()
        first.focus()
      }
    }

    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = originalOverflow
      returnFocusRef.current?.focus?.()
    }
  }, [open, onClose])

  if (!open) return null

  return createPortal(
    <div
      className="fixed inset-0 z-[100] bg-black/70 flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-label={t.pilot.title}
        className="relative w-full max-w-md max-h-[calc(100dvh-2rem)] overflow-y-auto rounded-3xl"
        onClick={(e) => e.stopPropagation()}
      >
        <button
          ref={closeRef}
          type="button"
          onClick={onClose}
          aria-label={t.pilot.close}
          className="absolute top-3 right-3 z-10 w-8 h-8 rounded-full bg-zinc-800/90 border border-white/10 text-gray-400 hover:text-white flex items-center justify-center transition focus:outline-none focus:ring-2 focus:ring-primary-400"
        >
          <X className="w-4 h-4" />
        </button>
        <PilotNotice />
      </div>
    </div>,
    document.body,
  )
}
