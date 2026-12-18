import { motion, useReducedMotion } from 'framer-motion'

// Escena cinemática del hero de lanzamiento — mismo lenguaje visual
// que la escena de la landing (barrio, barridos, detección) pero
// contando la cadena completa del piloto: la persona cruza, la cámara
// la detecta, el evento se sella en el edge y sube cifrado a la nube.
// Ciclo maestro de 16s — todo transform/opacity (GPU).
const LOOP = 16

const House = ({ x, y, body, roof }) => (
  <g>
    <rect x={x} y={y} width="76" height="58" rx="4" fill="#18181b" stroke="#3f3f46" strokeWidth="1.5" />
    <polygon points={`${x - 6},${y} ${x + 38},${y - 30} ${x + 82},${y}`} fill={roof} stroke="#3f3f46" strokeWidth="1.5" />
    <rect x={x + 12} y={y + 16} width="16" height="16" rx="2" fill={body} opacity="0.55" />
    <rect x={x + 44} y={y + 26} width="18" height="32" rx="2" fill="#27272a" stroke="#3f3f46" strokeWidth="1" />
  </g>
)

const CameraUnit = ({ cx, cy, delay }) => (
  <g>
    <motion.g
      style={{ originX: `${cx}px`, originY: `${cy}px` }}
      animate={{ rotate: 360 }}
      transition={{ duration: 5, repeat: Infinity, ease: 'linear', delay }}
    >
      <polygon
        points={`${cx},${cy} ${cx + 34},${cy - 12} ${cx + 34},${cy + 12}`}
        fill="#ef4444"
        opacity="0.14"
      />
    </motion.g>
    <rect x={cx - 7} y={cy - 5} width="16" height="11" rx="3" fill="#27272a" stroke="#ef4444" strokeWidth="1.4" />
    <circle cx={cx + 6} cy={cy + 0.5} r="2.6" fill="#ef4444" />
  </g>
)

