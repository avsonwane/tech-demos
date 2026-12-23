import { useEffect, useRef } from "react"
import {
  ColorType,
  createChart,
  createSeriesMarkers,
  LineSeries,
  LineStyle,
  PriceScaleMode,
  type IChartApi,
  type ISeriesApi,
  type UTCTimestamp,
} from "lightweight-charts"
import { formatInr } from "@/engine/formatInr"

export type LinePoint = { time: string; value: number }

function toTime(date: string): UTCTimestamp {
  return (Date.parse(`${date}T00:00:00Z`) / 1000) as UTCTimestamp
}

const PALETTE = ["#1f4b3a", "#b45309", "#1d4ed8", "#7c3aed", "#be123c", "#0f766e", "#44403c"]

export function EquityChart({
  series,
  markers,
  log,
}: {
  series: { name: string; data: LinePoint[]; color?: string }[]
  markers: string[]
  log: boolean
}) {
  const ref = useRef<HTMLDivElement>(null)
  const chartRef = useRef<IChartApi | null>(null)

  useEffect(() => {
    const el = ref.current
    if (!el) return
    const chart = createChart(el, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: "transparent" },
        textColor: "#44403c",
        fontFamily: "Noto Sans Variable, sans-serif",
      },
      grid: {
        vertLines: { color: "rgba(68,64,60,0.08)" },
        horzLines: { color: "rgba(68,64,60,0.08)" },
      },
      rightPriceScale: {
        mode: log ? PriceScaleMode.Logarithmic : PriceScaleMode.Normal,
        borderVisible: false,
        scaleMargins: { top: 0.12, bottom: 0.08 },
      },
      timeScale: { borderVisible: false, minBarSpacing: 0.001, fixLeftEdge: true, fixRightEdge: true },
      localization: { priceFormatter: (price: number) => formatInr(price) },
      crosshair: { horzLine: { labelVisible: true } },
    })
    chartRef.current = chart
    const apis: ISeriesApi<"Line">[] = []
    series.forEach((s, i) => {
      const line = chart.addSeries(LineSeries, {
        color: s.color ?? PALETTE[i % PALETTE.length],
        lineWidth: i === 0 ? 2 : 1,
        priceLineVisible: false,
        lastValueVisible: false,
        title: s.name,
      })
      line.setData(s.data.map((p) => ({ time: toTime(p.time), value: p.value })))
      apis.push(line)
    })
    if (apis[0] && markers.length) {
      createSeriesMarkers(
        apis[0],
        markers.map((d) => ({
          time: toTime(d),
          position: "belowBar" as const,
          color: "#1f4b3a",
          shape: "circle" as const,
          text: "",
        })),
      )
    }
    chart.timeScale().fitContent()
    return () => {
      chart.remove()
      chartRef.current = null
    }
  }, [series, markers, log])

  return <div ref={ref} className="h-[340px] w-full min-w-0" />
}

export function WeightChart({
  dates,
  weights,
  tickers,
  band,
  targets,
}: {
  dates: string[]
  weights: number[][]
  tickers: string[]
  band: number | null
  targets: number[]
}) {
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const el = ref.current
    if (!el) return
    const chart = createChart(el, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: "transparent" },
        textColor: "#44403c",
        fontFamily: "Noto Sans Variable, sans-serif",
      },
      grid: {
        vertLines: { color: "rgba(68,64,60,0.08)" },
        horzLines: { color: "rgba(68,64,60,0.08)" },
      },
      rightPriceScale: { borderVisible: false, scaleMargins: { top: 0.1, bottom: 0.08 } },
      timeScale: { borderVisible: false, minBarSpacing: 0.001, fixLeftEdge: true, fixRightEdge: true },
      localization: { priceFormatter: (price: number) => `${price.toFixed(1)}%` },
    })
    tickers.forEach((ticker, i) => {
      const line = chart.addSeries(LineSeries, {
        color: PALETTE[i % PALETTE.length],
        lineWidth: 2,
        priceLineVisible: false,
        lastValueVisible: false,
        title: ticker.replace(".NS", ""),
      })
      line.setData(
        dates.map((d, t) => ({ time: toTime(d), value: (weights[t]?.[i] ?? 0) * 100 })),
      )
      if (band != null) {
        const upper = chart.addSeries(LineSeries, {
          color: PALETTE[i % PALETTE.length],
          lineWidth: 1,
          lineStyle: LineStyle.Dashed,
          priceLineVisible: false,
          lastValueVisible: false,
          crosshairMarkerVisible: false,
        })
        const lower = chart.addSeries(LineSeries, {
          color: PALETTE[i % PALETTE.length],
          lineWidth: 1,
          lineStyle: LineStyle.Dashed,
          priceLineVisible: false,
          lastValueVisible: false,
          crosshairMarkerVisible: false,
        })
        upper.applyOptions({ color: "rgba(68,64,60,0.45)" })
        lower.applyOptions({ color: "rgba(68,64,60,0.45)" })
        upper.setData(
          dates.map((d) => ({
            time: toTime(d),
            value: Math.min(100, (targets[i] + band) * 100),
          })),
        )
        lower.setData(
          dates.map((d) => ({
            time: toTime(d),
            value: Math.max(0, (targets[i] - band) * 100),
          })),
        )
      }
    })
    chart.timeScale().fitContent()
    return () => chart.remove()
  }, [dates, weights, tickers, band, targets])

  return <div ref={ref} className="h-[280px] w-full min-w-0" />
}
