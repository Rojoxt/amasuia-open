// Piezas gráficas animadas para los casos de uso — mismo lenguaje
// visual que AxisArtwork de jair-web: figuras sólidas minimalistas,
// fondo oscuro y animaciones CSS (index.css). Cada escena es una
// metáfora geométrica del caso, no una ilustración literal.

export function UseCaseArtwork({ scene, color = '#f97316' }) {
  const id = `uc-${scene}`
  return (
    <svg
      className="w-full h-full block"
      viewBox="0 0 400 210"
      preserveAspectRatio="xMidYMid slice"
      fill="none"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={`bg-${id}`} x1="0" y1="0" x2="400" y2="210" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#29252a" />
          <stop offset="55%" stopColor="#19191f" />
          <stop offset="100%" stopColor="#0f0f14" />
        </linearGradient>
        <radialGradient id={`glow-${id}`} cx="70%" cy="30%" r="60%">
          <stop offset="0%" stopColor={color} stopOpacity="0.34" />
          <stop offset="60%" stopColor="#f97316" stopOpacity="0.14" />
          <stop offset="100%" stopColor="#19191f" stopOpacity="0" />
        </radialGradient>
      </defs>

      <rect width="400" height="210" fill={`url(#bg-${id})`} />
      <rect width="400" height="210" fill={`url(#glow-${id})`} />

      {scene === 'assault' && (
        <g>
          {/* Cámara domo en esquina vigilando */}
          <g className="art-float">
            <rect x="44" y="38" width="14" height="26" rx="4" fill="#302b30" />
            <circle cx="51" cy="72" r="16" fill="#eaf2fd" />
            <circle cx="51" cy="72" r="7" fill={color} />
          </g>
          {/* Haz de visión hacia la escena */}
          <path d="M60 82 L200 150 L150 165 Z" fill={color} opacity="0.14" />
          {/* Figura que huye */}
          <g className="art-float art-delay-1">
            <circle cx="238" cy="118" r="11" fill="#eaf2fd" />
            <rect x="228" y="130" width="20" height="34" rx="9" fill="#eaf2fd" transform="rotate(14 238 147)" />
          </g>
          {/* Alerta: anillos concéntricos pulsando */}
          <circle className="art-pulse" cx="238" cy="150" r="34" stroke="#ef4444" strokeWidth="4" opacity="0.8" />
          <circle className="art-pulse art-delay-2" cx="238" cy="150" r="50" stroke="#ef4444" strokeWidth="3" opacity="0.45" />
          {/* Notificación saliendo */}
          <g className="art-float art-delay-2">
            <rect x="286" y="52" width="70" height="34" rx="9" fill="#ef4444" />
            <rect x="298" y="64" width="30" height="6" rx="3" fill="#ffffff" />
            <rect x="298" y="74" width="46" height="5" rx="2.5" fill="#ffffff" opacity="0.7" />
          </g>
        </g>
      )}

      {scene === 'fight' && (
        <g>
          {/* Dos grupos de figuras enfrentados */}
          <g className="art-float">
            <circle cx="96" cy="110" r="12" fill="#eaf2fd" />
            <rect x="85" y="123" width="22" height="38" rx="10" fill="#eaf2fd" transform="rotate(-12 96 142)" />
            <circle cx="128" cy="122" r="10" fill={color} />
            <rect x="119" y="133" width="18" height="30" rx="8" fill={color} transform="rotate(-8 128 148)" />
          </g>
          <g className="art-float art-delay-2">
            <circle cx="304" cy="110" r="12" fill="#eaf2fd" />
            <rect x="293" y="123" width="22" height="38" rx="10" fill="#eaf2fd" transform="rotate(12 304 142)" />
            <circle cx="272" cy="122" r="10" fill={color} />
            <rect x="263" y="133" width="18" height="30" rx="8" fill={color} transform="rotate(8 272 148)" />
          </g>
          {/* Impacto central: estrella pulsando */}
          <g className="art-pulse">
            <path
              d="M200 96 L207 116 L228 116 L211 129 L217 150 L200 137 L183 150 L189 129 L172 116 L193 116 Z"
              fill="#f59e0b"
            />
          </g>
          <circle className="art-pulse-soft art-delay-1" cx="200" cy="123" r="46" stroke="#f59e0b" strokeWidth="3" opacity="0.4" />
        </g>
      )}

      {scene === 'crowd' && (
        <g>
          {/* Masa de puntos que se densifica hacia el centro */}
          {[
            [70, 150, 7], [95, 138, 8], [122, 152, 7], [148, 132, 9], [172, 148, 8],
            [196, 126, 10], [222, 146, 9], [248, 132, 8], [274, 150, 7], [300, 140, 8],
            [326, 152, 7], [108, 168, 6], [160, 166, 7], [210, 162, 8], [262, 166, 6], [312, 168, 6],
          ].map(([cx, cy, r], i) => (
            <circle
              key={i}
              className={`art-pulse-soft art-delay-${(i % 4) + 1}`}
              cx={cx}
              cy={cy}
              r={r}
              fill={i % 3 === 0 ? color : '#eaf2fd'}
              opacity={0.85}
            />
          ))}
          {/* Onda de expansión del evento */}
          <circle className="art-pulse" cx="200" cy="148" r="72" stroke={color} strokeWidth="3" opacity="0.35" />
          <circle className="art-pulse art-delay-2" cx="200" cy="148" r="98" stroke={color} strokeWidth="2" opacity="0.2" />
          {/* Sensor cenital */}
          <g className="art-float art-delay-1">
            <rect x="188" y="34" width="24" height="14" rx="5" fill="#eaf2fd" />
            <circle cx="200" cy="56" r="6" fill={color} />
          </g>
        </g>
      )}

      {scene === 'pet' && (
        <g>
          {/* Perrito geométrico: cuerpo, cabeza, orejas, cola, patas */}
          <g className="art-float">
            <rect x="150" y="118" width="78" height="34" rx="16" fill="#eaf2fd" />
            <circle cx="234" cy="112" r="17" fill="#eaf2fd" />
            <rect x="226" y="88" width="9" height="16" rx="4" fill="#eaf2fd" transform="rotate(-18 230 96)" />
            <rect x="240" y="88" width="9" height="16" rx="4" fill="#eaf2fd" transform="rotate(18 244 96)" />
            <circle cx="240" cy="110" r="2.6" fill="#19191f" />
            <rect x="156" y="150" width="9" height="20" rx="4" fill="#eaf2fd" />
            <rect x="206" y="150" width="9" height="20" rx="4" fill="#eaf2fd" />
            <rect x="132" y="112" width="22" height="8" rx="4" fill={color} transform="rotate(-32 143 116)" />
            <circle cx="222" cy="126" r="7" fill={color} opacity="0.6" />
          </g>
          {/* Rastro de huellas punteado */}
          <path
            className="art-dash"
            d="M60 178 Q 130 160 185 168 T 330 150"
            stroke={color}
            strokeWidth="4"
            strokeDasharray="2 12"
            strokeLinecap="round"
            opacity="0.7"
          />
          {/* Pin de búsqueda pulsando al final del rastro */}
          <g className="art-pulse art-delay-1">
            <circle cx="332" cy="146" r="13" fill={color} />
            <circle cx="332" cy="146" r="5" fill="#ffffff" />
          </g>
          <circle className="art-pulse-soft art-delay-3" cx="332" cy="146" r="26" stroke={color} strokeWidth="3" opacity="0.4" />
        </g>
      )}

      {scene === 'person' && (
        <g>
          {/* Silueta de persona al centro */}
          <g className="art-float">
            <circle cx="200" cy="96" r="16" fill="#eaf2fd" />
            <rect x="183" y="114" width="34" height="52" rx="15" fill="#eaf2fd" />
          </g>
          {/* Radar de búsqueda: barrido girando + anillos */}
          <g className="art-spin" style={{ transformOrigin: '200px 130px', transformBox: 'view-box' }}>
            <path d="M200 130 L200 56 A74 74 0 0 1 252 78 Z" fill={color} opacity="0.3" />
          </g>
          <circle cx="200" cy="130" r="74" stroke={color} strokeWidth="2.5" opacity="0.4" />
          <circle className="art-pulse-soft" cx="200" cy="130" r="48" stroke={color} strokeWidth="2" opacity="0.5" />
          {/* Puntos de la red que responden */}
          <circle className="art-pulse art-delay-1" cx="278" cy="78" r="6" fill="#f59e0b" />
          <circle className="art-pulse art-delay-3" cx="118" cy="70" r="5" fill={color} />
          <circle className="art-pulse art-delay-2" cx="300" cy="160" r="5" fill={color} />
        </g>
      )}

      {scene === 'search' && (
        <g>
          {/* Tira de evidencia: frames de una línea de tiempo */}
          <g>
            {[72, 118, 164, 210, 256, 302].map((x, i) => (
              <rect
                key={x}
                x={x}
                y="96"
                width="34"
                height="44"
                rx="6"
                fill={i === 3 ? color : '#302b30'}
                opacity={i === 3 ? 0.95 : 0.8}
                className={i === 3 ? 'art-pulse-soft' : undefined}
              />
            ))}
            {/* Frame hallado: marca de verificación */}
            <path d="M218 118 l7 7 l13 -14" stroke="#ffffff" strokeWidth="4.5" strokeLinecap="round" strokeLinejoin="round" />
          </g>
          {/* Cursor de tiempo recorriendo la tira */}
          <rect className="art-pulse-soft art-delay-2" x="70" y="88" width="268" height="3" rx="1.5" fill={color} opacity="0.5" />
          {/* Lupa flotando sobre el frame relevante */}
          <g className="art-float art-delay-1">
            <circle cx="232" cy="106" r="26" fill="#19191f" opacity="0.55" />
            <circle cx="232" cy="106" r="26" stroke="#eaf2fd" strokeWidth="6" />
            <rect x="250" y="124" width="26" height="9" rx="4.5" fill="#eaf2fd" transform="rotate(45 263 128)" />
          </g>
          {/* Escudo de custodia: la evidencia va firmada */}
          <g className="art-float art-delay-3">
            <path
              d="M92 52 l16 -8 l16 8 v14 c0 12 -8 20 -16 24 c-8 -4 -16 -12 -16 -24 Z"
              fill={color}
              opacity="0.9"
            />
            <path d="M100 64 l6 6 l11 -12" stroke="#ffffff" strokeWidth="3.5" strokeLinecap="round" strokeLinejoin="round" />
          </g>
        </g>
      )}
    </svg>
  )
}

export default UseCaseArtwork
