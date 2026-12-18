import { useEffect, useRef, useState } from 'react'
import { motion, useInView, useReducedMotion } from 'framer-motion'
import { Terminal, Check, GitBranch, Package, Landmark, Download, BookOpen, ListChecks, Users } from 'lucide-react'

const btnIcons = { Download, BookOpen, ListChecks, Users }
import { Section, SectionTitle } from './shared'
import { stagger, item } from './anim'
import { useTranslations } from '../../lib/translations'

// Estándar abierto: terminal que "corre" git clone + suite de
// conformidad; la declaración de transparencia; invitación DHOP/HEOP.
const LaunchOpen = ({ language }) => {
  const t = useTranslations(language).lanzamiento.open
  const termRef = useRef(null)
  const inView = useInView(termRef, { once: true, margin: '-80px' })
  const reduce = useReducedMotion()
  const [typed, setTyped] = useState('')
  const [doneLines, setDoneLines] = useState(0)

  // Typewriter del comando + líneas de tests que caen verdes.
  useEffect(() => {
    if (!inView) return
    if (reduce) {
      setTyped(t.terminal.cmd)
      setDoneLines(t.terminal.lines.length)
      return
    }
    let i = 0
    const cmdTimer = setInterval(() => {
      i += 1
      setTyped(t.terminal.cmd.slice(0, i))
      if (i >= t.terminal.cmd.length) {
        clearInterval(cmdTimer)
        const lineTimer = setInterval(() => {
          setDoneLines((n) => {
            if (n >= t.terminal.lines.length) {
              clearInterval(lineTimer)
              return n
            }
            return n + 1
          })
        }, 420)
      }
    }, 45)
    return () => clearInterval(cmdTimer)
  }, [inView, reduce, t.terminal.cmd, t.terminal.lines.length])

  return (
    <Section id="estandar" className="bg-surface/40">
      <SectionTitle title={t.title} highlight={t.highlight} description={t.description} />

      <div className="max-w-5xl mx-auto space-y-8">
        {/* Terminal */}
        <motion.div
          ref={termRef}
          initial={{ opacity: 0, y: 30 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: '-80px' }}
          transition={{ duration: 0.7 }}
          className="rounded-2xl border border-white/10 bg-canvas overflow-hidden max-w-2xl mx-auto"
        >
          <div className="flex items-center gap-2 px-4 py-3 border-b border-white/10 bg-white/5">
            <div className="w-3 h-3 rounded-full bg-red-500/70" />
            <div className="w-3 h-3 rounded-full bg-amber-500/70" />
            <div className="w-3 h-3 rounded-full bg-emerald-500/70" />
            <span className="ml-3 text-xs text-gray-500 flex items-center gap-1.5">
              <Terminal className="w-3.5 h-3.5" /> estándar abierto
            </span>
          </div>
          <div className="p-5 font-mono text-sm min-h-44">
            <div className="text-gray-300">
              <span className="text-emerald-400">$</span> {typed}
              {!reduce && typed.length < t.terminal.cmd.length && <span className="animate-pulse">▌</span>}
            </div>
            {t.terminal.lines.slice(0, doneLines).map((l) => (
              <motion.div key={l} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} className="text-gray-400 mt-1.5">
                <Check className="w-3.5 h-3.5 text-emerald-400 inline mr-2" />{l}
              </motion.div>
            ))}
          </div>
        </motion.div>

        {/* Declaración + requisitos */}
        <div className="grid md:grid-cols-2 gap-6">
          <motion.div
            initial={{ opacity: 0, y: 24 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }}
            className="glass rounded-3xl p-8 border border-amber-500/30"
          >
            <div className="flex items-center gap-3 mb-4">
              <Landmark className="w-6 h-6 text-amber-400" />
              <h3 className="text-xl font-bold">{t.declaration.title}</h3>
            </div>
            <ul className="space-y-3">
              {t.declaration.items.map((d) => (
                <li key={d} className="flex gap-3 text-sm text-gray-300 leading-relaxed">
                  <Check className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
                  {d}
                </li>
              ))}
            </ul>
          </motion.div>

          <motion.div
            variants={stagger}
            initial="hidden"
            whileInView="visible"
            viewport={{ once: true }}
            className="space-y-4"
          >
            <motion.div variants={item} className="glass rounded-3xl p-8 border border-white/10">
              <div className="flex items-center gap-3 mb-4">
                <GitBranch className="w-6 h-6 text-primary-400" />
                <h3 className="text-xl font-bold">{t.rules.title}</h3>
              </div>
              <ul className="space-y-2.5">
                {t.rules.items.map((r) => (
                  <li key={r} className="flex gap-3 text-sm text-gray-300">
                    <Check className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
                    {r}
                  </li>
                ))}
              </ul>
            </motion.div>

            <motion.div variants={item} className="glass rounded-3xl p-8 border border-primary-500/30">
              <div className="flex items-center gap-3 mb-3">
                <Package className="w-6 h-6 text-primary-400" />
                <h3 className="text-xl font-bold">{t.apk.title}</h3>
              </div>
              <p className="text-sm text-gray-400 leading-relaxed">{t.apk.text}</p>
            </motion.div>
          </motion.div>
        </div>

        {/* Botones de recursos — enlaces placeholder para el repo/docs */}
        <motion.div
          variants={stagger}
          initial="hidden"
          whileInView="visible"
          viewport={{ once: true }}
          className="flex flex-wrap justify-center gap-3 pt-2"
        >
          {t.buttons.map((b) => {
            const Icon = btnIcons[b.icon] || Download
            return (
              <motion.a
                key={b.label}
                variants={item}
                href={b.href}
                onClick={(e) => b.href === '#' && e.preventDefault()}
                className="inline-flex items-center gap-2 px-6 py-3 rounded-full glass border border-white/15 text-sm font-semibold text-white hover:border-primary-500/60 hover:bg-white/5 transition-all"
              >
                <Icon className="w-4 h-4 text-primary-400" />
                {b.label}
              </motion.a>
            )
          })}
        </motion.div>
      </div>
    </Section>
  )
}

export default LaunchOpen
