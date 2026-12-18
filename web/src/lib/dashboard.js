import { isStaffToken, isSuperAdmin } from './jwt.js'

export function roleRedirect(token, requiredRole) {
  if (!token) return null
  const staff = isStaffToken(token)
  if (requiredRole === 'staff' && !staff) return '/mi-cuenta'
  if (requiredRole === 'citizen' && staff && !isSuperAdmin(token)) return '/dashboard'
  return null
}

export function scopeZeroCause(stats) {
  const scope = stats?.scope
  if (!scope || !scope.restricted) return null
  if ((scope.districts || []).length === 0) return 'no-jurisdiction'
  if ((scope.visible_sites || 0) === 0) return 'no-federated-sites'
  if ((scope.visible_cameras || 0) === 0) return 'no-cameras'
  if ((stats.active_cameras || 0) === 0) return 'cameras-offline'
  return null
}

export function refreshCountdownSeconds(lastRefreshAt, now, intervalMs = 5000) {
  if (!lastRefreshAt) return 0
  const elapsed = now - lastRefreshAt
  return Math.max(0, Math.ceil((intervalMs - elapsed) / 1000))
}

export function districtLabel(districts) {
  return (districts || [])
    .map((d) => d.name || d.code)
    .filter(Boolean)
    .join(' · ')
}
