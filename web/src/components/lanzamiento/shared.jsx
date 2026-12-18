import { useEffect, useRef } from 'react'
import { motion, useInView, useMotionValue, useTransform, animate } from 'framer-motion'

import { stagger, item } from './anim'

export function Section({ id, children, className = '' }) {
  return (
    <section id={id} className={`relative py-24 md:py-32 overflow-hidden ${className}`}>
      <div className="container mx-auto px-6 relative z-10">{children}</div>
    </section>
  )
}

export function SectionTitle({ title, highlight, description, center = true }) {
  return (
    <motion.div
      variants={stagger}
      initial="hidden"
      whileInView="visible"
      viewport={{ once: true, margin: '-80px' }}
      className={`mb-14 ${center ? 'text-center' : ''}`}
    >
      <motion.h2 variants={item} className="text-4xl md:text-5xl font-bold leading-tight">
        {title}
        {highlight && <span className="gradient-text block mt-2">{highlight}</span>}
      </motion.h2>
      {description && (
        <motion.p variants={item} className="text-lg text-gray-400 mt-4 max-w-3xl mx-auto">
          {description}
        </motion.p>
      )}
    </motion.div>
  )
}

// Fade puro (patrón más repetido): opacity 0→1 al entrar en viewport.
export function Fade({ children, className = '', delay = 0 }) {
  return (
    <motion.p
      initial={{ opacity: 0 }}
      whileInView={{ opacity: 1 }}
      viewport={{ once: true }}
      transition={{ delay }}
      className={className}
    >
      {children}
    </motion.p>
  )
}

// Contador animado: dispara al entrar en viewport; usa motionValue para
// no re-renderizar por frame (framer renderiza el transform, no React).
export function Counter({ from = 0, to = 100, duration = 2, format = (v) => Math.round(v).toLocaleString('es-PE'), className = '' }) {
  const ref = useRef(null)
  const inView = useInView(ref, { once: true, margin: '-60px' })
  const mv = useMotionValue(from)
  const text = useTransform(mv, format)

  useEffect(() => {
    if (!inView) return
    const controls = animate(mv, to, { duration, ease: 'easeOut' })
    return controls.stop
  }, [inView, mv, to, duration])

  return <motion.span ref={ref} className={className}>{text}</motion.span>
}
