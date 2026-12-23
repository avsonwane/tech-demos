import { describe, expect, test } from "bun:test"
import { formatInr } from "../src/engine/formatInr"
import { tradeToday } from "../src/engine/tradeToday"

describe("Indian lakh/crore formatting", () => {
  test("groups digits below 1 lakh", () => {
    expect(formatInr(999)).toBe("₹999")
    expect(formatInr(12345)).toBe("₹12,345")
    expect(formatInr(99999)).toBe("₹99,999")
  })

  test("uses lakh, crore, and lakh crore units", () => {
    expect(formatInr(125_000)).toBe("₹1.25 lakh")
    expect(formatInr(100_000)).toBe("₹1.00 lakh")
    expect(formatInr(24_000_000)).toBe("₹2.40 crore")
    expect(formatInr(2.5e12)).toBe("₹2.5 lakh crore")
  })

  test("keeps a minus sign", () => {
    expect(formatInr(-250_000)).toBe("-₹2.50 lakh")
  })
})

describe("What to Trade Today", () => {
  const tickers = ["BEL.NS", "DIVISLAB.NS"]
  const prices = { "BEL.NS": 400, "DIVISLAB.NS": 6000 }

  test("holds when weights sit inside the band", () => {
    const result = tradeToday({
      tickers,
      holdings: [
        { ticker: "BEL.NS", value: 52_000 },
        { ticker: "DIVISLAB.NS", value: 48_000 },
      ],
      prices,
      targetWeights: [0.5, 0.5],
      band: 0.1,
      costPerSide: 0.0025,
    })
    expect(result.action).toBe("hold")
    expect(result.insideBand).toBe(true)
    expect(result.estimatedCost).toBe(0)
  })

  test("emits exact rupee orders when the band is breached", () => {
    const result = tradeToday({
      tickers,
      holdings: [
        { ticker: "BEL.NS", shares: 200 },
        { ticker: "DIVISLAB.NS", shares: 5 },
      ],
      prices,
      targetWeights: [0.5, 0.5],
      band: 0.1,
      costPerSide: 0.0025,
    })
    // 80,000 + 30,000 = 110,000; weights 72.7% / 27.3%; drift 22.7% > 10%
    expect(result.action).toBe("rebalance")
    expect(result.total).toBe(110_000)
    const bel = result.orders.find((o) => o.ticker === "BEL.NS")
    const divi = result.orders.find((o) => o.ticker === "DIVISLAB.NS")
    expect(bel?.side).toBe("sell")
    expect(bel?.amount).toBeCloseTo(25_000, 6)
    expect(divi?.side).toBe("buy")
    expect(divi?.amount).toBeCloseTo(25_000, 6)
    expect(result.estimatedCost).toBeCloseTo(50_000 * 0.0025, 8)
  })
})
