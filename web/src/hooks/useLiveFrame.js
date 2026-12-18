import { useCallback, useEffect, useRef, useState } from 'react'

// Live-frames del edge (T43): GET blob → objectURL, revocado en cada
// refresh y al desmontar. La frescura llega en el header X-Frame-Age-S.
// Compartido por LiveCameras (federadas, /staff/) y EnVivo (propias) —
// antes la lógica de fetch/revoke/interval estaba duplicada en ambas.
// `fetchFrame` debe ser estable (useCallback); 404 = el edge aún no
// publica frames para esa cámara.
// `paused` congela el polling sin desmontar — con el edge offline cada
// tile seguía pidiendo un 404 garantizado cada refreshMs (medido en
// prod: ~2400 req/hora/cámara, 85% del tráfico total del API).
export function useLiveFrame(fetchFrame, refreshMs, paused = false) {
  const [url, setUrl] = useState(null)
  const [ageS, setAgeS] = useState(null)
  const [loading, setLoading] = useState(false)
  const [failed, setFailed] = useState(false)
  const objUrl = useRef(null)

  const refresh = useCallback(async () => {
    setLoading(true)
    try {
      const r = await fetchFrame()
      if (objUrl.current) URL.revokeObjectURL(objUrl.current)
      objUrl.current = URL.createObjectURL(r.data)
      setUrl(objUrl.current)
      const age = parseInt(r.headers['x-frame-age-s'], 10)
      setAgeS(Number.isNaN(age) ? null : age)
      setFailed(false)
    } catch {
      if (objUrl.current) URL.revokeObjectURL(objUrl.current)
      objUrl.current = null
      setUrl(null)
      setAgeS(null)
      setFailed(true)
    } finally {
      setLoading(false)
    }
  }, [fetchFrame])

  useEffect(() => {
    if (paused) return undefined
    refresh()
    const interval = setInterval(refresh, refreshMs)
    return () => {
      clearInterval(interval)
      if (objUrl.current) URL.revokeObjectURL(objUrl.current)
    }
  }, [refresh, refreshMs, paused])

  return { url, ageS, loading, failed, refresh }
}
