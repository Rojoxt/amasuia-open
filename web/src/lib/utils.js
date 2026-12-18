export function formatTime(dateString) {
  if (!dateString) return "-";

  const date = new Date(dateString);
  if (Number.isNaN(date.getTime())) return dateString;

  return date.toLocaleString("es-PE", {
    hour: "2-digit",
    minute: "2-digit",
    day: "2-digit",
    month: "short",
  });
}

// "hace 5 min" / "hace 3 h" / "hace 2 días" / fecha — tiempo relativo
// legible para humanos, no minutos crudos.
export function formatAgo(dateString) {
  if (!dateString) return null
  const ms = Date.now() - new Date(dateString).getTime()
  if (Number.isNaN(ms)) return null
  const min = Math.floor(ms / 60000)
  if (min < 1) return 'ahora mismo'
  if (min < 60) return `hace ${min} min`
  const h = Math.floor(min / 60)
  if (h < 48) return `hace ${h} h`
  const d = Math.floor(h / 24)
  if (d < 30) return `hace ${d} día${d !== 1 ? 's' : ''}`
  return new Date(dateString).toLocaleDateString('es-PE', { day: '2-digit', month: 'short', year: 'numeric' })
}

export function getSeverityColor(severity) {
  const normalized = (severity || "").toLowerCase();
  switch (normalized) {
    case "critical":
      return "bg-red-500/20 text-red-300 border border-red-500/40";
    case "high":
    case "alta":
      return "bg-orange-500/20 text-orange-300 border border-orange-500/40";
    case "med":
    case "medium":
    case "media":
      return "bg-yellow-500/20 text-yellow-300 border border-yellow-500/40";
    case "low":
    case "baja":
      return "bg-green-500/20 text-green-300 border border-green-500/40";
    default:
      return "bg-slate-500/10 text-slate-300 border border-slate-500/30";
  }
}

export function getSeverityLabel(severity) {
  const normalized = (severity || "").toLowerCase();
  const map = {
    critical: "Crítica",
    high: "Alta",
    med: "Media",
    medium: "Media",
    low: "Baja",
  };
  return map[normalized] || severity || "—";
}

export function getIncidentTypeLabel(type) {
  const normalized = (type || "").toLowerCase();
  const map = {
    // kinds del backend amasuia-api (incidents.kind)
    intrusion: "Intrusión",
    loitering: "Merodeo",
    gunshot: "Disparo detectado",
    vehicle_zone: "Vehículo en zona",
    tamper: "Manipulación de cámara",
    audio_alert: "Alerta de audio",
    armed_intrusion: "Intrusión armada",
    camera_signal_lost: "Cámara sin señal",
    // tipos legacy del dominio ciudadano
    robo: "Robo",
    asalto: "Asalto",
    vandalismo: "Vandalismo",
    extorsion: "Extorsión",
    incendio: "Incendio",
    emergencia_medica: "Emergencia médica",
    desaparicion: "Desaparición",
    vehiculo_sospechoso: "Vehículo sospechoso",
    arma: "Arma detectada",
  };

  return map[normalized] || type || "Incidente";
}

export function getStatusLabel(status) {
  const normalized = (status || "").toLowerCase();
  const map = {
    // statuses del backend amasuia-api (incidents.status)
    open: "Abierto",
    tracking: "Rastreando",
    resolved: "Resuelto",
    false_positive: "Falso positivo",
    confirmed: "Confirmado",
    expired: "Expirado",
    // legacy
    pending: "Pendiente",
    en_progreso: "En progreso",
    escalated: "Escalado",
  };

  return map[normalized] || status || "Desconocido";
}
