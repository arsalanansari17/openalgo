// frontend/src/lib/pnlShareImage.ts
/**
 * The P&L page's downloadable image (fork-only), made to be posted as is: a
 * centred "<Segment> Algo, dates" header, the Net P&L and Drawdown cards, the
 * cumulative curve with the lines that are on (strategy names shown as
 * "Strategy 1, 2..."), and the Day / Week / Month bars lined up under it.
 * Both charts are drawn off-screen at a fixed width with the price axis on the
 * left, so the image does not depend on the window or the Chart/Table view.
 */
import {
  BaselineSeries,
  ColorType,
  createChart,
  HistogramSeries,
  type IChartApi,
  type ISeriesApi,
  LineSeries,
  type SeriesType,
} from 'lightweight-charts'
import { AXIS_WIDTH, type AxisUnit, axisFormatter, axisUnit } from './pnlAxis'
import { type Bucket, type BucketUnit, bucketize } from './pnlBuckets'
import { cumulative, currentDrawdown, drawdown, runningMaxDrawdown, UNTAGGED } from './pnlCurve'
import { maxDrawdownText, nowDrawdownText, shortDate } from './pnlDrawdownText'
import type { PnlModel } from './pnlModel'
import { INK, negative, positive } from './pnlPalette'

const CHART_WIDTH = 1100
const CURVE_HEIGHT = 500
const CURVE_PANE = 340
const DRAWDOWN_PANE = 120
const BARS_HEIGHT = 200
const TITLE_GUTTER = 22

const SEGMENT_TITLES: Record<string, string> = {
  all: 'Combined',
  equity: 'Equity',
  fno: 'Futures & Options',
  currency: 'Currency',
  commodity: 'Commodity',
  mutual_fund: 'Mutual Funds',
}

export interface ShareLine {
  name: string
  color: string
  width: number
  values: number[]
}

export interface ShareImageInput {
  model: PnlModel
  pnlType: 'realized' | 'unrealized' | 'combined'
  segment: string
  startDate: string
  curveTitle: string
  /** The lines that are on in the legend, with their real names. */
  lines: ShareLine[]
  barPeriod: BucketUnit
  isDark: boolean
  formatCurrency: (value: number) => string
}

interface Colors {
  page: string
  card: string
  border: string
  text: string
  muted: string
  up: string
  down: string
  wm: string
  grid: string
  axis: string
}

function colors(isDark: boolean): Colors {
  return isDark
    ? {
        page: '#0b0b0b',
        card: '#171717',
        border: '#2e2e2e',
        text: '#fafafa',
        muted: '#a3a3a3',
        up: '#4ade80',
        down: '#f87171',
        wm: 'rgba(166, 173, 187, 0.2)',
        grid: 'rgba(166, 173, 187, 0.12)',
        axis: 'rgba(166, 173, 187, 0.25)',
      }
    : {
        page: '#f4f4f5',
        card: '#ffffff',
        border: '#e4e4e7',
        text: '#0b0b0b',
        muted: '#71717a',
        up: '#16a34a',
        down: '#dc2626',
        wm: 'rgba(0, 0, 0, 0.12)',
        grid: 'rgba(0, 0, 0, 0.08)',
        axis: 'rgba(0, 0, 0, 0.2)',
      }
}

/** Strategy names become "Strategy 1, 2..." in the sorted order; Untagged stays. */
export function anonymiseLines(lines: ShareLine[], strategyNames: string[]): ShareLine[] {
  const numbers = new Map<string, number>()
  for (const name of strategyNames) {
    if (name !== UNTAGGED) numbers.set(name, numbers.size + 1)
  }
  return lines.map((l) => {
    const n = numbers.get(l.name)
    return n ? { ...l, name: `Strategy ${n}` } : l
  })
}

function nextPaint(): Promise<void> {
  return new Promise((resolve) => {
    let done = false
    const finish = () => {
      if (!done) {
        done = true
        resolve()
      }
    }
    requestAnimationFrame(() => requestAnimationFrame(finish))
    setTimeout(finish, 400)
  })
}

