import { drawBreath } from './jutsuDrawing'

export function drawElement(ctx, element, origin, elapsed) {
  if (element === 'fire') {
    drawBreath(ctx, origin, elapsed)
    return
  }
  const { width, height } = ctx.canvas
  const size = Math.min(width, height)
  const progress = Math.min(1, elapsed / 1450)
  const direction = origin.x > 0.5 ? -1 : 1
  ctx.save()
  ctx.translate(origin.x * width, origin.y * height)
  ctx.scale(size, size)
  ctx.globalAlpha = Math.min(1, (1 - progress) * 2.5)
  if (element === 'water') {
    ctx.scale(direction, 1)
    ctx.translate(progress * 0.38, 0)
    const wave = ctx.createLinearGradient(0, -0.23, 0, 0.12)
    wave.addColorStop(0, '#cffafe')
    wave.addColorStop(0.35, '#22d3ee')
    wave.addColorStop(1, '#1d4ed8')
    ctx.fillStyle = wave
    ctx.beginPath()
    ctx.moveTo(-0.19, 0.09)
    ctx.bezierCurveTo(-0.05, 0.04, -0.04, -0.18, 0.12, -0.20)
    ctx.bezierCurveTo(0.22, -0.21, 0.27, -0.12, 0.24, -0.07)
    ctx.bezierCurveTo(0.19, -0.16, 0.11, -0.12, 0.13, -0.055)
    ctx.quadraticCurveTo(0.16, 0.015, 0.31, 0.07)
    ctx.quadraticCurveTo(0.06, 0.15, -0.19, 0.09)
    ctx.fill()
    ctx.strokeStyle = '#ecfeff'
    ctx.lineWidth = 0.008
    ctx.beginPath()
    ctx.ellipse(0.135, -0.132, 0.1, 0.065, 0, Math.PI * 0.96, Math.PI * 1.95)
    ctx.stroke()
  } else if (element === 'air') {
    for (let i = 0; i < 7; i++) {
      const phase = progress * 7 + i * 0.7
      ctx.strokeStyle = i % 2 ? '#f8fafc' : '#bae6fd'
      ctx.lineWidth = 0.004 + (i % 3) * 0.003
      ctx.beginPath()
      ctx.ellipse(Math.sin(phase) * 0.03, -progress * 0.29 - i * 0.022,
        0.06 + progress * 0.14 + i * 0.013, 0.022 + i * 0.005,
        -0.22, phase, phase + Math.PI * 1.42)
      ctx.stroke()
    }
  } else {
    const rise = Math.min(1, progress * 5)
    for (let i = -2; i <= 2; i++) {
      const x = i * 0.085
      const top = -(0.16 + (2 - Math.abs(i)) * 0.04) * rise
      ctx.fillStyle = '#92502c'
      ctx.beginPath()
      ctx.moveTo(x - 0.055, 0.08)
      ctx.lineTo(x - 0.045, top + 0.025)
      ctx.lineTo(x + 0.014, top)
      ctx.lineTo(x + 0.04, top + 0.04)
      ctx.lineTo(x + 0.063, 0.08)
      ctx.fill()
      ctx.strokeStyle = '#e8ae77'
      ctx.lineWidth = 0.006
      ctx.beginPath()
      ctx.moveTo(x - 0.045, top + 0.025)
      ctx.lineTo(x + 0.014, top)
      ctx.lineTo(x + 0.04, top + 0.04)
      ctx.stroke()
    }
  }
  ctx.restore()
}
