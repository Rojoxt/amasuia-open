// Arte SVG animado para las cards de la landing — reemplaza los íconos
// Lucide estáticos. Loops continuos sutiles (transform/opacity, GPU-friendly),
// rellenos con gradientes de marca, respeta prefers-reduced-motion.
import { useId } from 'react'

const CSS = `
@keyframes ca-rotate { from { transform: rotate(0deg) } to { transform: rotate(360deg) } }
@keyframes ca-pulse { 0%,100% { opacity: .25 } 50% { opacity: 1 } }
@keyframes ca-sweep { 0% { transform: rotate(0deg) } 100% { transform: rotate(360deg) } }
@keyframes ca-ring { 0% { transform: scale(.35); opacity: .9 } 100% { transform: scale(1.6); opacity: 0 } }
@keyframes ca-dash { to { stroke-dashoffset: -24 } }
@keyframes ca-travel { 0% { offset-distance: 0%; opacity: 0 } 12% { opacity: 1 } 88% { opacity: 1 } 100% { offset-distance: 100%; opacity: 0 } }
@keyframes ca-scan { 0%,100% { transform: translateY(0) } 50% { transform: translateY(56px) } }
@keyframes ca-wave { 0% { transform: scaleY(.35) } 50% { transform: scaleY(1) } 100% { transform: scaleY(.35) } }
@keyframes ca-flow { 0% { transform: translateX(0); opacity: 0 } 15% { opacity: 1 } 85% { opacity: 1 } 100% { transform: translateX(150px); opacity: 0 } }
@keyframes ca-glowpulse { 0%,100% { opacity: .5 } 50% { opacity: 1 } }
@media (prefers-reduced-motion: reduce) {
  .ca-anim, .ca-anim * { animation: none !important }
}
`

let injected = false
function injectCss() {
  if (injected || typeof document === 'undefined') return
  if (!document.getElementById('cardart-css')) {
    const el = document.createElement('style')
    el.id = 'cardart-css'
    el.textContent = CSS
    document.head.appendChild(el)
  }
  injected = true
}

const Frame = ({ children, uid, className }) => (
  <svg
    viewBox="0 0 320 176"
    className={className || 'w-full h-full'}
    role="img"
    aria-hidden="true"
    fill="none"
  >
    <defs>
      <linearGradient id={`${uid}-brand`} x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stopColor="#f97316" />
        <stop offset="55%" stopColor="#ef4444" />
        <stop offset="100%" stopColor="#f59e0b" />
      </linearGradient>
      <linearGradient id={`${uid}-soft`} x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stopColor="#fb923c" stopOpacity=".9" />
        <stop offset="100%" stopColor="#dc2626" stopOpacity=".55" />
      </linearGradient>
      <radialGradient id={`${uid}-glow`} cx=".5" cy=".5" r=".5">
        <stop offset="0%" stopColor="#fb923c" stopOpacity=".5" />
        <stop offset="100%" stopColor="#fb923c" stopOpacity="0" />
      </radialGradient>
    </defs>
    <rect x="0" y="0" width="320" height="176" rx="14" fill={`url(#${uid}-glow)`} opacity=".35" />
    {children}
  </svg>
)

/* Cámara con cono de visión y barrido de detección */
const CameraScene = ({ uid }) => (
  <>
    <path d="M60 128 L160 44 L160 128 Z" fill={`url(#${uid}-soft)`} opacity=".22" />
    <g className="ca-anim" style={{ transformOrigin: '160px 44px', animation: 'ca-scan 5s ease-in-out infinite' }}>
      <line x1="160" y1="58" x2="160" y2="118" stroke="#fdba74" strokeWidth="1.6" opacity=".8" />
    </g>
    <rect x="28" y="78" width="64" height="40" rx="9" fill={`url(#${uid}-brand)`} />
    <circle cx="60" cy="98" r="13" fill="#19191f" />
    <circle cx="60" cy="98" r="7" fill="#27272a" />
    <circle className="ca-anim" cx="60" cy="98" r="4" fill="#fdba74" style={{ animation: 'ca-glowpulse 2.4s ease-in-out infinite' }} />
    <rect x="86" y="86" width="14" height="24" rx="4" fill="#dc2626" opacity=".85" />
    <rect x="52" y="118" width="16" height="20" rx="3" fill="#334155" />
    <circle cx="222" cy="92" r="10" fill="none" stroke="#fdba74" strokeWidth="2" opacity=".9" />
    <rect x="212" y="82" width="20" height="20" rx="4" fill="none" stroke={`url(#${uid}-brand)`} strokeWidth="2.4" strokeDasharray="6 4" className="ca-anim" style={{ animation: 'ca-dash 1.6s linear infinite' }} />
    <circle cx="222" cy="92" r="3.4" fill="#fbbf24" className="ca-anim" style={{ animation: 'ca-pulse 2s ease-in-out infinite' }} />
    {[0, 1].map((i) => (
      <circle key={i} cx="222" cy="92" r="16" fill="none" stroke="#fb923c" strokeWidth="1.4" className="ca-anim"
        style={{ transformOrigin: '222px 92px', animation: `ca-ring 2.8s ease-out ${i * 1.4}s infinite` }} />
    ))}
  </>
)

