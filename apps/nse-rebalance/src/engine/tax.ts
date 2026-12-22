import { daysBetween, indianFinancialYear } from "./math"
import type { TaxConfig } from "./types"
import { DEFAULT_TAX } from "./types"

export type TaxLot = {
  qty: number
  costPerShare: number
  buyDate: string
}

export type FyTaxState = {
  fy: string
  stcg: number
  stcl: number
  ltcg: number
  ltcl: number
  taxPaid: number
  exemptionUsed: number
}

export type RealizedSale = {
  qty: number
  proceeds: number
  cost: number
  gain: number
  term: "stcg" | "ltcg"
  holdDays: number
  buyDate: string
}

export function emptyFy(fy: string): FyTaxState {
  return { fy, stcg: 0, stcl: 0, ltcg: 0, ltcl: 0, taxPaid: 0, exemptionUsed: 0 }
}

export function fyTaxDue(state: FyTaxState, cfg: TaxConfig = DEFAULT_TAX): {
  tax: number
  netStcg: number
  netLtcg: number
  exemptionUsed: number
} {
  let netSt = state.stcg - state.stcl
  let netLt = state.ltcg - state.ltcl
  // STCL offsets STCG first, then LTCG. LTCL offsets LTCG only.
  if (netSt < 0 && netLt > 0) {
    const offset = Math.min(-netSt, netLt)
    netLt -= offset
    netSt += offset
  }
  const taxableSt = Math.max(netSt, 0)
  const taxableLtBeforeExempt = Math.max(netLt, 0)
  const exemptionUsed = Math.min(cfg.ltcgExemption, taxableLtBeforeExempt)
  const taxableLt = Math.max(taxableLtBeforeExempt - cfg.ltcgExemption, 0)
  const tax = taxableSt * cfg.stcgRate + taxableLt * cfg.ltcgRate
  return { tax, netStcg: netSt, netLtcg: netLt, exemptionUsed }
}

export function sellFifo(
  lots: TaxLot[],
  qty: number,
  sellPrice: number,
  sellDate: string,
  sellCost = 0,
): { lots: TaxLot[]; sales: RealizedSale[]; proceeds: number } {
  let remaining = qty
  const next = lots.map((lot) => ({ ...lot }))
  const sales: RealizedSale[] = []
  let proceeds = 0
  const gross = qty * sellPrice
  const costRatio = gross > 0 ? sellCost / qty : 0

  while (remaining > 1e-12 && next.length) {
    const lot = next[0]
    const take = Math.min(lot.qty, remaining)
    const saleProceeds = take * sellPrice - take * costRatio
    const saleCost = take * lot.costPerShare
    const holdDays = daysBetween(lot.buyDate, sellDate)
    sales.push({
      qty: take,
      proceeds: saleProceeds,
      cost: saleCost,
      gain: saleProceeds - saleCost,
      term: holdDays >= 365 ? "ltcg" : "stcg",
      holdDays,
      buyDate: lot.buyDate,
    })
    proceeds += saleProceeds
    lot.qty -= take
    remaining -= take
    if (lot.qty <= 1e-12) next.shift()
  }
  if (remaining > 1e-8) {
    throw new Error(`FIFO sell exceeded lots by ${remaining}`)
  }
  return { lots: next, sales, proceeds }
}

export function applySalesToFy(state: FyTaxState, sales: RealizedSale[]): FyTaxState {
  const next = { ...state }
  for (const sale of sales) {
    if (sale.term === "stcg") {
      if (sale.gain >= 0) next.stcg += sale.gain
      else next.stcl += -sale.gain
    } else if (sale.gain >= 0) next.ltcg += sale.gain
    else next.ltcl += -sale.gain
  }
  return next
}

export function settleFyTax(
  state: FyTaxState,
  cfg: TaxConfig,
): { state: FyTaxState; incrementalTax: number; stcg: number; ltcg: number } {
  const due = fyTaxDue(state, cfg)
  const incrementalTax = Math.max(due.tax - state.taxPaid, 0)
  return {
    state: { ...state, taxPaid: state.taxPaid + incrementalTax, exemptionUsed: due.exemptionUsed },
    incrementalTax,
    stcg: due.netStcg,
    ltcg: due.netLtcg,
  }
}

export function ensureFy(state: FyTaxState | null, date: string): FyTaxState {
  const fy = indianFinancialYear(date)
  if (!state || state.fy !== fy) return emptyFy(fy)
  return state
}
