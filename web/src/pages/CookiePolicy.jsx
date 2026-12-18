import { motion } from 'framer-motion'
import { Cookie, Shield, Settings, FileText, Clock, CheckCircle, AlertTriangle } from 'lucide-react'
import Navbar from '../components/Navbar'
import Footer from '../components/Footer'
import useStore from '../store/useStore'
import { useTranslations } from '../lib/translations'

const CookiePolicy = () => {
  const { language } = useStore()
  const t = useTranslations(language)
  const content = t.cookiePolicy || {}
  const sections = content.sections || {}
  const categories = sections.cookieTypes?.categories || []
  const consentParagraphs = sections.consent?.paragraphs || []
  const browserLinks = sections.browserManagement?.links || []
  const ecosystemAreas = sections.ecosystem?.areas || []
  return (
    <div className="min-h-screen bg-linear-to-br from-canvas via-surface to-canvas text-white">
      <Navbar />

      <div className="container mx-auto px-6 pt-32 pb-16 max-w-4xl">
        <motion.div
          initial={{ opacity: 0, y: 30 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6 }}
        >
          <header className="mb-12">
            <div className="flex items-center space-x-3 mb-4">
              <Cookie className="w-8 h-8 text-primary-400" />
              <h1 className="text-4xl md:text-5xl font-bold">
                {content.title} <span className="gradient-text">{content.titleHighlight}</span>
              </h1>
            </div>
            <p className="text-xl text-gray-400 mb-4">
              {content.subtitle}
            </p>
            <div className="flex items-center space-x-4 text-gray-400 text-sm">
              <div className="flex items-center space-x-2">
                <Clock className="w-4 h-4" />
                <span>{content.lastUpdated}</span>
              </div>
              <div className="flex items-center space-x-2">
                <Shield className="w-4 h-4" />
                <span>{content.compliance}</span>
              </div>
            </div>
          </header>

          <section className="space-y-10 text-gray-300">
            <article>
              <h2 className="text-2xl font-bold text-white mb-4 flex items-center space-x-3">
                <Shield className="w-6 h-6 text-primary-400" />
                <span>{sections.introduction?.title}</span>
              </h2>
              <p className="leading-relaxed">
                {sections.introduction?.description}
              </p>
              <ul className="list-disc list-inside space-y-2 ml-4 mt-3">
                {sections.introduction?.bullets?.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </article>

            <article>
              <h2 className="text-2xl font-bold text-white mb-4 flex items-center space-x-3">
                <Settings className="w-6 h-6 text-primary-400" />
                <span>{sections.cookieTypes?.title}</span>
              </h2>
              <div className="grid gap-6">
                {categories.map((category) => (
                  <div key={category.title} className="glass rounded-2xl p-6 border border-white/5">
                    <h3 className="text-xl font-semibold text-white mb-2">{category.title}</h3>
                    <p className="text-sm leading-relaxed mb-3">{category.description}</p>
                    <div className="text-xs text-gray-400">
                      {category.examples?.length ? (
                        <p className="mb-1">
                          <span className="text-gray-300 font-semibold">{sections.cookieTypes?.labels?.examples}</span> {category.examples.join(', ')}
                        </p>
                      ) : null}
                      {category.retention ? (
                        <p>
                          <span className="text-gray-300 font-semibold">{sections.cookieTypes?.labels?.retention}</span> {category.retention}
                        </p>
                      ) : null}
                    </div>
                  </div>
                ))}
              </div>
            </article>

            <article>
              <h2 className="text-2xl font-bold text-white mb-4 flex items-center space-x-3">
                <AlertTriangle className="w-6 h-6 text-primary-400" />
                <span>{sections.consent?.title}</span>
              </h2>
              {consentParagraphs.map((paragraph) => (
                <p key={paragraph} className="leading-relaxed mb-4">
                  {paragraph}
                </p>
              ))}
              <div className="glass rounded-2xl p-6 border border-primary-500/30">
                <p className="text-sm text-gray-300">
                  {sections.consent?.notice}
                </p>
              </div>
            </article>

            <article>
              <h2 className="text-2xl font-bold text-white mb-4 flex items-center space-x-3">
                <FileText className="w-6 h-6 text-primary-400" />
                <span>{sections.browserManagement?.title}</span>
              </h2>
              <p className="leading-relaxed mb-4">
                {sections.browserManagement?.description}
              </p>
              <ul className="list-disc list-inside space-y-2 ml-4 text-sm">
                {browserLinks.map((link) => (
                  <li key={link.href}>
                    <a href={link.href} target="_blank" rel="noreferrer" className="text-primary-400 hover:text-primary-300">
                      {link.label}
                    </a>
                  </li>
                ))}
              </ul>
            </article>

            <article>
              <h2 className="text-2xl font-bold text-white mb-4 flex items-center space-x-3">
                <CheckCircle className="w-6 h-6 text-primary-400" />
                <span>{sections.ecosystem?.title}</span>
              </h2>
              <div className="glass rounded-2xl p-6 space-y-4">
                {ecosystemAreas.map((area) => (
                  <div key={area.title}>
                    <h3 className="text-lg font-semibold text-white mb-2">{area.title}</h3>
                    <p className="text-sm text-gray-300">{area.description}</p>
                  </div>
                ))}
              </div>
            </article>

            <article>
              <h2 className="text-2xl font-bold text-white mb-4 flex items-center space-x-3">
                <Shield className="w-6 h-6 text-primary-400" />
                <span>{sections.contact?.title}</span>
              </h2>
              <p className="leading-relaxed mb-4">
                {sections.contact?.description}
              </p>
              <div className="glass rounded-2xl p-6 border border-white/10">
                {sections.contact?.email && (
                  <p className="text-sm text-gray-300">
                    {sections.contact?.emailLabel}{' '}
                    <a href={`mailto:${sections.contact.email}`} className="text-primary-400 hover:text-primary-300">
                      {sections.contact.email}
                    </a>
                  </p>
                )}
                {sections.contact?.note ? (
                  <p className="text-sm text-gray-300 mt-1">{sections.contact.note}</p>
                ) : null}
              </div>
            </article>

            {sections.footer ? (
              <footer className="border-t border-white/10 pt-6 text-sm text-gray-500">
                {sections.footer}
              </footer>
            ) : null}
          </section>
        </motion.div>
      </div>

      <Footer />
    </div>
  )
}

export default CookiePolicy