/* Red neuronal con pulsos viajando — IA */
const BrainScene = ({ uid }) => {
  const nodes = [
    [70, 50], [70, 88], [70, 126],
    [150, 66], [150, 110],
    [232, 52], [232, 88], [232, 124],
  ]
  const links = [
    [0, 3], [0, 4], [1, 3], [1, 4], [2, 3], [2, 4],
    [3, 5], [3, 6], [4, 6], [4, 7],
  ]
  return (
    <>
      {links.map(([a, b], i) => {
        const [x1, y1] = nodes[a]
        const [x2, y2] = nodes[b]
        return (
          <g key={i}>
            <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="#7c2d12" strokeWidth="1.4" opacity=".65" />
            <circle r="3.2" fill="#fdba74" className="ca-anim"
              style={{ offsetPath: `path('M${x1} ${y1} L${x2} ${y2}')`, animation: `ca-travel ${2.6 + (i % 4) * 0.7}s linear ${i * 0.45}s infinite` }} />
          </g>
        )
      })}
      {nodes.map(([x, y], i) => (
        <g key={i}>
          <circle cx={x} cy={y} r="11" fill={`url(#${uid}-brand)`} opacity=".28" className="ca-anim"
            style={{ animation: `ca-pulse ${2.2 + (i % 3) * 0.5}s ease-in-out ${i * 0.3}s infinite` }} />
          <circle cx={x} cy={y} r="6.5" fill={`url(#${uid}-brand)`} />
        </g>
      ))}
    </>
  )
}

/* Escudo con anillo protector giratorio y verificación */
const ShieldScene = ({ uid }) => (
  <>
    <ellipse cx="160" cy="88" rx="86" ry="62" fill="none" stroke="#fb923c" strokeWidth="1.6" strokeDasharray="10 8" opacity=".7"
      className="ca-anim" style={{ transformOrigin: '160px 88px', animation: 'ca-rotate 14s linear infinite' }} />
    <ellipse cx="160" cy="88" rx="104" ry="74" fill="none" stroke="#ef4444" strokeWidth="1" strokeDasharray="4 10" opacity=".4"
      className="ca-anim" style={{ transformOrigin: '160px 88px', animation: 'ca-rotate 22s linear infinite reverse' }} />
    <path d="M160 38 L198 54 V92 C198 118 181 134 160 142 C139 134 122 118 122 92 V54 Z" fill={`url(#${uid}-brand)`} />
    <path d="M160 48 L189 60 V91 C189 112 176 125 160 132 C144 125 131 112 131 91 V60 Z" fill="#19191f" opacity=".55" />
    <path d="M146 88 L156 99 L177 74" stroke="#fbbf24" strokeWidth="6" strokeLinecap="round" strokeLinejoin="round" fill="none" />
    {[0, 1].map((i) => (
      <circle key={i} cx="160" cy="88" r="40" fill="none" stroke="#fdba74" strokeWidth="1.2" className="ca-anim"
        style={{ transformOrigin: '160px 88px', animation: `ca-ring 3.4s ease-out ${i * 1.7}s infinite` }} />
    ))}
  </>
)

