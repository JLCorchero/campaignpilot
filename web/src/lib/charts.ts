export interface RingArc {
  circumference: number
  dashOffset: number
}

/** Geometría de un anillo SVG a partir de una fracción [0, 1] y un radio positivo. */
export function ringArc(fraction: number, radius: number): RingArc {
  void fraction
  void radius
  return { circumference: 0, dashOffset: 0 }
}
