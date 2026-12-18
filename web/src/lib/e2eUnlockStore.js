import { create } from 'zustand'

// Puente entre la lib e2e (sin UI) y E2EUnlockModal: cuando la lib
// necesita la passphrase, `ask()` devuelve una Promise que el modal
// resuelve (passphrase) o rechaza (cancelado). `opts.error` muestra
// "passphrase incorrecta" al reintentar.
export const useE2EUnlock = create((set, get) => ({
  pending: null, // {resolve, reject, opts} | null
  ask: (opts = {}) =>
    new Promise((resolve, reject) => {
      // Si ya hay un prompt abierto, lo aborta — el último pedido gana.
      get().pending?.reject(new Error('superseded'))
      set({ pending: { resolve, reject, opts } })
    }),
  done: (passphrase) => {
    get().pending?.resolve(passphrase)
    set({ pending: null })
  },
  cancel: () => {
    get().pending?.reject(new Error('e2e-cancelled'))
    set({ pending: null })
  },
}))

export default useE2EUnlock
