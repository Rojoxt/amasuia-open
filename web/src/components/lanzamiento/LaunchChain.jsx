import { useState } from 'react'
import { motion } from 'framer-motion'
import { Check, Anchor, ShieldCheck, ShieldX } from 'lucide-react'
import { Section, SectionTitle, Fade } from './shared'
import { useTranslations } from '../../lib/translations'

const FAKE_HASHES = ['a3f2c9', 'e81bd4', '0c77f2', '9d3ae1']

// LA pieza interactiva: cadena de hashes por sitio. Botón "alterar
// evidencia" corrompe el eslabón del medio → la cadena se rompe
// visualmente = tamper evident, explicado sin jerga.
const LaunchChain = ({ language }) => {
  const t = useTranslations(language).lanzamiento.chain
  const [tampered, setTampered] = useState(false)

  return (
    <Section id="la-prueba">
      <SectionTitle title={t.title} highlight={t.highlight} description={t.description} />

      <div className="max-w-5xl mx-auto">
        {/* La cadena */}
        <div className="flex flex-col md:flex-row items-center justify-center gap-2 md:gap-0 mb-10">
          {FAKE_HASHES.map((h, i) => {
            const isTarget = i === 1
            const broken = tampered && i > 0
            const corrupted = tampered && isTarget
            return (
              <div key={h} className="flex items-center">
                {i > 0 && (
                  <div className={`hidden md:block w-10 border-t-2 transition-colors duration-500 ${broken ? 'border-dashed border-red-500/60' : 'border-primary-500/50'}`} />
                )}
                <motion.div
                  animate={corrupted ? { x: [0, -3, 3, -2, 2, 0] } : {}}
                  transition={{ duration: 0.4 }}
                  className={`glass rounded-xl px-4 py-3 font-mono text-center border transition-colors duration-500 ${
                    corrupted
                      ? 'border-red-500/70 bg-red-500/10'
                      : broken
                        ? 'border-white/10 opacity-50'
                        : 'border-emerald-500/40'
                  }`}
                >
                  <div className="text-[10px] text-gray-500 mb-0.5">
                    {corrupted ? '7f0d!!' : `ev ${i + 1}`}
                  </div>
                  <div className={`text-sm ${corrupted ? 'text-red-400 line-through' : 'text-emerald-400'}`}>
                    {corrupted ? '7f0d!!' : h}
                  </div>
                  <div className="mt-0.5">
                    {corrupted || broken ? (
                      <ShieldX className={`w-3.5 h-3.5 mx-auto ${corrupted ? 'text-red-400' : 'text-gray-600'}`} />
                    ) : (
                      <ShieldCheck className="w-3.5 h-3.5 mx-auto text-emerald-400" />
                    )}
                  </div>
                </motion.div>
              </div>
            )
          })}

          <div className="hidden md:block w-10 border-t-2 border-primary-500/50" />
          <div className="glass rounded-xl px-4 py-3 text-center border border-amber-500/40 bg-amber-500/5">
            <Anchor className="w-4 h-4 text-amber-400 mx-auto mb-0.5" />
            <div className="text-[10px] text-gray-500">{t.anchor}</div>
          </div>
        </div>

        {/* Botón tamper */}
        <div className="text-center mb-10">
          <motion.button
            whileHover={{ scale: 1.05 }}
            whileTap={{ scale: 0.95 }}
            onClick={() => setTampered(!tampered)}
            className={`px-8 py-3 rounded-full font-semibold transition-all ${
              tampered
                ? 'bg-emerald-500/20 border border-emerald-500/40 text-emerald-300'
                : 'bg-red-500/20 border border-red-500/40 text-red-300'
            }`}
          >
            {tampered ? t.restore : t.tamper}
          </motion.button>
          <motion.p
            key={String(tampered)}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            className={`mt-4 text-sm max-w-xl mx-auto ${tampered ? 'text-red-300' : 'text-gray-400'}`}
          >
            {tampered ? t.brokenText : t.okText}
          </motion.p>
        </div>

        {/* Los 4 checks */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 max-w-3xl mx-auto">
          {t.checks.map((c, i) => (
            <motion.div
              key={c}
              initial={{ opacity: 0, y: 16 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true }}
              transition={{ delay: i * 0.08 }}
              className="flex items-center gap-2 text-sm text-gray-300"
            >
              <Check className="w-4 h-4 text-emerald-400 shrink-0" />
              <span className="font-mono">{c}</span>
            </motion.div>
          ))}
        </div>

        <Fade className="text-center text-xl text-gray-300 mt-12 font-medium max-w-3xl mx-auto">
          {t.punchline}
        </Fade>
      </div>
    </Section>
  )
}

export default LaunchChain
