import {
  isoWeekKey,
  normalizeWeights,
  pctChange,
  sampleStd,
  yearKey,
  yearMonthKey,
  yearQuarterKey,
} from "./math"
import type { PriceWindow, RebalanceEvent, RebalanceMode, SimResult } from "./types"

function calendarFlags(dates: string[], mode: RebalanceMode): boolean[] {
  const n = dates.length
  const flags = Array(n).fill(false)
  if (mode === "daily" || mode === "universal_daily") {
    flags.fill(true)
    return flags
  }
  if (mode === "bh" || mode === "band" || mode === "inv_vol_band") return flags

  let keys: number[]
  if (mode === "weekly") keys = dates.map(isoWeekKey)
  else if (mode === "monthly" || mode === "inv_vol_monthly" || mode === "universal_monthly") {
    keys = dates.map(yearMonthKey)
  } else if (mode === "quarterly") keys = dates.map(yearQuarterKey)
  else if (mode === "annual") keys = dates.map(yearKey)
  else return flags

  for (let t = 0; t < n - 1; t++) flags[t] = keys[t] !== keys[t + 1]
  flags[n - 1] = false
  return flags
}

function inverseVolWeights(prices: number[][]): number[][] {
  const n = prices.length
  const k = prices[0].length
  const rets = pctChange(prices)
  // pctChange filled day 0 with 0; pandas pct_change leaves NaN. Rolling uses min_periods=20,
  // so day 0's dummy 0 does not affect later windows once t>=20. To match pandas more closely,
  // treat day-0 returns as missing.
  const out: number[][] = []
  for (let t = 0; t < n; t++) {
    const inv: number[] = []
    for (let i = 0; i < k; i++) {
      const window: number[] = []
      const from = Math.max(1, t - 59)
      for (let s = from; s <= t; s++) window.push(rets[s][i])
      if (window.length < 20) {
        inv.push(Number.NaN)
      } else {
        const vol = sampleStd(window)
        inv.push(vol === 0 || !Number.isFinite(vol) ? Number.NaN : 1 / vol)
      }
    }
    const sum = inv.reduce((a, b) => a + (Number.isFinite(b) ? b : 0), 0)
    if (!(sum > 0)) out.push(Array(k).fill(1 / k))
    else out.push(inv.map((v) => (Number.isFinite(v) ? v / sum : 1 / k)))
  }
  return out
}

function recordEvent(
  date: string,
  tickers: string[],
  pre: number[],
  target: number[],
  value: number,
  costPaid: number,
  capital: number,
): RebalanceEvent {
  const buys: RebalanceEvent["buys"] = []
  const sells: RebalanceEvent["sells"] = []
  let traded = 0
  for (let i = 0; i < tickers.length; i++) {
    const delta = (target[i] - pre[i]) * value * capital
    traded += Math.abs(delta)
    if (delta > 1e-8) buys.push({ ticker: tickers[i], side: "buy", amount: delta })
    else if (delta < -1e-8) sells.push({ ticker: tickers[i], side: "sell", amount: -delta })
  }
  return {
    date,
    preWeights: pre.slice(),
    targetWeights: target.slice(),
    buys,
    sells,
    tradedNotional: traded,
    costPaid: costPaid * capital,
    stcg: 0,
    ltcg: 0,
    taxPaid: 0,
    portfolioValue: value * capital,
  }
}

