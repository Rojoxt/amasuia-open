import { motion } from 'framer-motion'
import { FileText, Calendar, Mail, Shield } from 'lucide-react'
import { Link } from 'react-router-dom'
import Navbar from '../components/Navbar'
import Footer from '../components/Footer'
import useStore from '../store/useStore'
import { useTranslations } from '../lib/translations'

const TermsAndConditions = () => {
  const { language } = useStore()
  const translations = useTranslations(language)
  const content = translations.terms

  return (
    <div className="min-h-screen bg-linear-to-br from-canvas via-surface to-canvas text-white">
      <Navbar />

      {/* Content */}
      <div className="container mx-auto px-6 pt-32 pb-16 max-w-4xl">
        <motion.div
          initial={{ opacity: 0, y: 30 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6 }}
        >
          {/* Title */}
          <div className="mb-12">
            <div className="flex items-center space-x-3 mb-4">
              <FileText className="w-8 h-8 text-primary-400" />
              <h1 className="text-4xl md:text-5xl font-bold">
                {content.title?.main}
                {content.title?.highlight && (
                  <>
                    {' '}
                    <span className="gradient-text">{content.title.highlight}</span>
                  </>
                )}
              </h1>
            </div>
            <div className="flex items-center space-x-4 text-gray-400">
              <div className="flex items-center space-x-2">
                <Calendar className="w-4 h-4" />
                <span>{content.lastUpdatedLabel}</span>
              </div>
            </div>
          </div>

          {/* Content Sections */}
          <div className="space-y-8 text-gray-300">
            {content.sections.map((section) => (
              <section key={section.heading}>
                <h2 className="text-2xl font-bold text-white mb-4">{section.heading}</h2>
                {section.paragraphs?.map((paragraph, index) => (
                  <p
                    key={`${section.heading}-paragraph-${index}`}
                    className={`leading-relaxed${index !== section.paragraphs.length - 1 ? ' mb-4' : ''}`}
                  >
                    {paragraph}
                  </p>
                ))}
                {section.cards && (
                  <div className="space-y-4">
                    {section.cards.map((card) => (
                      <div key={card.title} className="glass rounded-xl p-4">
                        <h4 className="font-semibold text-white mb-2">{card.title}</h4>
                        <p className="text-sm">{card.description}</p>
                      </div>
                    ))}
                  </div>
                )}
                {section.list && (
                  <ul className="list-disc list-inside space-y-2 ml-4">
                    {section.list.map((item, index) => (
                      <li key={`${section.heading}-item-${index}`}>
                        {typeof item === 'string' ? (
                          item
                        ) : (
                          <>
                            {item.label && (
                              <strong>
                                {item.label}
                                {item.label.endsWith(':') ? '' : ':'}
                              </strong>
                            )}
                            {item.description && <span>{` ${item.description}`}</span>}
                          </>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
                {section.notice && (
                  <div className="glass rounded-xl p-6 border-l-4 border-primary-500 mt-4">
                    <p className="font-semibold text-white mb-2">{section.notice.title}</p>
                    <p className="text-sm">{section.notice.description}</p>
                  </div>
                )}
                {section.link && (
                  <p className="leading-relaxed mt-4">
                    {section.link.prefix}
                    <Link to={section.link.href} className="text-primary-400 hover:text-primary-300 underline">
                      {section.link.label}
                    </Link>
                    {section.link.suffix}
                  </p>
                )}
                {section.contactInfo && (
                  <div className="glass rounded-xl p-6 space-y-3">
                    {section.contactInfo.map((info) => (
                      <div key={info.label} className="flex items-center space-x-3">
                        {info.type === 'email' && <Mail className="w-5 h-5 text-primary-400" />}
                        {info.type === 'location' && <Shield className="w-5 h-5 text-primary-400" />}
                        {info.type === 'email' ? (
                          <a href={`mailto:${info.value}`} className="text-primary-400 hover:text-primary-300">
                            {info.value}
                          </a>
                        ) : (
                          <span>{info.value}</span>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </section>
            ))}

            <section className="border-t border-white/10 pt-8">
              <p className="text-sm text-gray-500">
                {content.metadata.updated}
                <br />
                {content.metadata.version}
              </p>
            </section>
          </div>
        </motion.div>
      </div>

      <Footer />
    </div>
  )
}

export default TermsAndConditions
