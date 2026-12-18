import Brand from './Brand'
import { Shield } from 'lucide-react'
import { useNavigate, useLocation } from 'react-router-dom'
import useStore from '../store/useStore'
import { useTranslations } from '../lib/translations'

export default function Footer() {
  const { language } = useStore()
  const t = useTranslations(language)
  const navigate = useNavigate()
  const location = useLocation()

  const footerLinks = {
    project: [
      { name: t.footer.home, href: '/' },
      { name: t.footer.aboutProject, href: '/about' },
      { name: t.footer.howItWorks, href: '/#how-it-works' },
      { name: t.footer.features, href: '/#features' },
      { name: t.footer.cronograma, href: '/cronograma' },
      { name: t.footer.launch, href: '/lanzamiento' },
    ],
    cases: [
      { name: t.footer.casesRealtime, href: '/casos-de-uso#tiempo-real' },
      { name: t.footer.casesInvestigate, href: '/casos-de-uso#investigacion' },
      { name: t.footer.casesFuture, href: '/casos-de-uso#futuro' },
      { name: t.footer.casesAll, href: '/casos-de-uso' },
    ],
    technical: [
      { name: t.footer.docs, href: '/developers' },
      { name: t.footer.sourceCode, external: 'https://github.com/despacho-platform' },
      { name: t.footer.download, href: '/descargar' },
      { name: t.footer.support, href: '/soporte' },
    ],
    legal: [
      { name: t.footer.privacy, href: '/privacy-policy' },
      { name: t.footer.terms, href: '/terms' },
      { name: t.footer.cookies, href: '/cookies' },
      { name: t.footer.legalDisclaimer, href: '/legal' },
    ],
  }

  const renderLink = (link) => {
    if (link.external) {
      return (
        <a
          href={link.external}
          target="_blank"
          rel="noopener noreferrer"
          className="text-zinc-400 hover:text-white transition text-sm"
        >
          {link.name}
        </a>
      )
    }
    if (link.action) {
      return (
        <button
          type="button"
          onClick={link.action}
          className="text-zinc-400 hover:text-white transition text-sm"
        >
          {link.name}
        </button>
      )
    }
    // Navegación SPA — antes todos los links del footer eran <a href>
    // planos: cada clic recargaba la app completa (y los anchors a
    // secciones lazy jamás scrolleaban). ScrollManager resuelve el
    // hash tras el render; mismo-page scrollea directo.
    return (
      <a
        href={link.href}
        onClick={(e) => {
          e.preventDefault()
          const [path, hash] = link.href.split('#')
          if (hash && location.pathname === (path || '/')) {
            document.getElementById(hash)?.scrollIntoView({
              behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth',
              block: 'start',
            })
          } else {
            navigate(link.href)
          }
        }}
        className="text-zinc-400 hover:text-white transition text-sm"
      >
        {link.name}
      </a>
    )
  }

  return (
    <footer className="bg-canvas border-t border-zinc-700/50">
      <div className="container mx-auto px-6 py-12">
        {/* Main Footer Content */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-8 mb-8">
          {/* Brand Column */}
          <div className="sm:col-span-2">
            <Brand className="w-52 max-w-full mb-4" />
            <p className="text-zinc-400 mb-6 leading-relaxed">
              {t.footer.tagline}
            </p>
          </div>

          {/* Project Links */}
          <div>
            <h3 className="text-white font-semibold mb-4">{t.footer.project}</h3>
            <ul className="space-y-3">
              {footerLinks.project.map((link) => (
                <li key={link.name}>{renderLink(link)}</li>
              ))}
            </ul>
          </div>

          {/* Use Cases Links */}
          <div>
            <h3 className="text-white font-semibold mb-4">{t.footer.cases}</h3>
            <ul className="space-y-3">
              {footerLinks.cases.map((link) => (
                <li key={link.name}>{renderLink(link)}</li>
              ))}
            </ul>
          </div>

          {/* Technical Links */}
          <div>
            <h3 className="text-white font-semibold mb-4">{t.footer.technical}</h3>
            <ul className="space-y-3">
              {footerLinks.technical.map((link) => (
                <li key={link.name}>{renderLink(link)}</li>
              ))}
            </ul>
          </div>

          {/* Legal Links */}
          <div>
            <h3 className="text-white font-semibold mb-4">{t.footer.legal}</h3>
            <ul className="space-y-3">
              {footerLinks.legal.map((link) => (
                <li key={link.name}>{renderLink(link)}</li>
              ))}
            </ul>
          </div>

        </div>

        {/* Bottom Bar */}
        <div className="pt-8 border-t border-zinc-700/50">
          <div className="flex flex-col md:flex-row justify-between items-center space-y-4 md:space-y-0">
            {/* Copyright */}
            <div className="text-zinc-400 text-sm text-center md:text-left">
              © {new Date().getFullYear()} amasuIA. {t.footer.rights}
            </div>

            {/* Garantías técnicas reales del sistema (no certificaciones) */}
            <div className="flex flex-wrap justify-center gap-2 text-xs text-zinc-400">
              <span className="px-3 py-1 bg-zinc-800 rounded-full">Firma Ed25519</span>
              <span className="px-3 py-1 bg-zinc-800 rounded-full">Zero-access</span>
              <span className="px-3 py-1 bg-zinc-800 rounded-full">Ley 29733</span>
            </div>
          </div>
        </div>

        {/* Trust Badges — afirmaciones verificables del diseño */}
        <div className="mt-8 pt-8 border-t border-zinc-700/50">
          <div className="flex flex-wrap justify-center items-center gap-6 text-zinc-400 text-xs">
            <div className="flex items-center space-x-2">
              <Shield className="w-4 h-4" />
              <span>{t.footer.trustEvidence}</span>
            </div>
            <div className="flex items-center space-x-2">
              <Shield className="w-4 h-4" />
              <span>{t.footer.trustLaw}</span>
            </div>
            <div className="flex items-center space-x-2">
              <Shield className="w-4 h-4" />
              <span>{t.footer.trustNoFace}</span>
            </div>
          </div>
        </div>
      </div>

    </footer>
  )
}
