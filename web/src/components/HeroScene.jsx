import { motion } from 'framer-motion'

import { useTranslations } from '../lib/translations'

// Escena animada de la promesa comercial: el barrio queda vigilado
// mientras el usuario trabaja en su laptop. Ciclo maestro de 14s:
// una persona cruza la cuadra, la cámara de en medio la detecta,
// el evento vuela a la laptop y aparece como notificación firmada.
const LOOP = 14

const sweepTransition = (delay) => ({
  duration: 5,
  repeat: Infinity,
  ease: 'linear',
  delay,
})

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
    {/* barrido de vigilancia */}
    <motion.g
      style={{ originX: `${cx}px`, originY: `${cy}px` }}
      animate={{ rotate: 360 }}
      transition={sweepTransition(delay)}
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

const HeroScene = ({ language }) => {
  const t = useTranslations(language)
  const s = t.hero.scene

  return (
    <div className="relative w-full" aria-hidden="true">
      <svg viewBox="0 0 520 400" className="w-full h-auto" role="img">
        {/* calle */}
        <line x1="0" y1="318" x2="520" y2="318" stroke="#3f3f46" strokeWidth="2" />
        <line x1="0" y1="330" x2="520" y2="330" stroke="#27272a" strokeWidth="10" strokeDasharray="18 22" opacity="0.7" />

        {/* el barrio */}
        <House x={40} y={252} body="#ef4444" roof="#27272a" />
        <House x={204} y={252} body="#f59e0b" roof="#27272a" />
        <House x={368} y={252} body="#ef4444" roof="#27272a" />

        {/* cámaras en las fachadas */}
        <CameraUnit cx={128} cy={244} delay={0} />
        <CameraUnit cx={292} cy={244} delay={1.6} />
        <CameraUnit cx={456} cy={244} delay={3.2} />

        {/* persona cruzando la cuadra — pasa frente a la casa 2 hacia el 39% del ciclo */}
        <motion.g
          animate={{ x: [-30, -30, 560, 560] }}
          transition={{ duration: LOOP, repeat: Infinity, times: [0, 0.02, 0.82, 1], ease: 'linear' }}
        >
          <circle cx="0" cy="290" r="6" fill="#a1a1aa" />
          <rect x="-4.5" y="297" width="9" height="20" rx="4" fill="#71717a" />
        </motion.g>

        {/* pulso de detección en la cámara central */}
        <motion.circle
          cx="298"
          cy="244"
          r="10"
          fill="none"
          stroke="#ef4444"
          strokeWidth="2.5"
          animate={{ scale: [1, 1, 2.4, 2.4, 1], opacity: [0, 0, 0.9, 0, 0] }}
          transition={{ duration: LOOP, repeat: Infinity, times: [0, 0.37, 0.42, 0.5, 1] }}
          style={{ originX: '298px', originY: '244px' }}
        />

        {/* el evento vuela de la cámara a la laptop */}
        <motion.g
          animate={{
            x: [298, 298, 380, 380],
            y: [244, 244, 292, 292],
            opacity: [0, 0, 1, 0],
            scale: [1, 1, 0.6, 0.6],
          }}
          transition={{ duration: LOOP, repeat: Infinity, times: [0, 0.4, 0.48, 1] }}
        >
          <circle r="7" fill="#ef4444" />
          <circle r="3" fill="#fff" />
        </motion.g>

        {/* tu laptop — el primer plano */}
        <g>
          {/* cabeza y hombros de quien chambea */}
          <motion.g
            animate={{ y: [0, -2.5, 0] }}
            transition={{ duration: 3.2, repeat: Infinity, ease: 'easeInOut' }}
          >
            <circle cx="262" cy="330" r="14" fill="#52525b" />
            <rect x="238" y="344" width="48" height="30" rx="14" fill="#3f3f46" />
          </motion.g>

          {/* pantalla */}
          <rect x="300" y="272" width="168" height="106" rx="9" fill="#09090b" stroke="#52525b" strokeWidth="2.5" />
          {/* líneas de trabajo tecleándose */}
          {[0, 1, 2, 3].map((i) => (
            <motion.rect
              key={i}
              x="312"
              y={288 + i * 14}
              height="6"
              rx="3"
              fill={i === 1 ? '#ef4444' : '#3f3f46'}
              animate={{ width: [20, 110 - i * 18, 110 - i * 18, 20] }}
              transition={{ duration: 4 + i * 0.7, repeat: Infinity, ease: 'easeInOut', delay: i * 0.5 }}
            />
          ))}
          {/* base */}
          <polygon points="288,382 480,382 468,378 300,378" fill="#3f3f46" />
          <rect x="288" y="380" width="192" height="6" rx="3" fill="#52525b" />

          {/* notificación firmada — aparece cuando el evento llega */}
          <motion.g
            animate={{
              opacity: [0, 0, 1, 1, 0, 0],
              y: [-6, -6, 0, 0, -4, -4],
            }}
            transition={{ duration: LOOP, repeat: Infinity, times: [0, 0.48, 0.52, 0.78, 0.84, 1] }}
          >
            <rect x="306" y="276" width="156" height="40" rx="7" fill="#18181b" stroke="#34d399" strokeWidth="1.6" />
            <circle cx="319" cy="289" r="4" fill="#ef4444" />
            <text x="328" y="292" fill="#e4e4e7" fontSize="10" fontFamily="inherit">{s.detection}</text>
            <text x="314" y="308" fill="#34d399" fontSize="9.5" fontFamily="inherit">{s.signed}</text>
          </motion.g>
        </g>
      </svg>
    </div>
  )
}

export default HeroScene
