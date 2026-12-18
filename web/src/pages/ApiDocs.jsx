import { useEffect } from 'react'
import { motion } from 'framer-motion'
import { Globe, Lock, FileCheck } from 'lucide-react'
import useStore from '../store/useStore'
import { useTranslations } from '../lib/translations'
import LaunchHeader from '../components/lanzamiento/LaunchHeader'
import { useLazyNamespace } from '../lib/translations'

const loadLanzamiento = () => import('../lib/translations/lanzamiento')

const methodStyle = {
  GET: 'text-emerald-400 border-emerald-500/30 bg-emerald-500/10',
  POST: 'text-amber-400 border-amber-500/30 bg-amber-500/10',
}

// /api-docs — endpoints públicos del estándar AmasuIA (sin auth, sin PII).
// Textos en namespace lanzamiento.apiDocs (es; en/ru caen a fallback es).
const ApiDocs = () => {
  const { language } = useStore()
  const ready = useLazyNamespace('lanzamiento', loadLanzamiento)
  const t = useTranslations(language).lanzamiento?.apiDocs

  useEffect(() => {
    if (!t) return
    const prevTitle = document.title
    document.title = `AmasuIA — ${t.title} ${t.highlight}`
    return () => { document.title = prevTitle }
  }, [t])

  if (!ready || !t) return <div className="min-h-screen bg-canvas" />

  return (
    <div className="relative bg-canvas text-white min-h-screen">
      <LaunchHeader backLabel={t.back} />

      <div className="container mx-auto px-6 pt-32 pb-24 max-w-4xl">
        <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="mb-12">
          <h1 className="text-4xl md:text-5xl font-bold mb-4">{t.title}<span className="gradient-text block mt-2">{t.highlight}</span></h1>
          <p className="text-lg text-gray-400 max-w-2xl">{t.description}</p>
        </motion.div>

        <div className="space-y-10">
          {t.sections.map((sec) => (
            <motion.div key={sec.title} initial={{ opacity: 0, y: 20 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }}>
              <div className="flex items-center gap-3 mb-4">
                {sec.icon === 'public' && <Globe className="w-5 h-5 text-primary-400" />}
                {sec.icon === 'evidence' && <FileCheck className="w-5 h-5 text-primary-400" />}
                {sec.icon === 'edge' && <Lock className="w-5 h-5 text-primary-400" />}
                <h2 className="text-2xl font-bold">{sec.title}</h2>
              </div>
              <p className="text-sm text-gray-400 mb-4">{sec.text}</p>
              <div className="glass rounded-2xl border border-white/10 overflow-hidden">
                <table className="w-full text-sm">
                  <tbody>
                    {sec.endpoints.map((e) => (
                      <tr key={e.path} className="border-b border-white/5 last:border-0 hover:bg-white/[0.02]">
                        <td className="p-4 w-20">
                          <span className={`text-[11px] font-bold px-2 py-1 rounded border ${methodStyle[e.method] || methodStyle.GET}`}>{e.method}</span>
                        </td>
                        <td className="p-4 font-mono text-primary-300">{e.path}</td>
                        <td className="p-4 text-gray-400 hidden md:table-cell">{e.desc}</td>
                        <td className="p-4 w-28 text-right text-xs text-gray-500">{e.auth}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </motion.div>
          ))}
        </div>

        <motion.p initial={{ opacity: 0 }} whileInView={{ opacity: 1 }} viewport={{ once: true }} className="text-sm text-gray-500 mt-14 text-center">
          {t.footnote}
        </motion.p>
      </div>
    </div>
  )
}

export default ApiDocs
