import { describe, expect, test } from "bun:test"
import { calcMetrics } from "../src/engine/metrics"
import { simulatePortfolio } from "../src/engine/simulate"
import { sliceWindow } from "../src/engine/snapshot"
import { loadFixtureSnapshot, loadResults } from "./loadFixture"

const snapshot = loadFixtureSnapshot()
const results = loadResults()

const PAIRS = [
  { id: "primary", a: "BEL.NS", b: "DIVISLAB.NS" },
  { id: "runner1", a: "NAVINFLUOR.NS", b: "PERSISTENT.NS" },
  { id: "runner2", a: "NATIONALUM.NS", b: "PRESTIGE.NS" },
] as const

const PERIODS = ["15Y", "10Y", "5Y", "3Y"] as const

function expectMetrics(actual: ReturnType<typeof calcMetrics>, expected: Record<string, number>) {
  expect(actual).not.toBeNull()
  if (!actual) return
  expect(actual.end_val).toBe(expected.end_val)
  expect(actual.mult).toBe(expected.mult)
  expect(actual.cagr).toBe(expected.cagr)
  expect(actual.vol).toBe(expected.vol)
  expect(actual.sharpe).toBe(expected.sharpe)
  expect(actual.mdd).toBe(expected.mdd)
  expect(actual.ann_turnover).toBe(expected.ann_turnover)
  expect(actual.rebal_count).toBe(expected.rebal_count)
  expect(actual.years).toBe(expected.years)
}

describe("parity with run_backtests.py / results.json", () => {
  for (const pair of PAIRS) {
    for (const period of PERIODS) {
      test(`${pair.a}+${pair.b} ${period} BH / daily / band10`, () => {
        const block = results.pairs[pair.id].periods[period]
        const window = sliceWindow(snapshot, [pair.a, pair.b], block.start, block.end)
        expect(window.dates[0]).toBe(block.start)
        expect(window.dates[window.dates.length - 1]).toBe(block.end)

        const bh = simulatePortfolio(window, { mode: "bh" })
        expectMetrics(calcMetrics(bh.equity, window.dates, bh.turnover, bh.rebalCount), block.bh_50_50)

        const daily0 = simulatePortfolio(window, { mode: "daily", costPerSide: 0 })
        expectMetrics(
          calcMetrics(daily0.equity, window.dates, daily0.turnover, daily0.rebalCount),
          block.daily_crp_gross,
        )

        const dailyN = simulatePortfolio(window, { mode: "daily", costPerSide: 0.0025 })
        expectMetrics(
          calcMetrics(dailyN.equity, window.dates, dailyN.turnover, dailyN.rebalCount),
          block.daily_crp_net,
        )

        const bandN = simulatePortfolio(window, { mode: "band", band: 0.1, costPerSide: 0.0025 })
        expectMetrics(
          calcMetrics(bandN.equity, window.dates, bandN.turnover, bandN.rebalCount),
          block.band10_crp_net,
        )

        const band0 = simulatePortfolio(window, { mode: "band", band: 0.1, costPerSide: 0 })
        const band0m = calcMetrics(band0.equity, window.dates, band0.turnover, band0.rebalCount)
        expect(band0m).not.toBeNull()
        expect(band0.rebalCount).toBe(bandN.rebalCount)
      })
    }
  }
})
