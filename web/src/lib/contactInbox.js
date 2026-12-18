export function contactPreview(row) {
  return String(row.mensaje ?? '').replace(/\n\nactor: [^\n]*$/, '').trim()
}

export function matchingContacts(rows, query) {
  const value = query.trim().toLowerCase()
  if (!value) return rows
  if (/^#?\d+$/.test(value)) return rows.filter(row => String(row.id) === value.replace(/^#/, ''))
  return rows.filter(row => contactPreview(row).toLowerCase().includes(value))
}
