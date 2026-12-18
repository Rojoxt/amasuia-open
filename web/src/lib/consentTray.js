export function groupPendingConsent(orders) {
  const groups = new Map()
  for (const order of orders) {
    const key = order.request_id == null
      ? `target-${order.target_id}`
      : `request-${order.request_id}`
    if (!groups.has(key)) groups.set(key, { key, targets: [] })
    groups.get(key).targets.push(order)
  }
  return [...groups.values()]
}

export function selectedConsentTargets(targets, selection) {
  return targets.filter(target => selection.has(target.target_id)).map(target => target.target_id)
}
