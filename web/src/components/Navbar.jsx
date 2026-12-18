import { authAPI } from '../services/api'
import Brand from './Brand'
import { useState, useEffect, useRef } from 'react'
import { NavLink, useNavigate, useLocation } from 'react-router-dom'
import { motion } from 'framer-motion'
import { Menu, X, ChevronDown } from 'lucide-react'

import { LANGUAGES, useTranslations } from '../lib/translations'
import useStore from '../store/useStore'
import UserMenu from './UserMenu'
import PilotModal from './PilotModal'

// Bandera por idioma — el selector viejo ocupaba media barra con
// label+dropdown; un ícono de bandera dice lo mismo en 24px.
const FLAGS = { es: '🇵🇪', en: '🇺🇸', ru: '🇷🇺' }

// Estructura simplificada (M-UX): top-level solo el journey central
// (Inicio + Casos de uso); lo secundario bajo "Más". Los hrefs se
// clasifican por patrón (los arrays de traducciones son paralelos).
const TOP_LEVEL = ['/', '/casos-de-uso']
const linkCls =
  'inline-flex items-center text-sm uppercase tracking-wide whitespace-nowrap transition-colors text-gray-300 hover:text-white'

function LangDropdown({ activeLanguage, onSelect }) {
  const [open, setOpen] = useState(false)
  const ref = useRef(null)
  useEffect(() => {
    const close = (e) => {
      if (ref.current && !ref.current.contains(e.target)) setOpen(false)
    }
    document.addEventListener('click', close)
    return () => document.removeEventListener('click', close)
  }, [])
  return (
    <div ref={ref} className="relative">
      <button
        aria-label="Idioma"
        onClick={() => setOpen(!open)}
        className="flex items-center gap-1 px-2 py-1 rounded-full hover:bg-white/10 transition-colors text-lg leading-none"
      >
        {FLAGS[activeLanguage] || '🌐'}
        <ChevronDown className="w-3 h-3 text-gray-400" />
      </button>
      {open && (
        <div className="absolute right-0 mt-2 w-40 rounded-xl bg-surface border border-white/10 shadow-xl overflow-hidden z-50">
          {LANGUAGES.map((lang) => (
            <button
              key={lang.code}
              onClick={() => {
                onSelect(lang.code)
                setOpen(false)
              }}
              className={`w-full flex items-center gap-2 px-4 py-2 text-sm transition-colors ${
                lang.code === activeLanguage
                  ? 'text-white font-semibold bg-white/10'
                  : 'text-gray-300 hover:bg-white/5 hover:text-white'
              }`}
            >
              <span className="text-base">{FLAGS[lang.code] || '🌐'}</span>
              {lang.name}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

function NavItem({ link, onClick, className }) {
  const navigate = useNavigate()
  const location = useLocation()
  if (link.href.includes('#')) {
    // Anchors con navegación SPA: antes eran <a href> planos → recarga
    // completa y el browser no encontraba el elemento en páginas lazy.
    // ScrollManager hace el scroll tras el render; si ya estamos en la
    // página destino, scrollea directo (la location no cambia).
    const [path, hash] = link.href.split('#')
    return (
      <a
        href={link.href}
        className={className || linkCls}
        onClick={(e) => {
          e.preventDefault()
          if (location.pathname === (path || '/')) {
            document.getElementById(hash)?.scrollIntoView({
              behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth',
              block: 'start',
            })
          } else {
            navigate(link.href)
          }
          onClick?.()
        }}
      >
        {link.label}
      </a>
    )
  }
  return (
    <NavLink
      to={link.href}
      onClick={onClick}
      className={({ isActive }) =>
        `${className || linkCls} ${isActive ? 'text-white font-semibold' : ''}`
      }
    >
      {link.label}
    </NavLink>
  )
}

const Navbar = ({ language, onLanguageChange }) => {
  const navigate = useNavigate()
  const register = async () => {
    try {
      const { data } = await authAPI.registrationStatus()
      if (data.enabled === true) return navigate('/registro')
    } catch {
      return setPilotOpen(true)
    }
    setPilotOpen(true)
  }
  const [scrolled, setScrolled] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const [moreOpen, setMoreOpen] = useState(false)
  const [pilotOpen, setPilotOpen] = useState(false)
  const { language: storeLanguage, setLanguage, token } = useStore()
  const moreRef = useRef(null)

  const activeLanguage = language ?? storeLanguage
  const handleLanguageChange = (value) => {
    setLanguage(value)
    onLanguageChange?.(value)
  }

  useEffect(() => {
    const handleScroll = () => setScrolled(window.scrollY > 50)
    window.addEventListener('scroll', handleScroll)
    return () => window.removeEventListener('scroll', handleScroll)
  }, [])

  useEffect(() => {
    const close = (e) => {
      if (moreRef.current && !moreRef.current.contains(e.target)) setMoreOpen(false)
    }
    document.addEventListener('click', close)
    return () => document.removeEventListener('click', close)
  }, [])

  const t = useTranslations(activeLanguage)
  const navLinks = t.navbar.links || []
  const extraLinks = t.navbar.extraLinks || []
  const all = [...navLinks, ...extraLinks]
  const topLinks = all.filter((l) => TOP_LEVEL.includes(l.href))
  const moreLinks = all.filter((l) => !TOP_LEVEL.includes(l.href))
  const downloadLink = { label: t.navbar.ctaSecondary || 'Descargar', href: '/descargar' }
  const moreLabel = t.navbar.more || 'Más'

  return (
    <motion.nav
      initial={{ y: -100 }}
      animate={{ y: 0 }}
      className={`public-nav fixed top-0 left-0 right-0 z-[70] max-h-dvh bg-canvas border-b border-white/10 transition-[padding] duration-300 ${
        scrolled ? 'py-4' : 'py-6'
      }`}
    >
      <div className="container mx-auto px-6">
        <div className="flex min-h-10 items-center justify-between">
          <motion.div className="flex items-center space-x-2" whileHover={{ scale: 1.05 }}>
            <NavLink to="/" className="flex items-center space-x-2">
              <Brand className="w-[min(48vw,13.5rem)]" />
            </NavLink>
          </motion.div>

          {/* Desktop */}
          <div className="hidden xl:flex items-center gap-6">
            {topLinks.map((link, index) => (
              <motion.span
                key={link.label}
                initial={{ opacity: 0, y: -20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: index * 0.1 }}
              >
                <NavItem link={link} />
              </motion.span>
            ))}
            <NavItem link={downloadLink} />

            {/* Submenú "Más" — agrupa lo secundario en vez de 4 links planos */}
            <div ref={moreRef} className="relative">
              <button
                onClick={() => setMoreOpen(!moreOpen)}
                className={`${linkCls} gap-1 ${moreOpen ? 'text-white' : ''}`}
              >
                {moreLabel}
                <ChevronDown className={`w-4 h-4 transition-transform ${moreOpen ? 'rotate-180' : ''}`} />
              </button>
              {moreOpen && (
                <div className="absolute right-0 mt-2 w-52 rounded-xl bg-surface border border-white/10 shadow-xl overflow-hidden">
                  {moreLinks.map((link) => (
                    <NavItem
                      key={link.label}
                      link={link}
                      onClick={() => setMoreOpen(false)}
                      className="block px-4 py-2.5 text-sm text-gray-300 hover:text-white hover:bg-white/5 transition-colors"
                    />
                  ))}
                </div>
              )}
            </div>

            <LangDropdown activeLanguage={activeLanguage} onSelect={handleLanguageChange} />

            {token ? (
              <UserMenu />
            ) : (
              <>
                <NavLink
                  to="/login"
                  className="px-5 py-2 rounded-full border border-white/30 text-white text-sm font-semibold hover:bg-white/10 transition-all whitespace-nowrap"
                >
                  {t.navbar.login}
                </NavLink>
                <button
                  type="button"
                  onClick={register}
                  className="px-5 py-2 rounded-full bg-linear-to-r from-primary-500 to-accent-500 text-white text-sm font-semibold hover:shadow-lg hover:shadow-primary-500/50 transition-all whitespace-nowrap"
                >
                  {t.navbar.cta}
                </button>
              </>
            )}
          </div>

          {/* Mobile: botón idioma compacto + hamburguesa */}
          <div className="xl:hidden flex items-center gap-2">
            <LangDropdown activeLanguage={activeLanguage} onSelect={handleLanguageChange} />
            <button className="text-white" onClick={() => setMobileMenuOpen(!mobileMenuOpen)}>
              {mobileMenuOpen ? <X size={24} /> : <Menu size={24} />}
            </button>
          </div>
        </div>

        {/* Mobile Menu — agrupado igual que desktop: principal / más */}
        {mobileMenuOpen && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            className="xl:hidden mt-4 pb-4 max-h-[calc(100dvh-7rem)] overflow-y-auto"
          >
            {topLinks.map((link) => (
              <NavItem
                key={link.label}
                link={link}
                onClick={() => setMobileMenuOpen(false)}
                className="block py-2 transition-colors text-gray-300 hover:text-white"
              />
            ))}
            <NavItem
              link={downloadLink}
              onClick={() => setMobileMenuOpen(false)}
              className="block py-2 transition-colors text-gray-300 hover:text-white"
            />
            <p className="pt-3 pb-1 text-xs uppercase tracking-wider text-gray-500">{moreLabel}</p>
            {moreLinks.map((link) => (
              <NavItem
                key={link.label}
                link={link}
                onClick={() => setMobileMenuOpen(false)}
                className="block py-2 pl-3 transition-colors text-gray-300 hover:text-white"
              />
            ))}
            {token ? (
              <div className="mt-4" onClick={() => setMobileMenuOpen(false)}>
                <UserMenu flat />
              </div>
            ) : (
              <>
                <NavLink
                  to="/login"
                  className="block mt-4 px-6 py-2 rounded-full border border-white/30 text-white text-center font-semibold"
                  onClick={() => setMobileMenuOpen(false)}
                >
                  {t.navbar.login}
                </NavLink>
                <button
                  type="button"
                  className="block mt-2 px-6 py-2 rounded-full bg-linear-to-r from-primary-500 to-accent-500 text-white text-center font-semibold w-full"
                  onClick={() => {
                    setMobileMenuOpen(false)
                    register()
                  }}
                >
                  {t.navbar.cta}
                </button>
              </>
            )}
          </motion.div>
        )}
      </div>
      <PilotModal open={pilotOpen} onClose={() => setPilotOpen(false)} />
    </motion.nav>
  )
}

export default Navbar
