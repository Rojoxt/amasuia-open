import { useEffect, useRef, useState } from 'react'
import { motion, useInView, useReducedMotion } from 'framer-motion'
import { Cloud, KeyRound, User, ShieldCheck, Building2, Check, X, QrCode, LifeBuoy } from 'lucide-react'
import { Section, SectionTitle, Fade } from './shared'
import { useTranslations } from '../../lib/translations'

const GLYPHS = 'ABCDEF0123456789+/='

function randomChars(n) {
  let s = ''
  for (let i = 0; i < n; i++) s += GLYPHS[(Math.random() * GLYPHS.length) | 0]
  return s
}

// Zero-access + E2E: el ciphertext se baraja visualmente; la nube lo
// sostiene pero no puede abrirlo — la llave solo vive en el equipo del
// ciudadano. Debajo, la matriz "quién puede ver qué".
const LaunchZeroAccess = ({ language }) => {
  const t = useTranslations(language).lanzamiento.zero
  const ref = useRef(null)
  const inView = useInView(ref, { margin: '-100px' })
  const reduce = useReducedMotion()
  const [blob, setBlob] = useState(() => randomChars(60))

  // Scramble del ciphertext — barato (interval 90ms, solo visible).
  useEffect(() => {
    if (!inView || reduce) return
    const id = setInterval(() => setBlob(randomChars(60)), 90)
    return () => clearInterval(id)
  }, [inView, reduce])

  return (
    <Section id="zero-access" className="bg-surface/40">
      <SectionTitle title={t.title} highlight={t.highlight} description={t.description} />

      <div ref={ref} className="max-w-5xl mx-auto">
        {/* Visual: la nube sostiene ciphertext, no plaintext */}
        <div className="grid md:grid-cols-3 gap-6 items-center mb-14">
          <motion.div
            initial={{ opacity: 0, x: -24 }}
            whileInView={{ opacity: 1, x: 0 }}
            viewport={{ once: true }}
            className="glass rounded-2xl p-6 border border-white/10 text-center"
          >
            <User className="w-8 h-8 text-emerald-400 mx-auto mb-3" />
            <div className="font-semibold mb-1">{t.citizen}</div>
            <div className="flex items-center justify-center gap-1.5 text-emerald-400 text-sm">
              <KeyRound className="w-4 h-4" />
              <span>{t.hasKey}</span>
            </div>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, scale: 0.9 }}
            whileInView={{ opacity: 1, scale: 1 }}
            viewport={{ once: true }}
            transition={{ duration: 0.6 }}
            className="glass rounded-2xl p-6 border border-primary-500/40 relative overflow-hidden"
          >
            <div className="font-mono text-[11px] leading-relaxed text-primary-300/80 break-all select-none" aria-label={t.blobLabel}>
              {blob}
            </div>
            <div className="absolute inset-x-0 bottom-0 h-px bg-linear-to-r from-transparent via-primary-500/60 to-transparent" />
          </motion.div>

          <motion.div
            initial={{ opacity: 0, x: 24 }}
            whileInView={{ opacity: 1, x: 0 }}
            viewport={{ once: true }}
            className="glass rounded-2xl p-6 border border-white/10 text-center relative"
          >
            <Cloud className="w-8 h-8 text-gray-400 mx-auto mb-3" />
            <div className="font-semibold mb-1">{t.cloud}</div>
            <div className="text-sm text-gray-500">{t.onlySees}</div>
            <div className="absolute -top-2 -right-2 w-7 h-7 rounded-full bg-zinc-800 border border-red-500/40 flex items-center justify-center">
              <X className="w-3.5 h-3.5 text-red-400" />
            </div>
          </motion.div>
        </div>

        {/* Matriz quién puede ver qué */}
        <div className="glass rounded-3xl border border-white/10 overflow-hidden max-w-4xl mx-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-white/10 text-gray-400">
                <th className="text-left p-4 font-medium">{t.matrix.head[0]}</th>
                <th className="p-4 font-medium text-center">{t.matrix.head[1]}</th>
                <th className="p-4 font-medium text-center">{t.matrix.head[2]}</th>
                <th className="p-4 font-medium text-center hidden sm:table-cell">{t.matrix.head[3]}</th>
              </tr>
            </thead>
            <tbody>
              {t.matrix.rows.map((row) => {
                const icons = { User, Building2, ShieldCheck, Cloud }
                const Icon = icons[row.icon] || User
                return (
                  <tr key={row.who} className="border-b border-white/5 last:border-0">
                    <td className="p-4">
                      <div className="flex items-center gap-2">
                        <Icon className="w-4 h-4 text-primary-400 shrink-0" />
                        <span className="font-medium">{row.who}</span>
                      </div>
                    </td>
                    {row.cells.map((ok, i) => (
                      <td key={i} className={`p-4 text-center ${i === 2 ? 'hidden sm:table-cell' : ''}`}>
                        {ok === 'yes' && <Check className="w-4 h-4 text-emerald-400 mx-auto" />}
                        {ok === 'no' && <X className="w-4 h-4 text-red-400/70 mx-auto" />}
                        {ok === 'partial' && <span className="text-[11px] text-amber-400">{t.matrix.partial}</span>}
                      </td>
                    ))}
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>

        {/* Zero-access operativo: multidispositivo QR + kit de emergencia */}
        {t.ops && (
          <div className="max-w-4xl mx-auto mt-10">
            <Fade className="text-center text-sm uppercase tracking-widest text-gray-500 mb-5">
              {t.ops.title}
            </Fade>
            <div className="grid sm:grid-cols-2 gap-4">
              {t.ops.items.map((item) => {
                const icons = { QrCode, LifeBuoy }
                const Icon = icons[item.icon] || QrCode
                return (
                  <motion.div
                    key={item.title}
                    initial={{ opacity: 0, y: 20 }}
                    whileInView={{ opacity: 1, y: 0 }}
                    viewport={{ once: true }}
                    className="glass rounded-2xl p-5 border border-white/10"
                  >
                    <Icon className="w-6 h-6 text-emerald-400 mb-3" />
                    <div className="font-semibold mb-1.5">{item.title}</div>
                    <div className="text-sm text-gray-400 leading-relaxed">{item.text}</div>
                  </motion.div>
                )
              })}
            </div>
          </div>
        )}

        <Fade className="text-center text-xl md:text-2xl font-semibold text-white mt-12 max-w-3xl mx-auto leading-relaxed">
          {t.punchline}
        </Fade>
      </div>
    </Section>
  )
}

export default LaunchZeroAccess
