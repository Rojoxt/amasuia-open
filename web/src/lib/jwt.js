// Decodifica el payload JWT sin verificar firma — solo para routing de UI.
// La verificación real la hace amasuia-api server-side.
export function decodeJwt(token) {
  try {
    const payload = token.split('.')[1]
    return JSON.parse(atob(payload.replace(/-/g, '+').replace(/_/g, '/')))
  } catch {
    return null
  }
}

// Staff = rol RBAC de staff — los tokens reales de identity-service
// llevan `roles: ["POLICE", ...]`. El claim `products` NO acredita
// staff: desde 2026-12-17 identity lo emite también a ciudadanos
// (entitlement por producto — un vecino con products:["amasuia"] es
// vecino, no operador). Espejo de STAFF_ROLES del API.
const STAFF_ROLES = new Set([
  'police', 'pnp', 'autoridad', 'serenazgo',
  'admin', 'platform_admin', 'superadmin', 'amasuia_superadmin', 'operator', 'staff', 'owner',
])
function rolesOf(claims) {
  const roles = Array.isArray(claims?.roles) ? claims.roles : []
  return [...roles, claims?.role].filter(Boolean).map(r => String(r).toLowerCase())
}

export function isSuperAdmin(token) {
  return rolesOf(decodeJwt(token)).some(role => ['superadmin', 'amasuia_superadmin'].includes(role))
}

export function isRegistrationAdmin(token) {
  return rolesOf(decodeJwt(token)).some(role =>
    ['admin', 'platform_admin', 'superadmin', 'amasuia_superadmin'].includes(role))
}

export function isPlatformToken(token) {
  return rolesOf(decodeJwt(token)).some(role =>
    ['admin', 'platform_admin', 'superadmin', 'amasuia_superadmin', 'operator'].includes(role))
}

export function isStaffToken(token) {
  return rolesOf(decodeJwt(token)).some(r => STAFF_ROLES.has(r))
}
