import { useEffect, useRef, useState } from 'react'
import { createSeal } from '../lib/fireSeal'
import { drawHands } from '../lib/jutsuDrawing'
import { createMotionGesture, elements } from '../lib/elementGestures'
import { drawElement } from '../lib/elementEffects'

const hints = {
  loading: 'Cargando el detector de manos…',
  charging: 'Mantén el sello…',
  armed: '¡Sello listo! Separa las manos',
  error: 'Detector no disponible. Desactiva Jutsu y vuelve a activarlo para reintentar.',
}

export default function JutsuOverlay({ source, frameTime, element }) {
  const overlay = useRef(null)
  const [phase, setPhase] = useState('loading')
  useEffect(() => {
    let disposed = false
    let request
    let detector
    const canvas = overlay.current
    const ctx = canvas.getContext('2d')
    const update = element === 'fire' ? createSeal() : createMotionGesture(element)
    const requiredHands = elements[element].hands

    async function run() {
      const { openDetector, connections } = await import('../lib/handDetector')
      if (disposed) return
      detector = await openDetector()
      if (disposed) {
        detector.close()
        return
      }
      let sampled = 0
      let hands = []
      let seal = {}
      let breath = null
      let hint = 'searching'
      const tick = now => {
        if (disposed) return
        try {
          const input = source.current
          const frame = frameTime.current
          if (frame && input && frame !== sampled && now - sampled >= 100) {
            sampled = frame
            if (canvas.width !== input.width) canvas.width = input.width
            if (canvas.height !== input.height) canvas.height = input.height
            hands = detector.detectForVideo(input, frame).landmarks
            seal = update(hands, frame, input.width / input.height)
            hint = hands.length === requiredHands ? seal.phase : 'searching'
            if (seal.origin) breath = { origin: seal.origin, start: now }
          }
          ctx.clearRect(0, 0, canvas.width, canvas.height)
          if (now - sampled <= 2400) drawHands(ctx, hands, connections, seal.progress)
          else hint = 'searching'
          if (breath && now - breath.start < 1450) {
            drawElement(ctx, element, breath.origin, now - breath.start)
            setPhase('fire')
          } else {
            setPhase(hint === 'fire' ? 'ready' : hint)
          }
          request = requestAnimationFrame(tick)
        } catch {
          detector.close()
          detector = null
          ctx.clearRect(0, 0, canvas.width, canvas.height)
          setPhase('error')
        }
      }
      request = requestAnimationFrame(tick)
    }
    run().catch(() => { if (!disposed) setPhase('error') })
    return () => {
      disposed = true
      cancelAnimationFrame(request)
      detector?.close()
    }
  }, [source, frameTime, element])

  const messages = {
    ...hints,
    searching: elements[element].hands === 2 ? 'Muestra ambas manos a la cámara' : 'Muestra una mano a la cámara',
    ready: element === 'fire' ? 'Junta las puntas de los índices frente a la boca' : 'Haz el movimiento de la guía',
    fire: elements[element].effect,
  }

  return (
    <>
      <canvas ref={overlay} aria-hidden="true" className="pointer-events-none absolute inset-0 h-full w-full object-contain" />
      <div role="status" className="absolute inset-x-2 bottom-4 flex justify-center pointer-events-none">
        <span className="rounded-full border border-white/20 bg-slate-950/90 px-4 py-2 text-center text-sm font-medium text-white">{messages[phase]}</span>
      </div>
    </>
  )
}
