export interface RingArc {
  circumference: number
  dashOffset: number
}

/** Geometría de un anillo SVG a partir de una fracción [0, 1] y un radio positivo. */
export function ringArc(fraction: number, radius: number): RingArc {
  if (!Number.isFinite(radius) || radius <= 0) {
    throw new Error('El radio del anillo debe ser un número finito positivo.')
  }
  const clamped = Number.isFinite(fraction) ? Math.min(1, Math.max(0, fraction)) : 0
  const circumference = 2 * Math.PI * radius
  const dashOffset = circumference * (1 - clamped)
  return { circumference, dashOffset }
}
