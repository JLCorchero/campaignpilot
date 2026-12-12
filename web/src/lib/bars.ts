export interface BarFraction {
  fraction: number
  negative: boolean
}

export function barFractions(values: number[]): BarFraction[] {
  const maximum = Math.max(0, ...values.map((value) => Math.abs(value)))
  return values.map((value) => ({
    fraction: maximum === 0 ? 0 : Math.abs(value) / maximum,
    negative: value < 0,
  }))
}
