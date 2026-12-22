import type { PriceWindow } from "./types"

export type SnapshotMeta = {
  source: string
  dtype: string
  layout: string
  missing: string
  rows: number
  cols: number
  start: string
  end: string
  dates: string[]
  tickers: string[]
}

export type Snapshot = {
  meta: SnapshotMeta
  universe: Record<string, string>
  prices: Float64Array
}

export function decodeSnapshot(
  meta: SnapshotMeta,
  buffer: ArrayBuffer,
  universe: Record<string, string>,
): Snapshot {
  const prices = new Float64Array(buffer)
  if (prices.length !== meta.rows * meta.cols) {
    throw new Error(
      `Snapshot size mismatch: got ${prices.length} floats, expected ${meta.rows * meta.cols}`,
    )
  }
  return { meta, universe, prices }
}

export async function loadSnapshot(): Promise<Snapshot> {
  const [meta, universe, buf] = await Promise.all([
    fetch("/data/prices-meta.json").then((r) => r.json() as Promise<SnapshotMeta>),
    fetch("/data/universe.json").then((r) => r.json() as Promise<Record<string, string>>),
    fetch("/data/prices.f64").then((r) => r.arrayBuffer()),
  ])
  return decodeSnapshot(meta, buf, universe)
}

function ffill(values: number[]): number[] {
  const out = values.slice()
  let last = Number.NaN
  for (let i = 0; i < out.length; i++) {
    if (Number.isFinite(out[i])) last = out[i]
    else if (Number.isFinite(last)) out[i] = last
  }
  return out
}

export function sliceWindow(
  snapshot: Snapshot,
  tickers: string[],
  start: string,
  end: string,
): PriceWindow {
  const { meta, prices } = snapshot
  const idx = tickers.map((t) => {
    const i = meta.tickers.indexOf(t)
    if (i < 0) throw new Error(`Unknown ticker ${t}`)
    return i
  })
  const cols = idx.map((col) => {
    const series: number[] = []
    for (let r = 0; r < meta.rows; r++) series.push(prices[r * meta.cols + col])
    return ffill(series)
  })

  const dates: string[] = []
  const rows: number[][] = []
  for (let r = 0; r < meta.rows; r++) {
    const d = meta.dates[r]
    if (d < start || d > end) continue
    const row = cols.map((series) => series[r])
    if (row.some((v) => !Number.isFinite(v))) continue
    dates.push(d)
    rows.push(row)
  }
  if (dates.length < 2) {
    throw new Error(`Not enough overlapping prices for ${tickers.join(", ")} in ${start}–${end}`)
  }
  return { dates, tickers, prices: rows }
}

export function lastFinitePrices(snapshot: Snapshot, tickers: string[]): Record<string, number> {
  const out: Record<string, number> = {}
  for (const ticker of tickers) {
    const col = snapshot.meta.tickers.indexOf(ticker)
    if (col < 0) continue
    for (let r = snapshot.meta.rows - 1; r >= 0; r--) {
      const v = snapshot.prices[r * snapshot.meta.cols + col]
      if (Number.isFinite(v)) {
        out[ticker] = v
        break
      }
    }
  }
  return out
}

export const PERIODS: Record<string, { start: string; end: string }> = {
  "3Y": { start: "2023-12-22", end: "2026-12-22" },
  "5Y": { start: "2021-12-22", end: "2026-12-22" },
  "10Y": { start: "2016-12-22", end: "2026-12-22" },
  "15Y": { start: "2011-12-22", end: "2026-12-22" },
}
