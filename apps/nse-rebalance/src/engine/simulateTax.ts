import { normalizeWeights } from "./math"
import { runStrategy } from "./simulate"
import {
  applySalesToFy,
  ensureFy,
  sellFifo,
  settleFyTax,
  type FyTaxState,
  type TaxLot,
} from "./tax"
import type { PriceWindow, RebalanceEvent, RebalanceMode, SimResult, TaxConfig } from "./types"

/**
 * Share-based path used when tax drag is enabled. Rebalance dates follow the
 * same rule engine as the parity simulator (tax off). Tax is settled on each
 * sell using FIFO lots and Indian FY netting.
 */
export function simulateWithTax(
  window: PriceWindow,
  opts: {
    targetWeights?: number[]
    mode: RebalanceMode
    band?: number
    costPerSide?: number
    capital?: number
    tax: TaxConfig
  },
): SimResult {
  const capital = opts.capital ?? 100_000
  const cost = opts.costPerSide ?? 0
  const band = opts.band ?? 0.1
  const tw0 = normalizeWeights(
    opts.targetWeights ?? Array(window.tickers.length).fill(1 / window.tickers.length),
  )
  const { dates, prices, tickers } = window
  const n = dates.length
  const k = tickers.length

  const signal = runStrategy(window, opts.mode, {
    targetWeights: tw0,
    band,
    costPerSide: 0,
    capital,
  })
  const rebalTarget = new Map<string, number[]>()
  for (const ev of signal.events) rebalTarget.set(ev.date, ev.targetWeights)

  const lots: TaxLot[][] = tickers.map(() => [])
  const shares = Array(k).fill(0)
  let cash = 0
  for (let i = 0; i < k; i++) {
    const alloc = capital * tw0[i]
    shares[i] = alloc / prices[0][i]
    lots[i].push({ qty: shares[i], costPerShare: prices[0][i], buyDate: dates[0] })
  }

  const equity = Array(n).fill(1)
  const weights: number[][] = [tw0.slice()]
  const events: RebalanceEvent[] = []
  let turnover = 0
  let rebalCount = 0
  let costPaid = 0
  let taxPaid = 0
  let fy: FyTaxState | null = null

  const mark = (t: number) => {
    let v = cash
    for (let i = 0; i < k; i++) v += shares[i] * prices[t][i]
    return v
  }

  for (let t = 1; t < n; t++) {
    fy = ensureFy(fy, dates[t])
    let value = mark(t)
    const w = tickers.map((_, i) => (value > 0 ? (shares[i] * prices[t][i]) / value : 0))

    const target = rebalTarget.get(dates[t])
    if (target && t < n - 1) {
      const pre = w.slice()
      const sells: RebalanceEvent["sells"] = []
      const buys: RebalanceEvent["buys"] = []
      let stcg = 0
      let ltcg = 0
      let eventCost = 0

      for (let i = 0; i < k; i++) {
        const targetVal = target[i] * value
        const curVal = shares[i] * prices[t][i]
        const delta = targetVal - curVal
        if (delta < -1e-8) {
          const sellNotional = -delta
          const qty = Math.min(shares[i], sellNotional / prices[t][i])
          const sellCost = qty * prices[t][i] * cost
          const sold = sellFifo(lots[i], qty, prices[t][i], dates[t], sellCost)
          lots[i] = sold.lots
          shares[i] -= qty
          cash += sold.proceeds
          eventCost += sellCost
          fy = applySalesToFy(fy, sold.sales)
          for (const s of sold.sales) {
            if (s.term === "stcg") stcg += s.gain
            else ltcg += s.gain
          }
          sells.push({ ticker: tickers[i], side: "sell", amount: qty * prices[t][i] })
        }
      }

      const settled = settleFyTax(fy, opts.tax)
      fy = settled.state
      const eventTax = settled.incrementalTax
      cash -= eventTax
      taxPaid += eventTax

      value = mark(t)
      for (let i = 0; i < k; i++) {
        const targetVal = target[i] * Math.max(value, 0)
        const curVal = shares[i] * prices[t][i]
        const delta = targetVal - curVal
        if (delta > 1e-8) {
          const affordable = Math.max(cash / (1 + cost), 0)
          const spend = Math.min(delta, affordable)
          if (spend > 1e-8) {
            const qty = spend / prices[t][i]
            const c = spend * cost
            shares[i] += qty
            lots[i].push({ qty, costPerShare: prices[t][i], buyDate: dates[t] })
            cash -= spend + c
            eventCost += c
            buys.push({ ticker: tickers[i], side: "buy", amount: spend })
          }
        }
      }

      costPaid += eventCost
      const traded = [...sells, ...buys].reduce((a, l) => a + l.amount, 0)
      const endMark = Math.max(mark(t), 1e-9)
      turnover += traded / (2 * endMark)
      rebalCount += 1
      events.push({
        date: dates[t],
        preWeights: pre,
        targetWeights: target.slice(),
        buys,
        sells,
        tradedNotional: traded,
        costPaid: eventCost,
        stcg,
        ltcg,
        taxPaid: eventTax,
        portfolioValue: mark(t),
      })
    }

    const endVal = mark(t)
    equity[t] = endVal / capital
    weights.push(tickers.map((_, i) => (endVal > 0 ? (shares[i] * prices[t][i]) / endVal : 0)))
  }

  return { equity, weights, turnover, rebalCount, costPaid, taxPaid, events }
}