/* Rayo de alerta con ondas expansivas */
const ZapScene = ({ uid }) => (
  <>
    {[40, 70, 100].map((r, i) => (
      <circle key={i} cx="160" cy="88" r={r} fill="none" stroke="#fb923c" strokeWidth="1.4" className="ca-anim"
        style={{ transformOrigin: '160px 88px', animation: `ca-ring 3s ease-out ${i}s infinite` }} />
    ))}
    <path d="M172 40 L128 96 H156 L146 138 L194 76 H164 Z" fill={`url(#${uid}-brand)`} stroke="#fdba74" strokeWidth="2" strokeLinejoin="round" />
    <path d="M172 40 L128 96 H156 L146 138 L194 76 H164 Z" fill="#fbbf24" opacity=".35" className="ca-anim"
      style={{ animation: 'ca-pulse 1.8s ease-in-out infinite' }} />
  </>
)

/* Mapa de zonas con densidad pulsante */
const MapScene = ({ uid }) => {
  const cells = []
  for (let r = 0; r < 4; r++) {
    for (let c = 0; c < 7; c++) {
      const heat = Math.max(0, 1 - Math.hypot(c - 4, r - 1.4) / 3.4)
      cells.push({ x: 56 + c * 30, y: 34 + r * 30, heat })
    }
  }
  return (
    <>
      {cells.map((cell, i) => (
        <rect key={i} x={cell.x} y={cell.y} width="24" height="24" rx="5"
          fill={`url(#${uid}-soft)`} opacity={0.1 + cell.heat * 0.75}
          className={cell.heat > 0.4 ? 'ca-anim' : undefined}
          style={cell.heat > 0.4 ? { animation: `ca-pulse ${2 + cell.heat}s ease-in-out ${i * 0.12}s infinite` } : undefined} />
      ))}
      <path d="M176 62 c0-9 7-16 16-16 s16 7 16 16 c0 12-16 26-16 26 s-16-14-16-26z" fill={`url(#${uid}-brand)`} transform="translate(-8 4) scale(.8)" />
      <circle cx="145" cy="56" r="5" fill="#19191f" />
    </>
  )
}

/* Check circular que se traza — verificación/confirmación */
const CheckScene = ({ uid }) => (
  <>
    <circle cx="160" cy="88" r="52" fill="none" stroke={`url(#${uid}-brand)`} strokeWidth="5" strokeDasharray="327" strokeDashoffset="40"
      strokeLinecap="round" className="ca-anim" style={{ transformOrigin: '160px 88px', animation: 'ca-rotate 9s linear infinite' }} />
    <circle cx="160" cy="88" r="40" fill={`url(#${uid}-soft)`} opacity=".3" className="ca-anim"
      style={{ animation: 'ca-pulse 3s ease-in-out infinite' }} />
    <path d="M138 89 L154 106 L186 70" stroke={`url(#${uid}-brand)`} strokeWidth="9" strokeLinecap="round" strokeLinejoin="round" fill="none" />
    {[0, 1, 2].map((i) => (
      <circle key={i} cx={106 + i * 54} cy="142" r="4" fill="#fdba74" className="ca-anim"
        style={{ animation: `ca-pulse 1.8s ease-in-out ${i * 0.4}s infinite` }} />
    ))}
  </>
)

/* Ojo con barrido de vigilancia continua */
const EyeScene = ({ uid }) => (
  <>
    <path d="M88 88 C112 54 208 54 232 88 C208 122 112 122 88 88 Z" fill={`url(#${uid}-soft)`} opacity=".85" />
    <path d="M88 88 C112 54 208 54 232 88 C208 122 112 122 88 88 Z" fill="none" stroke="#fdba74" strokeWidth="2.4" />
    <circle cx="160" cy="88" r="24" fill="#19191f" />
    <circle cx="160" cy="88" r="12" fill={`url(#${uid}-brand)`} className="ca-anim"
      style={{ animation: 'ca-glowpulse 2.6s ease-in-out infinite' }} />
    <circle cx="166" cy="82" r="4" fill="#fff7ed" opacity=".9" />
    <g className="ca-anim" style={{ transformOrigin: '160px 88px', animation: 'ca-sweep 6s linear infinite' }}>
      <line x1="160" y1="88" x2="160" y2="34" stroke="#fbbf24" strokeWidth="2" opacity=".85" />
      <path d="M160 88 L160 34 A54 54 0 0 1 197 47 Z" fill="#fbbf24" opacity=".16" />
    </g>
    <circle cx="160" cy="88" r="54" fill="none" stroke="#fb923c" strokeWidth="1" strokeDasharray="3 9" opacity=".5" />
  </>
)