function offscreenChart(height: number, unit: AxisUnit, c: Colors, isDark: boolean) {
  const host = document.createElement('div')
  host.style.cssText = `position:fixed;left:-10000px;top:0;width:${CHART_WIDTH}px;height:${height}px;`
  document.body.appendChild(host)
  const ink = isDark ? INK.dark : INK.light
  const chart = createChart(host, {
    width: CHART_WIDTH,
    height,
    layout: {
      background: { type: ColorType.Solid, color: 'transparent' },
      textColor: ink.text,
      attributionLogo: false,
      panes: { separatorColor: c.axis },
    },
    grid: { vertLines: { visible: false }, horzLines: { color: c.grid } },
    leftPriceScale: {
      visible: true,
      borderColor: c.axis,
      minimumWidth: AXIS_WIDTH,
      scaleMargins: { top: 0.08, bottom: 0.08 },
    },
    rightPriceScale: { visible: false },
    timeScale: { borderColor: c.axis },
    localization: { priceFormatter: axisFormatter(unit) },
  })
  return { host, chart }
}

async function shoot(host: HTMLElement, chart: IChartApi): Promise<HTMLCanvasElement> {
  await nextPaint()
  try {
    return chart.takeScreenshot()
  } finally {
    chart.remove()
    document.body.removeChild(host)
  }
}

function roundedRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number
) {
  ctx.beginPath()
  ctx.moveTo(x + r, y)
  ctx.arcTo(x + w, y, x + w, y + h, r)
  ctx.arcTo(x + w, y + h, x, y + h, r)
  ctx.arcTo(x, y + h, x, y, r)
  ctx.arcTo(x, y, x + w, y, r)
  ctx.closePath()
}

function card(
  ctx: CanvasRenderingContext2D,
  c: Colors,
  x: number,
  y: number,
  w: number,
  h: number
) {
  roundedRect(ctx, x, y, w, h, 10)
  ctx.fillStyle = c.card
  ctx.fill()
  ctx.lineWidth = 1
  ctx.strokeStyle = c.border
  ctx.stroke()
}

function axisTitle(
  ctx: CanvasRenderingContext2D,
  text: string,
  x: number,
  y: number,
  color: string
) {
  ctx.save()
  ctx.translate(x, y)
  ctx.rotate(-Math.PI / 2)
  ctx.textAlign = 'center'
  ctx.fillStyle = color
  ctx.font = '12px sans-serif'
  ctx.fillText(text, 0, 0)
  ctx.restore()
}

/** "label value" runs left to right on one baseline: [text, color, font]. */
function drawRuns(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  runs: [string, string, string][]
) {
  let at = x
  for (const [text, color, font] of runs) {
    ctx.font = font
    ctx.fillStyle = color
    ctx.fillText(text, at, y)
    at += ctx.measureText(text).width
  }
}

async function curveShot(input: ShareImageInput, lines: ShareLine[], unit: AxisUnit, c: Colors) {
  const { series } = input.model
  const cum = cumulative(series.total)
  const dd = drawdown(series.dates, cum)
  const { host, chart } = offscreenChart(CURVE_HEIGHT, unit, c, input.isDark)
  const all: ISeriesApi<SeriesType>[] = []
  for (const line of lines) {
    const s = chart.addSeries(
      LineSeries,
      {
        color: line.color,
        lineWidth: line.width as 1 | 2 | 3,
        priceLineVisible: false,
        lastValueVisible: false,
        priceScaleId: 'left',
      },
      0
    )
    s.setData(series.dates.map((date, i) => ({ time: date, value: line.values[i] })))
    all.push(s)
  }
  const ddColor = input.isDark ? 'rgba(201, 200, 190, 0.85)' : 'rgba(82, 81, 78, 0.85)'
  const ddSeries = chart.addSeries(
    BaselineSeries,
    {
      baseValue: { type: 'price', price: 0 },
      topLineColor: ddColor,
      topFillColor1: 'rgba(0, 0, 0, 0)',
      topFillColor2: 'rgba(0, 0, 0, 0)',
      bottomLineColor: ddColor,
      bottomFillColor1: input.isDark ? 'rgba(201, 200, 190, 0.04)' : 'rgba(82, 81, 78, 0.04)',
      bottomFillColor2: input.isDark ? 'rgba(201, 200, 190, 0.3)' : 'rgba(82, 81, 78, 0.3)',
      lineWidth: 2,
      priceLineVisible: false,
      lastValueVisible: false,
      priceScaleId: 'left',
    },
    1
  )
  ddSeries.setData(series.dates.map((date, i) => ({ time: date, value: dd.series[i] })))
  const mdd = runningMaxDrawdown(dd.series)
  const mddSeries = chart.addSeries(
    LineSeries,
    {
      color: input.isDark ? 'rgba(230, 103, 103, 0.9)' : 'rgba(227, 73, 72, 0.9)',
      lineWidth: 1,
      lineStyle: 2,
      priceLineVisible: false,
      lastValueVisible: false,
      crosshairMarkerVisible: false,
      priceScaleId: 'left',
    },
    1
  )
  mddSeries.setData(series.dates.map((date, i) => ({ time: date, value: mdd[i] })))
  const panes = chart.panes()
  panes[0]?.setHeight(CURVE_PANE)
  panes[1]?.setHeight(DRAWDOWN_PANE)
  chart.timeScale().fitContent()
  return shoot(host, chart)
}

