// Bloque skeleton — shimmer sutil para estados de carga que replican
// el layout real en vez de un spinner genérico.
export default function Skeleton({ className = '' }) {
  return <div className={`animate-pulse rounded-lg bg-white/5 ${className}`} aria-hidden="true" />
}
