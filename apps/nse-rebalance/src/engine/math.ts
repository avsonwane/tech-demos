/** Python 3 round-half-to-even, used so calc_metrics matches results.json. */
export function pyRound(value: number, digits: number): number {
  if (!Number.isFinite(value)) return value
  const sign = value < 0 ? -1 : 1
  const abs = Math.abs(value)
  const factor = 10 ** digits
  const scaled = abs * factor
  const floor = Math.floor(scaled + 1e-12)
  const frac = scaled - floor
  let rounded: number
  if (Math.abs(frac - 0.5) < 1e-9) {
    rounded = floor % 2 === 0 ? floor : floor + 1
  } else if (frac > 0.5) {
    rounded = floor + 1
  } else {
    rounded = floor
  }
  return (sign * rounded) / factor
}

export function sampleStd(values: number[]): number {
  const n = values.length
  if (n < 2) return Number.NaN
  let sum = 0
  for (const v of values) sum += v
  const mean = sum / n
  let ss = 0
  for (const v of values) {
    const d = v - mean
    ss += d * d
  }
  return Math.sqrt(ss / (n - 1))
}

export function isoWeekKey(isoDate: string): number {
  const [y, m, d] = isoDate.split("-").map(Number)
  const date = new Date(Date.UTC(y, m - 1, d))
  const day = date.getUTCDay() || 7
  date.setUTCDate(date.getUTCDate() + 4 - day)
  const isoYear = date.getUTCFullYear()
  const yearStart = new Date(Date.UTC(isoYear, 0, 1))
  const week = Math.ceil(((date.getTime() - yearStart.getTime()) / 86_400_000 + 1) / 7)
  return isoYear * 100 + week
}

export function yearMonthKey(isoDate: string): number {
  const [y, m] = isoDate.split("-").map(Number)
  return y * 100 + m
}

export function yearQuarterKey(isoDate: string): number {
  const [y, m] = isoDate.split("-").map(Number)
  const q = Math.floor((m - 1) / 3) + 1
  return y * 10 + q
}

export function yearKey(isoDate: string): number {
  return Number(isoDate.slice(0, 4))
}

export function daysBetween(a: string, b: string): number {
  const da = Date.parse(`${a}T00:00:00Z`)
  const db = Date.parse(`${b}T00:00:00Z`)
  return Math.round((db - da) / 86_400_000)
}

export function indianFinancialYear(isoDate: string): string {
  const [y, m] = isoDate.split("-").map(Number)
  const startYear = m >= 4 ? y : y - 1
  return `${startYear}-${startYear + 1}`
}

export function normalizeWeights(weights: number[]): number[] {
  const sum = weights.reduce((a, b) => a + b, 0)
  if (!(sum > 0)) return weights.map(() => 1 / weights.length)
  return weights.map((w) => w / sum)
}

export function pctChange(prices: number[][]): number[][] {
  const n = prices.length
  const k = prices[0]?.length ?? 0
  const rets: number[][] = Array.from({ length: n }, () => Array(k).fill(0))
  for (let t = 1; t < n; t++) {
    for (let i = 0; i < k; i++) {
      const prev = prices[t - 1][i]
      const cur = prices[t][i]
      rets[t][i] = prev === 0 ? 0 : cur / prev - 1
    }
  }
  return rets
}