/* Línea de actividad — pulso de monitoreo continuo */
const ActivityScene = ({ uid }) => {
  const bars = [18, 34, 52, 30, 62, 44, 24, 56, 38, 48, 28, 60]
  return (
    <>
      <line x1="50" y1="88" x2="270" y2="88" stroke="#7c2d12" strokeWidth="1.4" opacity=".6" />
      {bars.map((h, i) => (
        <rect key={i} x={62 + i * 17} y={88 - h / 2} width="8" height={h} rx="3.5"
          fill={`url(#${uid}-soft)`} className="ca-anim"
          style={{ transformOrigin: `${66 + i * 17}px 88px`, animation: `ca-wave ${1.6 + (i % 4) * 0.35}s ease-in-out ${i * 0.18}s infinite` }} />
      ))}
      <path d="M50 88 H96 L112 52 L128 116 L142 70 L152 96 L160 88 H270" fill="none"
        stroke={`url(#${uid}-brand)`} strokeWidth="3.4" strokeLinecap="round" strokeLinejoin="round"
        strokeDasharray="300" className="ca-anim" style={{ animation: 'ca-dash 2.6s linear infinite' }} />
    </>
  )
}

/* Figuras correlacionadas — multi-cámara/personas enlazadas */
const UsersScene = ({ uid }) => {
  const people = [[92, 96], [160, 62], [228, 96]]
  return (
    <>
      {[[0, 1], [1, 2], [0, 2]].map(([a, b], i) => {
        const [x1, y1] = people[a]
        const [x2, y2] = people[b]
        return (
          <g key={i}>
            <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="#7c2d12" strokeWidth="1.6" strokeDasharray="5 5" opacity=".8" />
            <circle r="3.4" fill="#fbbf24" className="ca-anim"
              style={{ offsetPath: `path('M${x1} ${y1} L${x2} ${y2}')`, animation: `ca-travel ${2.4 + i * 0.6}s linear ${i * 0.8}s infinite` }} />
          </g>
        )
      })}
      {people.map(([x, y], i) => (
        <g key={i}>
          <circle cx={x} cy={y} r="24" fill="none" stroke={`url(#${uid}-brand)`} strokeWidth="1.6" className="ca-anim"
            style={{ transformOrigin: `${x}px ${y}px`, animation: `ca-ring 3.2s ease-out ${i * 1.05}s infinite` }} />
          <circle cx={x} cy={y - 7} r="9" fill={`url(#${uid}-brand)`} />
          <path d={`M${x - 13} ${y + 16} c0-9 6-15 13-15 s13 6 13 15 z`} fill={`url(#${uid}-soft)`} />
        </g>
      ))}
    </>
  )
}

/* Candado zero-access con anillo giratorio */
const LockScene = ({ uid }) => (
  <>
    <ellipse cx="160" cy="90" rx="88" ry="60" fill="none" stroke="#fb923c" strokeWidth="1.4" strokeDasharray="12 9" opacity=".55"
      className="ca-anim" style={{ transformOrigin: '160px 90px', animation: 'ca-rotate 16s linear infinite' }} />
    <rect x="128" y="76" width="64" height="54" rx="10" fill={`url(#${uid}-brand)`} />
    <path d="M140 76 V60 c0-13 9-22 20-22 s20 9 20 22 v16" fill="none" stroke={`url(#${uid}-brand)`} strokeWidth="9" strokeLinecap="round" />
    <circle cx="160" cy="99" r="8" fill="#19191f" />
    <rect x="157" y="102" width="6" height="14" rx="3" fill="#19191f" />
    <circle cx="160" cy="99" r="4" fill="#fbbf24" className="ca-anim" style={{ animation: 'ca-glowpulse 2.2s ease-in-out infinite' }} />
    {[64, 96, 224, 256].map((x, i) => (
      <g key={i} className="ca-anim" style={{ animation: `ca-pulse 2.6s ease-in-out ${i * 0.65}s infinite` }}>
        <rect x={x - 7} y={128 + (i % 2) * 8} width="14" height="10" rx="2.5" fill="#334155" stroke="#fb923c" strokeWidth="1.2" />
        <circle cx={x} cy={133 + (i % 2) * 8} r="1.8" fill="#fbbf24" />
      </g>
    ))}
  </>
)

