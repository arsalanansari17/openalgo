// frontend/src/components/pnl/PnlSummary.tsx
/**
 * The headline numbers of the P&L page (fork-only): Net P&L split into realized
 * and unrealized, and one drawdown card with the current drawdown beside the
 * worst so far. The secondary statistics are folded behind a chevron in the
 * drawdown card; the choice is kept in this browser. A function of the model
 * only, so they follow the filters and the P&L type.
 */
import { ChevronDown, ChevronRight } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Card, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { cumulative, currentDrawdown, drawdown, stats } from '@/lib/pnlCurve'
import { maxDrawdownText, nowDrawdownText } from '@/lib/pnlDrawdownText'
import type { PnlModel } from '@/lib/pnlModel'
import { cn } from '@/lib/utils'

function percent(value: number | null): string {
  return value === null ? '-' : `${(value * 100).toFixed(0)}%`
}

function ratio(value: number | null): string {
  return value === null ? '-' : value.toFixed(2)
}

const pnlClass = (value: number) => (value >= 0 ? 'text-green-600' : 'text-red-600')

const MORE_STATS_KEY = 'pnlAnalysis.moreStats'

function readMoreStats(): boolean {
  try {
    return window.localStorage.getItem(MORE_STATS_KEY) === 'open'
  } catch {
    return false
  }
}

interface Props {
  model: PnlModel
  formatCurrency: (value: number) => string
  pnlType: 'realized' | 'unrealized' | 'combined'
}

export function PnlSummary({ model, formatCurrency, pnlType }: Props) {
  const { series } = model
  const summary = useMemo(() => stats(series.dates, series.total), [series])
  const maxDd = useMemo(() => drawdown(series.dates, cumulative(series.total)).max, [series])
  const nowDd = useMemo(() => currentDrawdown(series.dates, cumulative(series.total)), [series])
  const [moreOpen, setMoreOpen] = useState(readMoreStats)
  const toggleMore = () => {
    setMoreOpen((open) => {
      try {
        window.localStorage.setItem(MORE_STATS_KEY, open ? 'closed' : 'open')
      } catch {
        // Private mode: the choice lasts for this page only.
      }
      return !open
    })
  }

  // The headline follows the chosen P&L type: realized booked, the open level,
  // or both. Without an equity curve the open level is the broker's live figure.
  const { realized, unrealized } = model.split
  const net =
    pnlType === 'realized'
      ? realized
      : pnlType === 'unrealized'
        ? (unrealized ?? 0)
        : realized + (unrealized ?? 0)
  const netLabel =
    pnlType === 'realized'
      ? 'Net realized P&L'
      : pnlType === 'unrealized'
        ? 'Unrealized P&L'
        : 'Net P&L (realized + unrealized)'

  return (
    <div className="space-y-4">
      <div className="grid gap-4 md:grid-cols-5">
        <Card className="md:col-span-2">
          <CardHeader className="pb-2">
            <CardDescription>{netLabel}</CardDescription>
            {/* Level with the drawdown figures, which sit under their own labels. */}
            <span className="text-xs">&nbsp;</span>
            <CardTitle className={cn('text-3xl', pnlClass(net))}>{formatCurrency(net)}</CardTitle>
            <div className="mt-1 flex flex-wrap gap-x-6 gap-y-1 text-sm">
              <span>
                <span className="text-muted-foreground">Realized </span>
                <span className={cn('font-medium', pnlClass(realized))}>
                  {formatCurrency(realized)}
                </span>
              </span>
              <span>
                <span className="text-muted-foreground">Unrealized </span>
                {unrealized === null ? (
                  <span className="text-muted-foreground">not available</span>
                ) : (
                  <span className={cn('font-medium', pnlClass(unrealized))}>
                    {formatCurrency(unrealized)}
                  </span>
                )}
              </span>
            </div>
          </CardHeader>
        </Card>
        <Card className="relative md:col-span-3">
          <button
            type="button"
            onClick={toggleMore}
            title="More stats"
            aria-label="More stats"
            aria-expanded={moreOpen}
            className="absolute right-2 top-2 rounded p-1 text-muted-foreground hover:bg-muted hover:text-foreground"
          >
            {moreOpen ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
          </button>
          <CardHeader className="pb-2">
            <CardDescription>Drawdown</CardDescription>
            <div className="grid grid-cols-2 divide-x">
              <div className="pr-4">
                <div className="text-xs text-muted-foreground">Current</div>
                <div
                  className={cn(
                    'text-3xl font-semibold',
                    nowDd.atHigh ? 'text-green-600' : 'text-red-600'
                  )}
                >
                  {formatCurrency(nowDd.depth)}
                </div>
                <p className="mt-1 text-xs text-muted-foreground">
                  {nowDrawdownText(nowDd, formatCurrency)}
                </p>
              </div>
              <div className="pl-4">
                <div className="text-xs text-muted-foreground">Max</div>
                <div className={cn('text-3xl font-semibold', pnlClass(maxDd.depth))}>
                  {formatCurrency(maxDd.depth)}
                </div>
                <p className="mt-1 text-xs text-muted-foreground">{maxDrawdownText(maxDd)}</p>
              </div>
            </div>
          </CardHeader>
        </Card>
      </div>
      {moreOpen && (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
          <Card>
            <CardHeader className="pb-2">
              <CardDescription>Win days</CardDescription>
              <CardTitle className="text-2xl">{percent(summary.winRate)}</CardTitle>
              <p className="text-xs text-muted-foreground">
                {summary.winDays} up, {summary.lossDays} down, of {summary.activeDays} days
              </p>
            </CardHeader>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardDescription>Profit factor</CardDescription>
              <CardTitle className="text-2xl">{ratio(summary.profitFactor)}</CardTitle>
              <p className="text-xs text-muted-foreground">Winning days over losing days</p>
            </CardHeader>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardDescription>Average win / loss day</CardDescription>
              <CardTitle className="text-lg">
                <span className="text-green-600">
                  {summary.avgWinDay === null ? '-' : formatCurrency(summary.avgWinDay)}
                </span>
                {' / '}
                <span className="text-red-600">
                  {summary.avgLossDay === null ? '-' : formatCurrency(summary.avgLossDay)}
                </span>
              </CardTitle>
              <p className="text-xs text-muted-foreground">
                Longest streak {summary.longestWinStreak} up / {summary.longestLossStreak} down
              </p>
            </CardHeader>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardDescription>Best / worst day</CardDescription>
              <CardTitle className="text-lg">
                <span className="text-green-600">
                  {summary.bestDay ? formatCurrency(summary.bestDay.value) : '-'}
                </span>
                {' / '}
                <span className="text-red-600">
                  {summary.worstDay ? formatCurrency(summary.worstDay.value) : '-'}
                </span>
              </CardTitle>
              <p className="text-xs text-muted-foreground">
                {summary.bestDay?.date} / {summary.worstDay?.date}
              </p>
            </CardHeader>
          </Card>
        </div>
      )}
    </div>
  )
}
