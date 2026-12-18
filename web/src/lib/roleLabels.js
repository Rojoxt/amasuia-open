// Etiquetas y estilos para roles de identity (membresías de org).
const ROLE_LABEL = {
  platform_admin: 'Admin plataforma',
  amasuia_superadmin: 'Superadmin',
  superadmin: 'Superadmin',
  admin: 'Admin',
  operator: 'Operador',
  staff: 'Staff',
  owner: 'Propietario',
  police: 'Policía',
  pnp: 'Policía',
  autoridad: 'Autoridad',
  serenazgo: 'Serenazgo',
}

const PLATFORM = new Set(['platform_admin', 'amasuia_superadmin', 'superadmin', 'admin', 'operator'])
const AUTHORITY = new Set(['police', 'pnp', 'autoridad', 'serenazgo'])

export function roleLabel(role) {
  return ROLE_LABEL[role] || role
}

export function roleChipCls(role) {
  if (PLATFORM.has(role)) return 'bg-primary-500/15 text-primary-300 border-primary-500/30'
  if (AUTHORITY.has(role)) return 'bg-amber-500/15 text-amber-300 border-amber-500/30'
  return 'bg-white/5 text-gray-300 border-white/10'
}

// organizations: [{org, role, products}] → chips únicas {role, label, org}
export function roleChips(organizations) {
  const seen = new Map()
  for (const o of organizations || []) {
    if (!o.role) continue
    const key = `${o.role}|${o.org || ''}`
    if (!seen.has(key)) seen.set(key, { role: o.role, label: roleLabel(o.role), org: o.org })
  }
  return [...seen.values()]
}