/* Pin radiando sobre grilla — autoridades cercanas/geolocalización */
const MapPinScene = ({ uid }) => (
  <>
    {[0, 1, 2, 3].map((i) => (
      <line key={`h${i}`} x1="60" y1={48 + i * 28} x2="260" y2={48 + i * 28} stroke="#7c2d12" strokeWidth="1" opacity=".45" />
    ))}
    {[0, 1, 2, 3, 4, 5].map((i) => (
      <line key={`v${i}`} x1={60 + i * 40} y1="40" x2={60 + i * 40} y2="140" stroke="#7c2d12" strokeWidth="1" opacity=".45" />
    ))}
    {[0, 1].map((i) => (
      <circle key={i} cx="160" cy="96" r="22" fill="none" stroke="#fb923c" strokeWidth="1.6" className="ca-anim"
        style={{ transformOrigin: '160px 96px', animation: `ca-ring 2.8s ease-out ${i * 1.4}s infinite` }} />
    ))}
    <path d="M160 52 c-14 0-24 10-24 23 0 17 24 37 24 37 s24-20 24-37 c0-13-10-23-24-23z" fill={`url(#${uid}-brand)`} />
    <circle cx="160" cy="75" r="9" fill="#19191f" />
    <circle cx="160" cy="75" r="4" fill="#fbbf24" className="ca-anim" style={{ animation: 'ca-glowpulse 2s ease-in-out infinite' }} />
    <path d="M236 118 l8-8 m0 8 l-8-8" stroke="#fdba74" strokeWidth="3" strokeLinecap="round" className="ca-anim"
      style={{ animation: 'ca-pulse 1.6s ease-in-out infinite' }} />
  </>
)

/* Campana con ondas de alerta */
const BellScene = ({ uid }) => (
  <>
    <path d="M160 44 c-20 0-30 15-30 34 0 18-6 26-12 30 h84 c-6-4-12-12-12-30 0-19-10-34-30-34z" fill={`url(#${uid}-brand)`} />
    <circle cx="160" cy="118" r="8" fill={`url(#${uid}-soft)`} />
    <rect x="154" y="34" width="12" height="10" rx="4" fill="#fbbf24" />
    {[0, 1].map((i) => (
      <g key={i}>
        <path d={`M${118 - i * 6} ${70 - i * 4} q-10 14 0 30`} stroke="#fdba74" strokeWidth="3" fill="none" strokeLinecap="round"
          className="ca-anim" style={{ animation: `ca-pulse 1.5s ease-in-out ${i * 0.3}s infinite` }} />
        <path d={`M${202 + i * 6} ${70 - i * 4} q10 14 0 30`} stroke="#fdba74" strokeWidth="3" fill="none" strokeLinecap="round"
          className="ca-anim" style={{ animation: `ca-pulse 1.5s ease-in-out ${i * 0.3 + 0.2}s infinite` }} />
      </g>
    ))}
  </>
)

const SCENES = {
  Camera: CameraScene,
  Brain: BrainScene,
  Shield: ShieldScene,
  Zap: ZapScene,
  Map: MapScene,
  CheckCircle: CheckScene,
  Eye: EyeScene,
  Activity: ActivityScene,
  Users: UsersScene,
  Lock: LockScene,
  MapPin: MapPinScene,
  Bell: BellScene,
}

// Ilustración animada de card — escena elegida por nombre de ícono
// (el mismo namespace que ya usan las translations).
const CardArt = ({ icon, className }) => {
  injectCss()
  const uid = useId().replace(/[^a-zA-Z0-9]/g, '')
  const Scene = SCENES[icon] || ShieldScene
  return (
    <div className={`card-art ${className || ''}`}>
      <Frame uid={uid}>
        <Scene uid={uid} />
      </Frame>
    </div>
  )
}

export default CardArt
