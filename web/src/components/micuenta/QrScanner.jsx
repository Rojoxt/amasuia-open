import { useEffect, useRef, useState } from 'react'

/** Escáner QR con la cámara del equipo (html5-qrcode, carga diferida —
 * la librería solo se descarga cuando el usuario abre el escáner).
 * Si no hay cámara o el permiso se niega, avisa con onUnavailable y el
 * caller deja visible el pegado manual como vía principal. */
export default function QrScanner({ onScan, onUnavailable }) {
  const [ready, setReady] = useState(false)
  const scannerRef = useRef(null)
  const idRef = useRef(`qrscan-${Math.random().toString(36).slice(2, 10)}`)
  const onScanRef = useRef(onScan)
  onScanRef.current = onScan

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const { Html5Qrcode } = await import('html5-qrcode')
        if (cancelled) return
        const scanner = new Html5Qrcode(idRef.current)
        scannerRef.current = scanner
        await scanner.start(
          { facingMode: 'environment' },
          { fps: 8, qrbox: 200 },
          (text) => onScanRef.current?.(text),
          () => {},
        )
        if (!cancelled) setReady(true)
      } catch {
        if (!cancelled) onUnavailable?.()
      }
    })()
    return () => {
      cancelled = true
      scannerRef.current?.stop().catch(() => {})
      scannerRef.current?.clear().catch(() => {})
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  return (
    <div
      id={idRef.current}
      className={`rounded-xl overflow-hidden bg-black/40 ${ready ? '' : 'min-h-32'}`}
    />
  )
}
