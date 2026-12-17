// frontend/src/lib/pnlDrawdownText.ts
/**
 * The short lines under the drawdown figures (fork-only), shared by the
 * summary card and the share image so the two always say the same thing.
 */
import type { CurrentDrawdown, MaxDrawdown } from './pnlCurve'

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** 'YYYY-MM-DD' -> '5 May', or '5 May 2026' with the year. */
export function shortDate(iso: string | null | undefined, withYear = false): string {
  if (!iso) return 'start'
  const [y, m, d] = iso.split('-')
  const text = `${Number(d)} ${MONTHS[Number(m) - 1]}`
  return withYear ? `${text} ${y}` : text
}

export function nowDrawdownText(
  now: CurrentDrawdown,
  formatCurrency: (value: number) => string
): string {
  if (now.atHigh) return 'At a new high'
  const days = `${now.daysSincePeak} day${now.daysSincePeak === 1 ? '' : 's'}`
  return `${days} below the ${shortDate(now.peakDate)} peak of ${formatCurrency(now.peakValue)}`
}

export function maxDrawdownText(dd: MaxDrawdown): string {
  if (!dd.troughDate) return 'The curve never fell below a previous high'
  const span = `${shortDate(dd.peakDate)} to ${shortDate(dd.troughDate)}`
  return dd.recoveryDate
    ? `${span}, recovered ${shortDate(dd.recoveryDate)} (${dd.days} days)`
    : `${span}, not recovered (${dd.days} days so far)`
}
