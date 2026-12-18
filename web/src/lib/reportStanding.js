export function reportSuspensionFromError(error) {
  const detail = error?.response?.data?.detail
  if (error?.response?.status !== 403 || detail?.error !== 'reports_suspended') return null
  return detail
}
