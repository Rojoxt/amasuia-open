import {
  PiSealCheck, PiDesktopTower, PiNotebook, PiUsersThree, PiGauge, PiCity,
} from 'react-icons/pi'

export const STAFF_LINKS = [
  { to: '/verificacion', label: 'Verificación', icon: PiSealCheck },
  { to: '/flota', label: 'Flota', icon: PiDesktopTower },
  { to: '/auditoria', label: 'Auditoría', icon: PiNotebook },
  { to: '/verificaciones', label: 'Usuarios', icon: PiUsersThree },
  { to: '/dashboard', label: 'Panel', icon: PiGauge },
  { to: '/municipal', label: 'Municipal', icon: PiCity },
]
