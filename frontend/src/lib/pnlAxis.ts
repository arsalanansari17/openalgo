// frontend/src/lib/pnlAxis.ts
/**
 * Price-axis units for the P&L charts (fork-only). Ticks are shown in the unit
 * that keeps them short (thousands below ten lakh, lakhs below ten crore,
 * crores above) and the unit goes in the axis title, so a tick reads "120"
 * instead of "1,20,000.00". The curve and the bars each pick their own unit.
 */

export interface AxisUnit {
  div: number
  label: string
}

/** Width of the left price axis, so stacked charts line up. */
export const AXIS_WIDTH = 44
/** Room left of a chart for its rotated axis title. */
export const AXIS_GUTTER = 22

export function axisUnit(arrays: number[][]): AxisUnit {
  let maxAbs = 0
  for (const a of arrays) {
    for (const v of a) {
      const abs = Math.abs(Number(v) || 0)
      if (abs > maxAbs) maxAbs = abs
    }
  }
  if (maxAbs >= 1e8) return { div: 1e7, label: '₹ crore' }
  if (maxAbs >= 1e6) return { div: 1e5, label: '₹ lakh' }
  if (maxAbs >= 1e3) return { div: 1e3, label: '₹ thousand' }
  return { div: 1, label: '₹' }
}

export function axisFormatter(unit: AxisUnit): (price: number) => string {
  return (price: number) => {
    const x = price / unit.div
    const digits = Math.abs(x) >= 10 || unit.div === 1 ? 0 : 1
    return x.toLocaleString('en-IN', { maximumFractionDigits: digits })
  }
}
