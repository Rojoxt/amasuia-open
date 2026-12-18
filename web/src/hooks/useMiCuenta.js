import { useEffect, useRef, useState } from 'react'
import toast from 'react-hot-toast'
import { authAPI, vigilanciaAPI } from '../services/api'
import { dwellConfig, runBulk } from '../lib/cameraPatterns'
import useStore from '../store/useStore'

export const BRANDS = ['dahua', 'hikvision', 'ezviz', 'reolink', 'tp-link', 'generica']

// Estado y acciones de /mi-cuenta — la página solo compone secciones.
export function useMiCuenta() {
  const { token, setToken, setUser } = useStore()
  const [loginForm, setLoginForm] = useState({ email: '', password: '' })
  const [loading, setLoading] = useState(false)

  const [site, setSite] = useState(null)
  const [cameras, setCameras] = useState([])
  const [nameEdit, setNameEdit] = useState(null) // {id, name}
  const [confirmDel, setConfirmDel] = useState(null) // camera id
  const [camBusy, setCamBusy] = useState(null)
  const [connTest, setConnTest] = useState(null) // null | 'loading' | resultado
  const [siteForm, setSiteForm] = useState({ name: '', type: 'home', lat: '', lon: '' })
  const [camForm, setCamForm] = useState({ name: '', brand: 'dahua', model: '', stream_url: '', has_audio: false })
  const [compat, setCompat] = useState(null)
  const [pushUrl, setPushUrl] = useState(null)
  const [alerts, setAlerts] = useState([])
  const [agents, setAgents] = useState([])
  const [usage, setUsage] = useState([])
  const [setupType, setSetupType] = useState(null)
  const [provisioning, setProvisioning] = useState(null) // {agent_id, device_key}
  const [pairing, setPairing] = useState(null) // {payload, busy} — QR para la APK
  const [camDeploy, setCamDeploy] = useState({}) // brand → deployment info
  const [camRules, setCamRules] = useState({}) // camera_id → rules[]
  const [showCamForm, setShowCamForm] = useState(false) // wizard colapsado por defecto
  const [registeringBulk, setRegisteringBulk] = useState(false)
  const [siteRename, setSiteRename] = useState(null) // '' mientras se edita el nombre del sitio
  const [geoSource, setGeoSource] = useState(null)
  const [pendingConsent, setPendingConsent] = useState([])
  const [myRequests, setMyRequests] = useState([])
  const [helpedRequests, setHelpedRequests] = useState([])
  const [reportStanding, setReportStanding] = useState(null)

  const mounted = useRef(true)
  useEffect(() => {
    mounted.current = true
    return () => { mounted.current = false }
  }, [])

  const loadData = async () => {
    const [sites, cams, al, ag, us, pc, mr, hr, rs] = await Promise.all([
      vigilanciaAPI.getMySites(),
      vigilanciaAPI.getMyCameras(),
      vigilanciaAPI.getMyAlerts().catch(() => ({ data: [] })),
      vigilanciaAPI.getMyAgents().catch(() => ({ data: [] })),
      vigilanciaAPI.getMyUsage().catch(() => ({ data: [] })),
      vigilanciaAPI.getPendingConsent().catch(() => ({ data: [] })),
      vigilanciaAPI.listMyEvidenceRequests().catch(() => ({ data: [] })),
      vigilanciaAPI.getHelpedRequests().catch(() => ({ data: [] })),
      vigilanciaAPI.getMyReportStanding().catch(() => ({ data: null })),
    ])
    if (!mounted.current) return
    setSite(sites.data?.[0] || null)
    setCameras(cams.data || [])
    setAlerts(al.data || [])
    setAgents(ag.data || [])
    setUsage(us.data || [])
    setPendingConsent(pc.data || [])
    setMyRequests(mr.data || [])
    setHelpedRequests(hr.data || [])
    setReportStanding(rs.data || null)
    const rules = {}
    await Promise.all((cams.data || []).map(async c => {
      const r = await vigilanciaAPI.listCameraRules(c.id).catch(() => null)
      rules[c.id] = r?.data || []
    }))
    if (!mounted.current) return
    setCamRules(rules)
  }

  useEffect(() => {
    if (token) loadData().catch(() => toast.error('Error cargando tu cuenta'))
  }, [token])

  // Deployment guidance por marca de las cámaras ya registradas
  useEffect(() => {
    const brands = [...new Set(cameras.map(c => (c.brand || '').toLowerCase()).filter(Boolean))]
    brands.forEach(b => {
      if (camDeploy[b]) return
      vigilanciaAPI.getCompat(b)
        .then(r => setCamDeploy(m => ({ ...m, [b]: r.data?.entry?.deployment || null })))
        .catch(() => {})
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cameras])

  useEffect(() => {
    vigilanciaAPI.getCompat(camForm.brand).then(r => setCompat(r.data)).catch(() => setCompat(null))
  }, [camForm.brand])

  // Ubicación aproximada por IP pública — autocompleta cuando el
  // usuario no comparte GPS. Se marca como sugerencia editable.
  useEffect(() => {
    if (!token || site) return
    vigilanciaAPI.geoSuggest()
      .then(r => {
        if (r.data?.lat) {
          setSiteForm(f => (f.lat ? f : { ...f, lat: String(r.data.lat), lon: String(r.data.lon) }))
          setGeoSource(r.data.city ? `aprox. ${r.data.city}` : 'aprox. por IP')
        }
      })
      .catch(() => {})
  }, [token, site])

  const handleLogin = async (e) => {
    e.preventDefault()
    setLoading(true)
    try {
      const r = await authAPI.login(loginForm)
      setToken(r.data.access_token)
      if (r.data.refresh_token) useStore.getState().setRefreshToken(r.data.refresh_token)
      const p = await authAPI.getProfile()
      setUser(p.data)
      toast.success('Sesión iniciada')
    } catch {
      toast.error('Credenciales inválidas')
    } finally {
      setLoading(false)
    }
  }

  const useMyLocation = () => {
    navigator.geolocation?.getCurrentPosition(
      (pos) => setSiteForm(f => ({ ...f, lat: pos.coords.latitude.toFixed(6), lon: pos.coords.longitude.toFixed(6) })),
      () => toast.error('No se pudo obtener la ubicación'),
    )
  }

  // Regla de producto (T69): sin ubicación no hay sitio — las cámaras e
  // incidentes quedarían invisibles en el mapa policial. La sugerencia
  // por IP normalmente ya llenó los campos; GPS y manual siguen abiertos.
  const siteLocOk = Number.isFinite(parseFloat(siteForm.lat))
    && Number.isFinite(parseFloat(siteForm.lon))

  const handleCreateSite = async (e) => {
    e.preventDefault()
    if (!siteLocOk) return
    try {
      const r = await vigilanciaAPI.createSite({
        name: siteForm.name, type: siteForm.type,
        lat: parseFloat(siteForm.lat),
        lon: parseFloat(siteForm.lon),
      })
      setSite({ id: r.data.id, name: r.data.name })
      await loadData() // recarga con site.location para el editor de cámaras
      toast.success('Sitio creado')
    } catch { toast.error('Error creando el sitio') }
  }

  const handleRegisterCamera = async (e) => {
    e.preventDefault()
    try {
      await vigilanciaAPI.registerCamera(site.id, {
        name: camForm.name, brand: camForm.brand,
        model: camForm.model || undefined,
        stream_url: camForm.stream_url || undefined,
        has_audio: camForm.has_audio,
      })
      toast.success('Cámara registrada')
      setCamForm(f => ({ ...f, name: '', model: '', stream_url: '' }))
      setShowCamForm(false)
      await loadData()
    } catch { toast.error('Error registrando la cámara') }
  }

  // T68: el edge encontró N dispositivos — un clic los registra todos
  // (POST /cameras/bulk/). Las credenciales nunca suben: viven en el
  // cameras.yaml del edge; aquí solo va nombre/marca/RTSP-hint.
  const registerAllDiscovered = async (pendientes) => {
    if (!site) return
    setRegisteringBulk(true)
    try {
      const items = pendientes.map(d => ({
        name: `${d.brand || 'Cámara'} ${d.ip}`,
        brand: BRANDS.includes(d.brand) ? d.brand : 'generica',
        stream_url: d.rtsp_hint || undefined,
        zone_hint: d.ip,
      }))
      const { data } = await vigilanciaAPI.registerCamerasBulk(site.id, items)
      toast.success(`${data.created.length} cámaras registradas`)
      await loadData()
    } catch (e) {
      toast.error(e.response?.data?.detail || 'Error en el registro masivo')
    } finally {
      setRegisteringBulk(false)
    }
  }

  // R41 — opt-in para evidencia on-demand: si un vecino reporta un
  // incidente cerca, esta cámara puede capturar un snapshot de ayuda.
  // La captura entra a la cadena de custodia como cualquier evento.
  const toggleAssist = async (cam) => {
    try {
      const next = !cam.assist_reports
      await vigilanciaAPI.updateCamera(cam.id, { assist_reports: next })
      setCameras(list => list.map(c => c.id === cam.id ? { ...c, assist_reports: next } : c))
      toast.success(next
        ? 'Cámara puede ayudar en reportes cercanos'
        : 'Cámara ya no responde a reportes de vecinos')
    } catch { toast.error('No se pudo cambiar la ayuda a reportes') }
  }

  // Rename inline (PATCH /cameras/{id}/ → name)
  const saveCamName = async () => {
    const name = nameEdit?.name?.trim()
    if (!name) { setNameEdit(null); return }
    try {
      const { data } = await vigilanciaAPI.updateCamera(nameEdit.id, { name })
      setCameras(list => list.map(c => c.id === nameEdit.id ? { ...c, name: data.name } : c))
      setNameEdit(null)
      toast.success('Cámara renombrada')
    } catch { toast.error('No se pudo renombrar') }
  }

  // activate/deactivate: pausar una cámara mantiene la config y el
  // historial — útil para mantenimiento sin perder la cadena.
  const toggleActive = async (cam) => {
    setCamBusy(cam.id)
    try {
      const active = cam.status === 'active'
      await (active
        ? vigilanciaAPI.deactivateCamera(cam.id)
        : vigilanciaAPI.activateCamera(cam.id))
      setCameras(list => list.map(c => c.id === cam.id
        ? { ...c, status: active ? 'inactive' : 'active' } : c))
      toast.success(active ? 'Cámara desactivada' : 'Cámara activada')
    } catch { toast.error('No se pudo cambiar el estado') }
    finally { setCamBusy(null) }
  }

  // DELETE /cameras/{id}/ — con evidencia firmada el backend hace
  // soft-delete ('removed'): la cámara sale del inventario pero los
  // eventos/la cadena de custodia se conservan.
  const deleteCamera = async (cam) => {
    setCamBusy(cam.id)
    try {
      await vigilanciaAPI.deleteCamera(cam.id)
      setCameras(list => list.filter(c => c.id !== cam.id))
      setConfirmDel(null)
      toast.success('Cámara eliminada — la evidencia firmada se conserva')
    } catch { toast.error('No se pudo eliminar la cámara') }
    finally { setCamBusy(null) }
  }

  // Filtro "alertar por" — una regla `classes` por cámara (sin PATCH:
  // se borra y recrea). Sin regla = el edge sube todas las clases.
  const RULE_CLASSES = [
    ['person', 'persona'], ['car', 'auto'], ['motorcycle', 'moto'],
    ['bicycle', 'bicicleta'], ['truck', 'camión'], ['dog', 'perro'],
    ['cat', 'gato'], ['backpack', 'mochila'],
  ]
  const classesRule = (cam) =>
    (camRules[cam.id] || []).find(r => r.kind === 'classes')
  const toggleRuleClass = async (cam, cls) => {
    const rule = classesRule(cam)
    const cur = new Set(rule?.config?.classes || [])
    cur.has(cls) ? cur.delete(cls) : cur.add(cls)
    setCamBusy(cam.id)
    try {
      let next = (camRules[cam.id] || []).filter(r => r.id !== rule?.id)
      if (rule) await vigilanciaAPI.deleteCameraRule(cam.id, rule.id)
      if (cur.size) {
        const r = await vigilanciaAPI.createCameraRule(cam.id, {
          kind: 'classes',
          config: { classes: [...cur] },
          enabled: true,
        })
        next = [...next, { id: r.data.id, kind: 'classes',
          config: { classes: [...cur] }, enabled: true }]
      }
      setCamRules(m => ({ ...m, [cam.id]: next }))
    } catch { toast.error('No se pudo actualizar el filtro') }
    finally { setCamBusy(null) }
  }

  // Patrón de merodeo (issue #206): una regla `dwell` por cámara —
  // el edge solo deja subir eventos donde algo permanece quieto más
  // de dwell_s segundos en el encuadre. Recrear en vez de PATCH
  // porque la API de reglas no tiene update (mismo patrón que classes).
  const dwellRuleOf = (cam) =>
    (camRules[cam.id] || []).find(r => r.kind === 'dwell')
  const setDwell = async (cam, seconds) => {
    setCamBusy(cam.id)
    try {
      const rule = dwellRuleOf(cam)
      let next = (camRules[cam.id] || []).filter(r => r.id !== rule?.id)
      if (rule) await vigilanciaAPI.deleteCameraRule(cam.id, rule.id)
      if (seconds) {
        const r = await vigilanciaAPI.createCameraRule(cam.id, {
          kind: 'dwell',
          config: dwellConfig(seconds),
          enabled: true,
        })
        next = [...next, { id: r.data.id, kind: 'dwell',
          config: dwellConfig(seconds), enabled: true }]
      }
      setCamRules(m => ({ ...m, [cam.id]: next }))
      toast.success(seconds
        ? `Merodeo activo — alerta si algo permanece más de ${seconds} s quieto`
        : 'Merodeo desactivado — la cámara vuelve a alertar cualquier detección')
    } catch { toast.error('No se pudo actualizar el patrón') }
    finally { setCamBusy(null) }
  }

  // Acciones masivas (issue #206.4): activar/desactivar/eliminar/
  // ayuda vecinal sobre N cámaras. Secuencial con progreso — en
  // paralelo 131 requests ahogarían la red del usuario y el API.
  const bulkCamAction = async (ids, action) => {
    const label = {
      activate: 'Activando', deactivate: 'Desactivando',
      delete: 'Eliminando', 'assist-on': 'Activando ayuda vecinal en',
      'assist-off': 'Apagando ayuda vecinal en',
    }[action] || 'Procesando'
    const toastId = `bulk-${action}`
    const run = async (id) => {
      if (action === 'activate') await vigilanciaAPI.activateCamera(id)
      else if (action === 'deactivate') await vigilanciaAPI.deactivateCamera(id)
      else if (action === 'delete') await vigilanciaAPI.deleteCamera(id)
      else if (action === 'assist-on') await vigilanciaAPI.updateCamera(id, { assist_reports: true })
      else if (action === 'assist-off') await vigilanciaAPI.updateCamera(id, { assist_reports: false })
    }
    const r = await runBulk(ids, run, (done, total) => {
      toast.loading(`${label} cámaras… ${done}/${total}`, { id: toastId })
    })
    const idSet = new Set(ids)
    if (action === 'delete') {
      setCameras(list => list.filter(c => !idSet.has(c.id) || r.errors.some(e => e.item === c.id)))
    } else if (action === 'assist-on' || action === 'assist-off') {
      const val = action === 'assist-on'
      setCameras(list => list.map(c => idSet.has(c.id) && !r.errors.some(e => e.item === c.id)
        ? { ...c, assist_reports: val } : c))
    } else {
      const status = action === 'activate' ? 'active' : 'inactive'
      setCameras(list => list.map(c => idSet.has(c.id) && !r.errors.some(e => e.item === c.id)
        ? { ...c, status } : c))
    }
    const okCount = r.done - r.failed
    toast.success(`${okCount} cámaras actualizadas${r.failed ? ` · ${r.failed} fallaron` : ''}`, { id: toastId })
    return r
  }

  // Pre-chequeo del stream antes de registrar (POST /test-connection/):
  // hosts públicos se prueban por TCP; privados devuelven reachable:null
  // porque esa prueba solo la puede correr el agente dentro de la LAN.
  const testStream = async () => {
    setConnTest('loading')
    try {
      const { data } = await vigilanciaAPI.testConnection(camForm.stream_url)
      setConnTest(data)
    } catch {
      setConnTest({ reachable: false, error: 'No se pudo contactar la API' })
    }
  }

  // Rename del sitio — el "Casa X" es el nombre que el owner tecleó
  // al registrarlo; editable aquí.
  const saveSiteName = async () => {
    const name = siteRename?.trim()
    if (!name || name === site.name) { setSiteRename(null); return }
    try {
      const { data } = await vigilanciaAPI.updateSite(site.id, { name })
      setSite(s => ({ ...s, name: data.name }))
      setSiteRename(null)
      toast.success('Sitio renombrado')
    } catch { toast.error('No se pudo renombrar el sitio') }
  }

  // Provisiona un edge nuevo: el API devuelve device_key UNA sola vez.
  // La ingest key global va precargada en el box en comodato — para el
  // teléfono-edge el QR de pareo la incluye (mismo secreto que ya vive
  // en el agent.env de cualquier box instalado).
  const handleProvisionEdge = async () => {
    // Cada registro crea un agente nuevo — si ya hay uno pendiente de
    // conectar, crear otro solo ensucia la lista (se vio: 4 agentes
    // huérfanos por clicks repetidos). "Vincular equipo" rota la clave
    // del pendiente — es el camino si se perdió la clave inicial.
    const pendiente = agents.find(a => a.status === 'provisioning')
    if (pendiente) {
      toast(`Ya registraste el equipo #${pendiente.id} y sigue sin conectar — usa "Vincular equipo" en su fila para obtener un código nuevo`, { duration: 6000 })
      return
    }
    try {
      const { data } = await vigilanciaAPI.registerAgent(site.id, { kind: 'box' })
      setProvisioning(data)
      await loadData()
    } catch { toast.error('No se pudo registrar el equipo') }
  }

  // Pareo para la app AmasuIA Edge (teléfono viejo): rota el device_key
  // — el equipo anterior queda desconectado — y muestra el QR.
  const handlePairing = async (agentId) => {
    setPairing({ payload: null, busy: true })
    try {
      const { data } = await vigilanciaAPI.agentPairing(agentId)
      setPairing({ payload: data, busy: false })
    } catch {
      setPairing(null)
      toast.error('No se pudo generar el QR de pareo')
    }
  }

  // Retirar un edge del inventario — el caso real es el registrado por
  // error (huérfano que nunca conectó). Si tiene evidencia el API lo
  // deja como 'removed' por custodia; si no, lo borra físico. En ambos
  // casos desaparece de la lista y su device_key muere al instante.
  const handleDeleteAgent = async (agentId) => {
    try {
      await vigilanciaAPI.deleteAgent(agentId)
      setAgents(list => list.filter(a => a.id !== agentId))
      toast.success(`Equipo #${agentId} eliminado`)
      return true
    } catch (e) {
      const st = e?.response?.status
      toast.error(st === 404 ? 'Ese equipo ya no existe' : 'No se pudo eliminar el equipo')
      return false
    }
  }

  const handleRepin = async (agentId) => {
    try {
      await vigilanciaAPI.repinEvidenceKey(agentId)
      toast.success('Re-pin autorizado — la clave nueva se fija en el próximo heartbeat del edge')
      return true
    } catch (e) {
      const st = e?.response?.status
      toast.error(st === 409 ? 'Ya hay un re-pin pendiente para este agente' : 'No se pudo autorizar el re-pin')
      return false
    }
  }

  const copyText = (text, msg = 'Copiado') => {
    navigator.clipboard.writeText(text)
    toast.success(msg)
  }

  const handlePushToken = async (cameraId) => {
    try {
      const r = await vigilanciaAPI.generatePushToken(cameraId)
      const base = import.meta.env.VITE_AMASUIA_API_URL || 'http://localhost:8110'
      setPushUrl(`${base}${r.data.push_url}`)
    } catch { toast.error('Error generando el token') }
  }

  const prefillFromDiscovered = (d) => {
    const brand = BRANDS.includes(d.brand) ? d.brand : 'generica'
    setCamForm(f => ({ ...f, brand, stream_url: d.rtsp_hint ? `rtsp://<usuario>:<clave>@${d.rtsp_hint.slice(7)}` : f.stream_url }))
    toast.success('Marca y RTSP pre-cargados — completa el registro')
  }

  const handleDecideConsent = async (targetIds, approve) => {
    const { done, failed } = await runBulk(targetIds, async targetId => {
      await vigilanciaAPI.decideConsent(targetId, approve)
      setPendingConsent(list => list.filter(item => item.target_id !== targetId))
    })
    const succeeded = done - failed
    if (succeeded > 0) {
      toast.success(approve ? `Cámaras autorizadas: ${succeeded}` : `Órdenes rechazadas: ${succeeded}`)
    }
    if (failed > 0) toast.error(`Órdenes sin confirmar: ${failed}`)
    const [pending, helped] = await Promise.all([
      vigilanciaAPI.getPendingConsent().catch(() => null),
      vigilanciaAPI.getHelpedRequests().catch(() => null),
    ])
    if (pending?.data) setPendingConsent(pending.data)
    if (helped?.data) setHelpedRequests(helped.data)
  }

  const handleCreateRetroSearch = async (payload) => {
    try {
      const { data } = await vigilanciaAPI.createEvidenceRequest(payload)
      const mr = await vigilanciaAPI.listMyEvidenceRequests().catch(() => null)
      if (mr?.data) setMyRequests(mr.data)
      if (data.request?.status === 'no_cameras') {
        toast('No hay cámaras disponibles para esta búsqueda')
      } else if (data.status === 'dup') {
        toast('Ya existe una búsqueda activa similar en esa zona')
      } else {
        toast.success('Solicitud enviada. Esperando aprobación')
      }
      return true
    } catch (err) {
      toast.error(err.response?.data?.detail || 'No se pudo crear la búsqueda')
      return false
    }
  }

  return {
    token, loginForm, setLoginForm, loading,
    site, cameras, nameEdit, setNameEdit, confirmDel, setConfirmDel,
    camBusy, connTest, setConnTest, siteForm, setSiteForm,
    camForm, setCamForm, compat, pushUrl, alerts, agents, usage,
    setupType, setSetupType, provisioning, pairing, setPairing,
    camDeploy, camRules, showCamForm, setShowCamForm,
    registeringBulk, siteRename, setSiteRename, geoSource,
    pendingConsent, myRequests, helpedRequests, reportStanding,
    siteLocOk, RULE_CLASSES, classesRule,
    handleLogin, useMyLocation, handleCreateSite, handleRegisterCamera,
    registerAllDiscovered, toggleAssist, saveCamName, toggleActive,
    deleteCamera, toggleRuleClass, testStream, dwellRuleOf, setDwell, bulkCamAction, setCameras,
    saveSiteName, handleProvisionEdge, handlePairing, handleRepin, handleDeleteAgent,
    copyText, handlePushToken, prefillFromDiscovered,
    handleDecideConsent, handleCreateRetroSearch,
  }
}