const LaunchNeighborhoodScene = () => {
  const reduce = useReducedMotion()
  if (reduce) return null

  return (
    <div className="relative w-full max-w-3xl mx-auto" aria-hidden="true">
      <svg viewBox="0 0 640 330" className="w-full h-auto" role="img">
        {/* nube de custodia — destino del evento sellado */}
        <g opacity="0.9">
          <ellipse cx="480" cy="52" rx="52" ry="22" fill="#18181b" stroke="#3f3f46" strokeWidth="1.5" />
          <ellipse cx="452" cy="60" rx="30" ry="16" fill="#18181b" stroke="#3f3f46" strokeWidth="1.5" />
          <ellipse cx="508" cy="60" rx="30" ry="16" fill="#18181b" stroke="#3f3f46" strokeWidth="1.5" />
          {/* escudo-candado: la nube solo custodia, no ve */}
          <rect x="468" y="44" width="24" height="18" rx="3" fill="none" stroke="#34d399" strokeWidth="1.8" />
          <path d="M 473 44 v-4 a 7 7 0 0 1 14 0 v4" fill="none" stroke="#34d399" strokeWidth="1.8" />
        </g>

        {/* calle */}
        <line x1="0" y1="298" x2="640" y2="298" stroke="#3f3f46" strokeWidth="2" />
        <line x1="0" y1="310" x2="640" y2="310" stroke="#27272a" strokeWidth="10" strokeDasharray="18 22" opacity="0.7" />

        {/* el barrio */}
        <House x={52} y={232} body="#ef4444" roof="#27272a" />
        <House x={252} y={232} body="#f59e0b" roof="#27272a" />
        <House x={452} y={232} body="#ef4444" roof="#27272a" />

        {/* cámaras barriendo */}
        <CameraUnit cx={140} cy={224} delay={0} />
        <CameraUnit cx={340} cy={224} delay={1.6} />
        <CameraUnit cx={540} cy={224} delay={3.2} />

        {/* el edge — caja bajo la cámara central: sella antes de internet */}
        <g>
          <rect x="318" y="240" width="44" height="30" rx="5" fill="#09090b" stroke="#34d399" strokeWidth="1.6" />
          <motion.rect
            x="326" y="250" width="10" height="10" rx="2"
            fill="#34d399"
            animate={{ opacity: [0.25, 1, 0.25] }}
            transition={{ duration: 1.6, repeat: Infinity }}
          />
          <rect x="341" y="250" width="14" height="4" rx="2" fill="#27272a" />
          <rect x="341" y="257" width="10" height="4" rx="2" fill="#27272a" />
        </g>

        {/* persona cruzando la cuadra */}
        <motion.g
          animate={{ x: [-30, -30, 680, 680] }}
          transition={{ duration: LOOP, repeat: Infinity, times: [0, 0.02, 0.82, 1], ease: 'linear' }}
        >
          <circle cx="0" cy="270" r="6" fill="#a1a1aa" />
          <rect x="-4.5" y="277" width="9" height="20" rx="4" fill="#71717a" />
        </motion.g>

        {/* bounding box de detección — aparece al pasar frente a la casa central (~39% del ciclo) */}
        <motion.g
          animate={{ opacity: [0, 0, 0.95, 0.95, 0, 0] }}
          transition={{ duration: LOOP, repeat: Infinity, times: [0, 0.37, 0.4, 0.5, 0.55, 1] }}
        >
          <motion.rect
            x="-12" y="256" width="24" height="46" rx="2"
            fill="none" stroke="#ef4444" strokeWidth="2"
            animate={{ x: [-30, -30, 680, 680] }}
            transition={{ duration: LOOP, repeat: Infinity, times: [0, 0.02, 0.82, 1], ease: 'linear' }}
          />
          <motion.g
            animate={{ x: [-30, -30, 680, 680] }}
            transition={{ duration: LOOP, repeat: Infinity, times: [0, 0.02, 0.82, 1], ease: 'linear' }}
          >
            <rect x="-12" y="246" width="42" height="9" rx="2" fill="#ef4444" />
            <text x="-8" y="253.5" fontSize="7" fill="#fff" fontFamily="monospace">persona</text>
          </motion.g>
        </motion.g>

        {/* pulso de detección en la cámara central */}
        <motion.circle
          cx="346" cy="224" r="10"
          fill="none" stroke="#ef4444" strokeWidth="2.5"
          animate={{ scale: [1, 1, 2.4, 2.4, 1], opacity: [0, 0, 0.9, 0, 0] }}
          transition={{ duration: LOOP, repeat: Infinity, times: [0, 0.37, 0.42, 0.5, 1] }}
          style={{ originX: '346px', originY: '224px' }}
        />

        {/* el evento sellado sube del edge a la nube — verde: ya cifrado */}
        <motion.g
          animate={{
            x: [340, 340, 480, 480],
            y: [255, 255, 62, 62],
            opacity: [0, 0, 1, 0],
          }}
          transition={{ duration: LOOP, repeat: Infinity, times: [0, 0.44, 0.56, 1], ease: 'easeIn' }}
        >
          <circle r="7" fill="#34d399" />
          <rect x="-3" y="-2" width="6" height="5" rx="1" fill="#09090b" />
          <path d="M -2 -2 v-1.5 a 2 2 0 0 1 4 0 v1.5" fill="none" stroke="#09090b" strokeWidth="1" />
        </motion.g>

        {/* halo de llegada a la nube */}
        <motion.circle
          cx="480" cy="58" r="16"
          fill="none" stroke="#34d399" strokeWidth="2"
          animate={{ scale: [1, 1, 1.9], opacity: [0, 0, 0] }}
          transition={{ duration: LOOP, repeat: Infinity, times: [0, 0.55, 0.62], }}
          style={{ originX: '480px', originY: '58px' }}
        />
      </svg>
    </div>
  )
}

export default LaunchNeighborhoodScene
