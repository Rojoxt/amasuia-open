// Spinner de carga compartido — reemplaza los "Cargando…" de texto
// plano. `inline` lo deja como <span> para líneas de estado pequeñas.
export default function Spinner({ className = '', size = 'md', inline = false, label = 'Cargando' }) {
  const sz = {
    xs: 'w-3 h-3 border',
    sm: 'w-5 h-5 border-2',
    md: 'w-8 h-8 border-[3px]',
    lg: 'w-12 h-12 border-4',
  }[size]
  const ring = `animate-spin rounded-full border-white/15 border-t-primary-400 ${sz}`
  const status = (
    <>
      {inline
        ? <span className={ring} />
        : <div className={`flex items-center justify-center ${className}`}><div className={ring} /></div>}
      <span className="sr-only">{label}…</span>
    </>
  )
  return inline
    ? <span role="status" className="inline-flex items-center align-middle">{status}</span>
    : <div role="status" className={className}>{status}</div>
}
