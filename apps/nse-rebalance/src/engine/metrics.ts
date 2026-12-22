import { pyRound, sampleStd, daysBetween } from "./math"
import type { Metrics } from "./types"
import { RF_DEFAULT } from "./types"

export function calcMetrics(
  equity: number[],
  dates: string[],
  turnoverTotal = 0,
  rebalCount = 0,
  rf = RF_DEFAULT,
): Metrics | null {
  if (equity.length < 2 || dates.length !== equity.length) return null
  const years = daysBetween(dates[0], dates[dates.length - 1]) / 365.25
  if (years <= 0) return null
  const mult = equity[equity.length - 1] / equity[0]
  const cagr = mult ** (1 / years) - 1
  const rets: number[] = []
  for (let i = 1; i < equity.length; i++) {
    rets.push(equity[i] / equity[i - 1] - 1)
  }
  const vol = sampleStd(rets) * Math.sqrt(252)
  const sharpe = vol > 1e-9 ? (cagr - rf) / vol : 0
  let peak = equity[0]
  let mdd = 0
  for (const v of equity) {
    if (v > peak) peak = v
    const dd = v / peak - 1
    if (dd < mdd) mdd = dd
  }
  const annTurnover = (turnoverTotal / years) * 100
  return {
    end_val: pyRound(100_000 * mult, 0),
    mult: pyRound(mult, 2),
    cagr: pyRound(cagr * 100, 2),
    vol: pyRound(vol * 100, 2),
    sharpe: pyRound(sharpe, 2),
    mdd: pyRound(mdd * 100, 2),
    ann_turnover: pyRound(annTurnover, 1),
    rebal_count: rebalCount,
    years: pyRound(years, 2),
  }
}

export function rawMetrics(
  equity: number[],
  dates: string[],
  turnoverTotal = 0,
  rebalCount = 0,
  rf = RF_DEFAULT,
) {
  const rounded = calcMetrics(equity, dates, turnoverTotal, rebalCount, rf)
  if (!rounded) return null
  const years = daysBetween(dates[0], dates[dates.length - 1]) / 365.25
  const mult = equity[equity.length - 1] / equity[0]
  const cagr = mult ** (1 / years) - 1
  const rets: number[] = []
  for (let i = 1; i < equity.length; i++) rets.push(equity[i] / equity[i - 1] - 1)
  const vol = sampleStd(rets) * Math.sqrt(252)
  let peak = equity[0]
  let mdd = 0
  for (const v of equity) {
    if (v > peak) peak = v
    mdd = Math.min(mdd, v / peak - 1)
  }
  return { ...rounded, rawMult: mult, rawCagr: cagr, rawVol: vol, rawMdd: mdd, yearsRaw: years }
}
