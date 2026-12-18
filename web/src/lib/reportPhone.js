export function peruvianMobile(value) {
  const digits = value.replace(/\D/g, '')
  return digits.length === 11 && digits.startsWith('51') ? digits.slice(2) : digits
}

export function reportFromMessages(messages) {
  return messages.find(m => m.role === 'user' && m.meta?.pre_report)?.meta.pre_report
}
