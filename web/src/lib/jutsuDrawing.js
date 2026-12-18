export function drawHands(ctx, hands, edges, progress) {
  const { width, height } = ctx.canvas
  const unit = Math.max(1, Math.min(width, height) / 360)
  ctx.lineWidth = 1.4 * unit
  ctx.lineCap = 'round'
  for (const hand of hands) {
    ctx.strokeStyle = progress ? '#ffc86c' : '#54f2df'
    ctx.beginPath()
    for (const { start, end } of edges) {
      ctx.moveTo(hand[start].x * width, hand[start].y * height)
      ctx.lineTo(hand[end].x * width, hand[end].y * height)
    }
    ctx.stroke()
    ctx.fillStyle = '#eafff9'
    for (const p of hand) {
      ctx.beginPath()
      ctx.arc(p.x * width, p.y * height, 2 * unit, 0, Math.PI * 2)
      ctx.fill()
    }
    if (progress) {
      ctx.beginPath()
      ctx.arc(hand[8].x * width, hand[8].y * height, 12 * unit, -Math.PI / 2, Math.PI * (2 * progress - 0.5))
      ctx.stroke()
    }
  }
}

export function drawBreath(ctx, origin, elapsed) {
  const { width, height } = ctx.canvas
  const direction = origin.x > 0.5 ? -1 : 1
  const reach = Math.min(width * 0.50, height * 0.85)
  const growth = Math.min(1, elapsed / 400)
  const fade = Math.min(1, (1450 - elapsed) / 520)
  if (growth <= 0 || fade <= 0) return
  const t = elapsed / 110
  ctx.save()
  ctx.translate(origin.x * width, origin.y * height)
  ctx.scale(direction * reach * growth, reach * growth)
  ctx.rotate(-0.13)
  ctx.globalAlpha = fade
  const layers = [
    [1, '#ff9a24', '#e7430c', '#bf2008'],
    [0.82, '#ffe77a', '#ffbb23', '#ff690d'],
    [0.54, '#fffde0', '#fff4a3', '#ffd447'],
  ]
  for (const [scale, base, mid, tip] of layers) {
    ctx.save()
    ctx.scale(scale, scale)
    const sway = 0.035 * Math.sin(t + scale * 4)
    const flick = 0.055 * Math.sin(t * 1.4)
    const fill = ctx.createLinearGradient(0, 0, 1, 0)
    fill.addColorStop(0, base)
    fill.addColorStop(0.6, mid)
    fill.addColorStop(1, tip)
    ctx.fillStyle = fill
    ctx.beginPath()
    ctx.moveTo(0, 0)
    ctx.bezierCurveTo(0.18, -0.012, 0.25, sway, 0.4, -0.07)
    ctx.quadraticCurveTo(0.51, -0.13, 0.57, -0.20 + sway)
    ctx.quadraticCurveTo(0.57, -0.13, 0.54, -0.08)
    ctx.bezierCurveTo(0.7, -0.11, 0.73, -0.24, 0.87 + flick, -0.25)
    ctx.quadraticCurveTo(0.77, -0.16, 0.78, -0.09)
    ctx.quadraticCurveTo(0.92, -0.10, 1 + flick, -0.16 + sway)
    ctx.bezierCurveTo(0.93, -0.04, 0.93, 0.02, 0.81, 0.04)
    ctx.quadraticCurveTo(0.88, 0.05, 0.95, 0.045 + sway)
    ctx.bezierCurveTo(0.8, 0.19, 0.65, 0.07, 0.51, 0.09)
    ctx.bezierCurveTo(0.34, 0.12 + sway, 0.21, 0.015, 0, 0)
    ctx.fill()
    ctx.restore()
  }
  for (let i = 0; i < 25; i++) {
    const age = (elapsed / 680 + i * 0.618) % 1
    const x = 0.36 + age * 0.78
    const y = Math.sin(i * 8.31) * age * 0.23 - age * age * 0.14
    ctx.globalAlpha = fade * (1 - age)
    ctx.fillStyle = i % 2 ? '#ff9e1a' : '#eb5414'
    ctx.beginPath()
    ctx.ellipse(x, y, 0.007 + age * 0.006, 0.004, -0.3, 0, Math.PI * 2)
    ctx.fill()
  }
  ctx.restore()
}
