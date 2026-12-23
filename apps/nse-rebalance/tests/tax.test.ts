import { describe, expect, test } from "bun:test"
import {
  applySalesToFy,
  emptyFy,
  fyTaxDue,
  sellFifo,
  settleFyTax,
  type TaxLot,
} from "../src/engine/tax"
import { DEFAULT_TAX } from "../src/engine/types"
import { indianFinancialYear } from "../src/engine/math"

describe("FIFO STCG/LTCG tax lots", () => {
  test("lots held under 365 days are STCG at 20%", () => {
    const lots: TaxLot[] = [{ qty: 10, costPerShare: 100, buyDate: "2024-06-01" }]
    const sold = sellFifo(lots, 10, 150, "2025-05-31")
    expect(sold.sales[0].term).toBe("stcg")
    expect(sold.sales[0].holdDays).toBe(364)
    let fy = applySalesToFy(emptyFy("2025-2026"), sold.sales)
    const due = fyTaxDue(fy, DEFAULT_TAX)
    expect(due.netStcg).toBe(500)
    expect(due.tax).toBeCloseTo(100, 8)
  })

  test("lots held 365 days or more are LTCG at 12.5% above exemption", () => {
    const lots: TaxLot[] = [{ qty: 1000, costPerShare: 100, buyDate: "2023-04-01" }]
    const sold = sellFifo(lots, 1000, 400, "2024-04-01")
    expect(sold.sales[0].term).toBe("ltcg")
    expect(sold.sales[0].holdDays).toBeGreaterThanOrEqual(365)
    const fy = applySalesToFy(emptyFy("2024-2025"), sold.sales)
    const due = fyTaxDue(fy, DEFAULT_TAX)
    // gain = 300,000; exemption 125,000; taxable 175,000 * 12.5% = 21,875
    expect(due.netLtcg).toBe(300_000)
    expect(due.exemptionUsed).toBe(125_000)
    expect(due.tax).toBeCloseTo(21_875, 6)
  })

  test("LTCG exemption resets on 1 April", () => {
    expect(indianFinancialYear("2025-03-31")).toBe("2024-2025")
    expect(indianFinancialYear("2025-04-01")).toBe("2025-2026")

    const lots: TaxLot[] = [{ qty: 1000, costPerShare: 10, buyDate: "2022-01-01" }]
    const first = sellFifo(lots, 500, 310, "2025-03-31")
    let fy = applySalesToFy(emptyFy(indianFinancialYear("2025-03-31")), first.sales)
    const settled1 = settleFyTax(fy, DEFAULT_TAX)
    // gain 150,000; exemption 125,000; tax 25,000 * 12.5% = 3,125
    expect(settled1.incrementalTax).toBeCloseTo(3_125, 6)

    const second = sellFifo(first.lots, 500, 310, "2025-04-01")
    fy = applySalesToFy(emptyFy(indianFinancialYear("2025-04-01")), second.sales)
    const settled2 = settleFyTax(fy, DEFAULT_TAX)
    expect(fy.fy).toBe("2025-2026")
    expect(settled2.incrementalTax).toBeCloseTo(3_125, 6)
  })

  test("realized losses offset gains within the FY", () => {
    let fy = emptyFy("2024-2025")
    fy = applySalesToFy(fy, [
      {
        qty: 1,
        proceeds: 200_000,
        cost: 100_000,
        gain: 100_000,
        term: "stcg",
        holdDays: 100,
        buyDate: "2024-06-01",
      },
      {
        qty: 1,
        proceeds: 50_000,
        cost: 90_000,
        gain: -40_000,
        term: "stcg",
        holdDays: 80,
        buyDate: "2024-07-01",
      },
      {
        qty: 1,
        proceeds: 300_000,
        cost: 100_000,
        gain: 200_000,
        term: "ltcg",
        holdDays: 400,
        buyDate: "2023-01-01",
      },
    ])
    const due = fyTaxDue(fy, DEFAULT_TAX)
    // net STCG 60,000 * 20% = 12,000
    // net LTCG 200,000 - 125,000 = 75,000 * 12.5% = 9,375
    expect(due.netStcg).toBe(60_000)
    expect(due.netLtcg).toBe(200_000)
    expect(due.tax).toBeCloseTo(21_375, 6)
  })

  test("short-term loss can offset long-term gain", () => {
    let fy = emptyFy("2024-2025")
    fy = applySalesToFy(fy, [
      {
        qty: 1,
        proceeds: 10_000,
        cost: 50_000,
        gain: -40_000,
        term: "stcg",
        holdDays: 40,
        buyDate: "2024-06-01",
      },
      {
        qty: 1,
        proceeds: 300_000,
        cost: 100_000,
        gain: 200_000,
        term: "ltcg",
        holdDays: 400,
        buyDate: "2023-01-01",
      },
    ])
    const due = fyTaxDue(fy, DEFAULT_TAX)
    // LTCG 160,000 after STCL; exemption 125,000; taxable 35,000 * 12.5%
    expect(due.netLtcg).toBe(160_000)
    expect(due.tax).toBeCloseTo(4_375, 6)
  })
})
