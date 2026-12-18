import { useEffect, useRef } from 'react'
import { animate, motion } from 'framer-motion'
import { Camera, Cpu, Cloud, Briefcase, Wrench, LifeBuoy } from 'lucide-react'
import { Section, SectionTitle } from './shared'
import { stagger, item } from './anim'
import { useTranslations } from '../../lib/translations'

// Paquete animado que cruza un conector. Se mueve por transform (GPU) y
// se re-mide con ResizeObserver por si el layout cambia (responsive).
function Packet({ delay = 0, duration = 2.4, vertical = false, className = 'bg-primary-400' }) {
  const ref = useRef(null)

  useEffect(() => {
    const el = ref.current
    const track = el?.parentElement
    if (!el || !track) return
    let size = vertical ? track.clientHeight : track.clientWidth
    const ro = new ResizeObserver(() => {
      size = vertical ? track.clientHeight : track.clientWidth
    })
    ro.observe(track)
    const controls = animate(
      el,
      vertical ? { y: [-10, size + 10] } : { x: [-10, size + 10] },
      { duration, delay, repeat: Infinity, ease: 'linear' }
    )
    return () => {
      controls.stop()
      ro.disconnect()
    }
  }, [delay, duration, vertical])

  return (
    <span
      ref={ref}
      className={`absolute w-2 h-2 rounded-full ${className}`}
      style={{
        top: vertical ? undefined : '50%',
        bottom: vertical ? '0' : undefined,
        left: vertical ? '50%' : undefined,
        transform: vertical ? 'translateX(-50%)' : 'translateY(-50%)',
        boxShadow: '0 0 10px 2px rgba(56,189,248,0.55)',
      }}
    />
  )
}

// Conector con línea + paquetes en flujo. `lan` lo destaca como el salto
// WiFi LAN cámaras↔edge; `vertical` para el layout mobile apilado.
function Connector({ lan = false, vertical = false, label }) {
  const line = lan ? 'bg-emerald-400/60' : 'bg-white/15'
  const dot = lan ? 'bg-emerald-300' : 'bg-primary-400'
  return (
    <div
      className={
        vertical
          ? 'relative w-px h-16 md:h-20 shrink-0'
          : 'relative flex-1 h-8 md:h-10 min-w-10 shrink'
      }
      aria-hidden="true"
    >
      <div
        className={
          vertical
            ? `absolute left-1/2 top-0 bottom-0 w-px ${line}`
            : `absolute left-0 right-0 top-1/2 h-px -translate-y-1/2 ${line}`
        }
      />
      {[0, 0.9, 1.8].map((d) => (
        <Packet key={d} delay={d} vertical={vertical} className={dot} />
      ))}
      {label && (
        <span
          className={
            vertical
              ? 'absolute left-4 top-1/2 -translate-y-1/2 whitespace-nowrap text-[10px] font-mono uppercase tracking-wider text-emerald-300/90'
              : 'absolute left-1/2 top-full mt-1 -translate-x-1/2 whitespace-nowrap text-[10px] font-mono uppercase tracking-wider text-emerald-300/90'
          }
        >
          {label}
        </span>
      )}
    </div>
  )
}

const nodeIcons = { Camera, Cpu, Cloud, Briefcase, Wrench, LifeBuoy }

// Arquitectura de la evidencia: cámaras → edge (WiFi LAN) → cloud, y los
// tres asistentes del router. Reemplaza la explicación abstracta por el
// recorrido físico real del dato.
const LaunchArchitecture = ({ language }) => {
  const t = useTranslations(language).lanzamiento.architecture

  return (
    <Section id="arquitectura" className="bg-surface/40">
      <SectionTitle title={t.title} highlight={t.highlight} description={t.description} />

      {/* Diagrama: horizontal en md+, vertical en mobile */}
      <motion.div
        variants={stagger}
        initial="hidden"
        whileInView="visible"
        viewport={{ once: true, margin: '-80px' }}
        className="max-w-5xl mx-auto"
      >
        {/* Desktop / tablet horizontal */}
        <div className="hidden md:flex items-stretch gap-0">
          {t.nodes.map((n, i) => {
            const Icon = nodeIcons[n.icon] || Camera
            return (
              <div key={n.title} className="contents">
                <motion.div
                  variants={item}
                  className="glass rounded-2xl p-6 border border-white/10 flex-1 text-center flex flex-col items-center"
                >
                  <div className="w-14 h-14 rounded-2xl bg-primary-500/15 border border-primary-500/30 flex items-center justify-center mb-4">
                    <Icon className="w-7 h-7 text-primary-400" />
                  </div>
                  <h3 className="text-lg font-bold mb-2">{n.title}</h3>
                  <p className="text-sm text-gray-400 leading-relaxed">{n.text}</p>
                </motion.div>
                {i < t.nodes.length - 1 && (
                  <Connector
                    lan={i === 0}
                    label={i === 0 ? t.lanBadge : undefined}
                  />
                )}
              </div>
            )
          })}
        </div>

        {/* Mobile vertical */}
        <div className="md:hidden flex flex-col items-center">
          {t.nodes.map((n, i) => {
            const Icon = nodeIcons[n.icon] || Camera
            return (
              <div key={n.title} className="contents">
                <motion.div
                  variants={item}
                  className="glass rounded-2xl p-5 border border-white/10 w-full text-center"
                >
                  <div className="w-12 h-12 mx-auto rounded-2xl bg-primary-500/15 border border-primary-500/30 flex items-center justify-center mb-3">
                    <Icon className="w-6 h-6 text-primary-400" />
                  </div>
                  <h3 className="text-base font-bold mb-1.5">{n.title}</h3>
                  <p className="text-sm text-gray-400 leading-relaxed">{n.text}</p>
                </motion.div>
                {i < t.nodes.length - 1 && (
                  <Connector
                    vertical
                    lan={i === 0}
                    label={i === 0 ? t.lanBadge : undefined}
                  />
                )}
              </div>
            )
          })}
        </div>
      </motion.div>

      {/* Asistentes */}
      <motion.div
        variants={stagger}
        initial="hidden"
        whileInView="visible"
        viewport={{ once: true, margin: '-60px' }}
        className="max-w-5xl mx-auto mt-20"
      >
        <motion.p variants={item} className="text-center text-sm uppercase tracking-widest text-gray-500 mb-8">
          {t.assistantsKicker}
        </motion.p>
        <div className="grid sm:grid-cols-3 gap-5">
          {t.assistants.map((a) => {
            const Icon = nodeIcons[a.icon] || LifeBuoy
            return (
              <motion.div
                key={a.title}
                variants={item}
                className="glass rounded-2xl p-6 border border-white/10 text-center"
              >
                <div className="w-12 h-12 mx-auto rounded-xl bg-accent-500/15 border border-accent-500/30 flex items-center justify-center mb-4">
                  <Icon className="w-6 h-6 text-accent-400" />
                </div>
                <h3 className="font-bold mb-2">{a.title}</h3>
                <p className="text-sm text-gray-400 leading-relaxed">{a.text}</p>
              </motion.div>
            )
          })}
        </div>
        <motion.p variants={item} className="text-center text-sm text-gray-500 mt-6">
          {t.assistantsNote}
        </motion.p>
      </motion.div>
    </Section>
  )
}

export default LaunchArchitecture
