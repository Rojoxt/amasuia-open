import Brand from './Brand'
import { useContext, useState } from 'react'
import { CitizenPortal } from '../lib/portalContext'
import { NavLink } from 'react-router-dom'
import { Menu, X, UserCircle } from 'lucide-react'
import {
  PiVideoCamera, PiMapTrifold, PiSiren, PiBroadcast,
  PiHandshake,
} from 'react-icons/pi'

import { decodeJwt, isStaffToken } from '../lib/jwt'
import { STAFF_LINKS } from '../lib/navigation'
import useStore from '../store/useStore'
import UserMenu from './UserMenu'
import AlertBell from './AlertBell'

const CITIZEN_LINKS = [
  { to: '/mi-cuenta', label: 'Cámaras', icon: PiVideoCamera },
  { to: '/mapa-camaras', label: 'Mapa', icon: PiMapTrifold },
  { to: '/mis-incidencias', label: 'Incidencias', icon: PiSiren },
  { to: '/en-vivo', label: 'En vivo', icon: PiBroadcast },
  { to: '/red-vecinal', label: 'Red vecinal', icon: PiHandshake },
]
const linkCls = (isActive) =>
  `group inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-sm uppercase tracking-wide whitespace-nowrap transition-colors border ${
    isActive
      ? 'text-white font-semibold bg-primary-500/15 border-primary-500/30'
      : 'text-gray-300 hover:text-white hover:bg-white/5 border-transparent'
  }`
const iconCls = (isActive) =>
  `w-[18px] h-[18px] shrink-0 transition-colors ${
    isActive ? 'text-primary-300' : 'text-gray-500 group-hover:text-gray-300'
  }`

export default function IntranetNavbar() {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const { token, user } = useStore()
  const citizen = useContext(CitizenPortal)
  const isStaff = !citizen && isStaffToken(token)
  const claims = decodeJwt(token) || {}
  const links = isStaff ? STAFF_LINKS : CITIZEN_LINKS
  const home = isStaff ? '/dashboard' : '/mi-cuenta'

  const name = (user?.first_name
    ? [user.first_name, user.last_name].filter(Boolean).join(' ')
    : null)
    || user?.username || claims.preferred_username || claims.email?.split('@')[0] || 'Cuenta'

  return (
    <nav className="public-nav fixed top-0 left-0 right-0 z-[70] bg-canvas border-b border-white/10 py-4">
      <div className="container mx-auto px-6">
        <div className="flex min-h-10 items-center justify-between">
          <NavLink to={home} className="flex items-center space-x-2">
            <Brand className="w-[min(46vw,11rem)]" />
            <span className="text-xs text-gray-500 uppercase tracking-wide hidden sm:inline">
              {isStaff ? 'panel' : 'portal'}
            </span>
          </NavLink>

          <div className="hidden xl:flex items-center gap-1.5">
            {links.map((l) => (
              <NavLink key={l.to} to={l.to} end className={({ isActive }) => linkCls(isActive)}>
                {({ isActive }) => (
                  <>
                    {l.icon && <l.icon className={iconCls(isActive)} />}
                    {l.label}
                  </>
                )}
              </NavLink>
            ))}
            <span className="w-2" />
            <AlertBell />
            <UserMenu />
          </div>

          <div className="xl:hidden flex items-center gap-2">
            <AlertBell />
            <button className="text-white" onClick={() => setMobileMenuOpen(!mobileMenuOpen)}>
              {mobileMenuOpen ? <X size={24} /> : <Menu size={24} />}
            </button>
          </div>
        </div>

        {mobileMenuOpen && (
          <div className="xl:hidden mt-4 pb-4 max-h-[calc(100dvh-6rem)] overflow-y-auto">
            {links.map((l) => (
              <NavLink
                key={l.to}
                to={l.to}
                end
                className={({ isActive }) =>
                  `flex items-center gap-2.5 py-2 transition-colors ${isActive ? 'text-white font-semibold' : 'text-gray-300 hover:text-white'}`
                }
                onClick={() => setMobileMenuOpen(false)}
              >
                {({ isActive }) => (
                  <>
                    {l.icon && <l.icon className={iconCls(isActive)} />}
                    {l.label}
                  </>
                )}
              </NavLink>
            ))}
            <div className="mt-4 pt-4 border-t border-white/10">
              <div className="flex items-center gap-3 mb-3">
                <UserCircle className="w-8 h-8 text-primary-400 shrink-0" />
                <p className="font-medium truncate">{name}</p>
              </div>
              <UserMenu flat />
            </div>
          </div>
        )}
      </div>
    </nav>
  )
}