export function simulatePortfolio(
  window: PriceWindow,
  opts: {
    targetWeights?: number[]
    mode?: RebalanceMode
    band?: number
    costPerSide?: number
    capital?: number
  } = {},
): SimResult {
  const mode = opts.mode ?? "daily"
  const band = opts.band ?? 0.1
  const cost = opts.costPerSide ?? 0
  const capital = opts.capital ?? 100_000
  const { dates, prices, tickers } = window
  const n = dates.length
  const k = tickers.length
  const tw = normalizeWeights(opts.targetWeights ?? Array(k).fill(1 / k))
  const rets = pctChange(prices)
  const rebalDays = calendarFlags(dates, mode)
  const invVol = mode.startsWith("inv_vol") ? inverseVolWeights(prices) : null

  let val = 1
  let w = tw.slice()
  const equity = Array(n).fill(1)
  const weights: number[][] = [tw.slice()]
  let turnover = 0
  let rebalCount = 0
  let costPaid = 0
  const events: RebalanceEvent[] = []

  for (let t = 1; t < n; t++) {
    const assetVals = w.map((wi, i) => val * wi * (1 + rets[t][i]))
    val = assetVals.reduce((a, b) => a + b, 0)
    w = assetVals.map((v) => v / val)

    const curTw = invVol ? invVol[t] : tw
    let doRebal = false
    if (
      mode === "daily" ||
      mode === "weekly" ||
      mode === "monthly" ||
      mode === "quarterly" ||
      mode === "annual" ||
      mode === "inv_vol_monthly"
    ) {
      doRebal = rebalDays[t]
    } else if (mode === "band" || mode === "inv_vol_band") {
      let maxDrift = 0
      for (let i = 0; i < k; i++) maxDrift = Math.max(maxDrift, Math.abs(w[i] - curTw[i]))
      doRebal = maxDrift >= band
    }

    if (doRebal && t < n - 1) {
      let absSum = 0
      for (let i = 0; i < k; i++) absSum += Math.abs(w[i] - curTw[i])
      const oneWay = 0.5 * absSum
      if (oneWay > 1e-6) {
        turnover += oneWay
        const before = val
        const pre = w.slice()
        val *= 1 - 2 * oneWay * cost
        costPaid += before - val
        w = curTw.slice()
        rebalCount += 1
        events.push(recordEvent(dates[t], tickers, pre, curTw, before, before - val, capital))
      }
    }
    equity[t] = val
    weights.push(w.slice())
  }

  return { equity, weights, turnover, rebalCount, costPaid: costPaid * capital, taxPaid: 0, events }
}

export function simulateUniversal(
  window: PriceWindow,
  opts: { freq?: "daily" | "monthly"; costPerSide?: number; capital?: number } = {},
): SimResult {
  if (window.tickers.length !== 2) {
    throw new Error("Cover's Universal Portfolio is implemented for exactly 2 assets")
  }
  const freq = opts.freq ?? "daily"
  const cost = opts.costPerSide ?? 0
  const capital = opts.capital ?? 100_000
  const { dates, prices, tickers } = window
  const n = dates.length
  const rets = pctChange(prices)
  const grid = Array.from({ length: 11 }, (_, i) => i / 10)
  const expertW = Array(grid.length).fill(1)
  const rebalDays = calendarFlags(dates, freq === "daily" ? "universal_daily" : "universal_monthly")

  let val = 1
  let wA = 0.5
  const equity = Array(n).fill(1)
  const weights: number[][] = [[0.5, 0.5]]
  let turnover = 0
  let rebalCount = 0
  let costPaid = 0
  const events: RebalanceEvent[] = []

  for (let t = 1; t < n; t++) {
    const ra = rets[t][0]
    const rb = rets[t][1]
    for (let g = 0; g < grid.length; g++) {
      expertW[g] *= grid[g] * (1 + ra) + (1 - grid[g]) * (1 + rb)
    }
    const expertSum = expertW.reduce((a, b) => a + b, 0)
    let targetWa = 0
    for (let g = 0; g < grid.length; g++) targetWa += expertW[g] * grid[g]
    targetWa /= expertSum

    const va = val * wA * (1 + ra)
    const vb = val * (1 - wA) * (1 + rb)
    val = va + vb
    wA = va / val

    if (rebalDays[t] && t < n - 1) {
      const oneWay = Math.abs(wA - targetWa)
      if (oneWay > 1e-6) {
        turnover += oneWay
        const before = val
        const pre = [wA, 1 - wA]
        val *= 1 - 2 * oneWay * cost
        costPaid += before - val
        wA = targetWa
        rebalCount += 1
        events.push(
          recordEvent(dates[t], tickers, pre, [targetWa, 1 - targetWa], before, before - val, capital),
        )
      }
    }
    equity[t] = val
    weights.push([wA, 1 - wA])
  }

  return { equity, weights, turnover, rebalCount, costPaid: costPaid * capital, taxPaid: 0, events }
}

export function buyAndHoldCurve(window: PriceWindow, assetIndex: number): number[] {
  const p0 = window.prices[0][assetIndex]
  return window.prices.map((row) => row[assetIndex] / p0)
}

export function runStrategy(
  window: PriceWindow,
  mode: RebalanceMode,
  opts: { targetWeights?: number[]; band?: number; costPerSide?: number; capital?: number },
): SimResult {
  if (mode === "universal_daily" || mode === "universal_monthly") {
    return simulateUniversal(window, {
      freq: mode === "universal_daily" ? "daily" : "monthly",
      costPerSide: opts.costPerSide,
      capital: opts.capital,
    })
  }
  return simulatePortfolio(window, { ...opts, mode })
}
