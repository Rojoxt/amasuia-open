import { useEffect, useRef, useState } from 'react'
import { jpegFrames } from '../lib/mjpeg'
import { API_BASE_URL } from '../services/api'
import useStore from '../store/useStore'

const FRAME_TIMEOUT_MS = 8000

export function useLiveStream(cameraId, active, attempt = 0) {
  const canvasRef = useRef(null)
  const frameTime = useRef(0)
  const [live, setLive] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    frameTime.current = 0
    setLive(false)
    setError(null)
    if (!active || !cameraId) return
    const ctrl = new AbortController()
    function onFrameTimeout() {
      setLive(false)
      setError('Sin imágenes del edge en la transmisión')
    }
    let staleTimer = setTimeout(onFrameTimeout, FRAME_TIMEOUT_MS)

    const run = async () => {
      try {
        const token = useStore.getState().token
        if (!token) throw new Error('Inicia sesión para ver la cámara')
        const response = await fetch(
          `${API_BASE_URL}/vigilancia/cameras/${cameraId}/live-stream/`,
          { headers: { Authorization: `Bearer ${token}` }, signal: ctrl.signal }
        )
        if (!response.ok || !response.body) throw new Error(`Stream no disponible (HTTP ${response.status})`)
        for await (const bytes of jpegFrames(response.body.getReader())) {
          const bitmap = await createImageBitmap(new Blob([bytes], { type: 'image/jpeg' }))
          try {
            const canvas = canvasRef.current
            if (ctrl.signal.aborted || !canvas) break
            if (canvas.width !== bitmap.width) canvas.width = bitmap.width
            if (canvas.height !== bitmap.height) canvas.height = bitmap.height
            canvas.getContext('2d').drawImage(bitmap, 0, 0)
            frameTime.current = performance.now()
            setLive(true)
            setError(null)
            clearTimeout(staleTimer)
            staleTimer = setTimeout(onFrameTimeout, FRAME_TIMEOUT_MS)
          } finally {
            bitmap.close()
          }
        }
        if (!ctrl.signal.aborted) setError('La transmisión terminó')
      } catch (err) {
        if (!ctrl.signal.aborted) setError(err.message || 'Se interrumpió la transmisión')
      } finally {
        if (!ctrl.signal.aborted) setLive(false)
        clearTimeout(staleTimer)
      }
    }
    run()
    return () => {
      ctrl.abort()
      clearTimeout(staleTimer)
    }
  }, [cameraId, active, attempt])

  return { canvasRef, frameTime, live, error }
}