async function barsShot(input: ShareImageInput, buckets: Bucket[], unit: AxisUnit, c: Colors) {
  const { host, chart } = offscreenChart(BARS_HEIGHT, unit, c, input.isDark)
  const bars = chart.addSeries(HistogramSeries, {
    priceLineVisible: false,
    lastValueVisible: false,
    base: 0,
    priceScaleId: 'left',
  })
  const up = positive(input.isDark)
  const down = negative(input.isDark)
  bars.setData(
    buckets.map((b) => ({ time: b.start, value: b.value, color: b.value >= 0 ? up : down }))
  )
  chart.timeScale().fitContent()
  return shoot(host, chart)
}

export async function buildShareImage(input: ShareImageInput): Promise<Blob | null> {
  const { model, isDark, formatCurrency } = input
  const { series } = model
  if (series.dates.length === 0) return null
  const c = colors(isDark)
  const lines = anonymiseLines(input.lines, model.strategyNames)
  const cum = cumulative(series.total)
  const dd = drawdown(series.dates, cum)
  const curveUnit = axisUnit([...lines.map((l) => l.values), cum, dd.series])
  const buckets = bucketize(series.dates, series.total, input.barPeriod)
  const barUnit = axisUnit([buckets.map((b) => b.value)])

  const curve = await curveShot(input, lines, curveUnit, c)
  const bars = await barsShot(input, buckets, barUnit, c)

  // CSS pixels times k, where k maps the screenshots back to CHART_WIDTH.
  const k = curve.width / CHART_WIDTH
  const curveH = curve.height / k
  const barsH = bars.height / k
  const margin = 20
  const pad = 20
  const gap = 16
  const cardsH = 124
  const headH = 34
  const cardW = TITLE_GUTTER + CHART_WIDTH + 2 * pad
  const width = cardW + 2 * margin
  const pills = lines.length > 1
  const curveTop = margin + headH + cardsH + margin
  const curveChartTop = curveTop + pad + (pills ? 58 : 28)
  const curveCardH = curveChartTop + curveH + pad - curveTop
  const barsTop = curveTop + curveCardH + margin
  const barsCardH = barsH + 2 * pad
  const height = barsTop + barsCardH + margin

  const out = document.createElement('canvas')
  out.width = Math.round(width * k)
  out.height = Math.round(height * k)
  const ctx = out.getContext('2d')
  if (!ctx) return null
  ctx.scale(k, k)
  ctx.fillStyle = c.page
  ctx.fillRect(0, 0, width, height)
  ctx.textBaseline = 'alphabetic'

  // Header.
  const last = series.dates[series.dates.length - 1]
  const sameYear = input.startDate.slice(0, 4) === last.slice(0, 4)
  ctx.fillStyle = c.text
  ctx.font = '600 18px sans-serif'
  ctx.textAlign = 'center'
  ctx.fillText(
    `${SEGMENT_TITLES[input.segment] ?? input.segment} Algo · ${shortDate(input.startDate, !sameYear)} to ${shortDate(last, true)}`,
    width / 2,
    margin + 14
  )
  ctx.textAlign = 'left'

  // Net P&L and Drawdown cards, 2/5 and 3/5 of the row.
  const { realized, unrealized } = model.split
  const net =
    input.pnlType === 'realized'
      ? realized
      : input.pnlType === 'unrealized'
        ? (unrealized ?? 0)
        : realized + (unrealized ?? 0)
  const netLabel =
    input.pnlType === 'realized'
      ? 'Net realized P&L'
      : input.pnlType === 'unrealized'
        ? 'Unrealized P&L'
        : 'Net P&L (realized + unrealized)'
  const tone = (v: number) => (v >= 0 ? c.up : c.down)
  const top = margin + headH
  const netW = (width - 2 * margin - gap) * (2 / 5)
  const ddW = width - 2 * margin - gap - netW
  card(ctx, c, margin, top, netW, cardsH)
  card(ctx, c, margin + netW + gap, top, ddW, cardsH)

  let x = margin + 18
  ctx.fillStyle = c.muted
  ctx.font = '12px sans-serif'
  ctx.fillText(netLabel, x, top + 24)
  ctx.fillStyle = tone(net)
  ctx.font = 'bold 32px sans-serif'
  ctx.fillText(formatCurrency(net), x, top + 80)
  drawRuns(ctx, x, top + 104, [
    ['Realized ', c.muted, '13px sans-serif'],
    [formatCurrency(realized), tone(realized), '600 13px sans-serif'],
    ['     Unrealized ', c.muted, '13px sans-serif'],
    unrealized === null
      ? ['not available', c.muted, '13px sans-serif']
      : [formatCurrency(unrealized), tone(unrealized), '600 13px sans-serif'],
  ])

  const now = currentDrawdown(series.dates, cum)
  x = margin + netW + gap + 18
  const colW = (ddW - 36) / 2
  ctx.fillStyle = c.muted
  ctx.font = '12px sans-serif'
  ctx.fillText('Drawdown', x, top + 24)
  ctx.strokeStyle = c.border
  ctx.beginPath()
  ctx.moveTo(x + colW, top + 36)
  ctx.lineTo(x + colW, top + cardsH - 14)
  ctx.stroke()
  const columns: [number, string, number, string, string][] = [
    [x, 'Current', now.depth, now.atHigh ? c.up : c.down, nowDrawdownText(now, formatCurrency)],
    [x + colW + 16, 'Max', dd.max.depth, tone(dd.max.depth), maxDrawdownText(dd.max)],
  ]
  for (const [cx, label, value, color, sub] of columns) {
    ctx.fillStyle = c.muted
    ctx.font = '12px sans-serif'
    ctx.fillText(label, cx, top + 44)
    ctx.fillStyle = color
    ctx.font = 'bold 32px sans-serif'
    ctx.fillText(formatCurrency(value), cx, top + 80)
    ctx.fillStyle = c.muted
    ctx.font = '12px sans-serif'
    ctx.fillText(sub, cx, top + 104)
  }

  // Curve card: heading, a pill per line when there is more than one, the chart.
  const left = margin + pad
  const plotLeft = left + TITLE_GUTTER
  card(ctx, c, margin, curveTop, cardW, curveCardH)
  ctx.fillStyle = c.text
  ctx.font = '600 16px sans-serif'
  ctx.fillText(input.curveTitle, left, curveTop + pad + 14)
  if (pills) {
    ctx.font = '12px sans-serif'
    let pillX = left
    const pillY = curveTop + pad + 26
    for (const line of lines) {
      const pillW = ctx.measureText(line.name).width + 34
      roundedRect(ctx, pillX, pillY, pillW, 24, 12)
      ctx.strokeStyle = c.border
      ctx.stroke()
      ctx.beginPath()
      ctx.arc(pillX + 12, pillY + 12, 4, 0, Math.PI * 2)
      ctx.fillStyle = line.color
      ctx.fill()
      ctx.fillStyle = c.text
      ctx.fillText(line.name, pillX + 22, pillY + 16)
      pillX += pillW + 6
    }
  }
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  ctx.fillStyle = c.wm
  ctx.font = 'bold 48px Arial, sans-serif'
  ctx.fillText('OpenAlgo', plotLeft + CHART_WIDTH / 2, curveChartTop + curveH / 2)
  ctx.textAlign = 'left'
  ctx.textBaseline = 'alphabetic'
  ctx.drawImage(
    curve,
    0,
    0,
    curve.width,
    curve.height,
    plotLeft,
    curveChartTop,
    CHART_WIDTH,
    curveH
  )
  axisTitle(
    ctx,
    `Cumulative P&L (${curveUnit.label})`,
    left + 10,
    curveChartTop + CURVE_PANE / 2,
    c.muted
  )
  axisTitle(
    ctx,
    `Drawdown (${curveUnit.label})`,
    left + 10,
    curveChartTop + CURVE_PANE + DRAWDOWN_PANE / 2,
    c.muted
  )

  // Bars card, lined up under the curve.
  const barName =
    input.barPeriod === 'week' ? 'Week' : input.barPeriod === 'month' ? 'Month' : 'Day'
  card(ctx, c, margin, barsTop, cardW, barsCardH)
  ctx.drawImage(bars, 0, 0, bars.width, bars.height, plotLeft, barsTop + pad, CHART_WIDTH, barsH)
  axisTitle(
    ctx,
    `${barName} P&L (${barUnit.label})`,
    left + 10,
    barsTop + pad + (barsH - 26) / 2,
    c.muted
  )

  return new Promise((resolve) => out.toBlob(resolve, 'image/png'))
}
