export function chatLocationLabel(location) {
  return location?.label?.trim() || 'Ubicación compartida'
}

export function describeChatLocation(content = '', locations = []) {
  return content.replace(
    /(?<![\d.])(-?\d{1,2}\.\d{2,})\s*,\s*(-?\d{1,3}\.\d{2,})(?![\d.])/g,
    (pair, lat, lon) => {
      const match = locations.find(pin =>
        Math.abs(pin.lat - Number(lat)) <= 0.000005 &&
        Math.abs(pin.lon - Number(lon)) <= 0.000005,
      )
      return match ? chatLocationLabel(match) : pair
    },
  )
}
