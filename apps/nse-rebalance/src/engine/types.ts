export type RebalanceMode =
  | "bh"
  | "daily"
  | "weekly"
  | "monthly"
  | "quarterly"
  | "annual"
  | "band"
  | "inv_vol_monthly"
  | "inv_vol_band"
  | "universal_daily"
  | "universal_monthly"

export type PriceWindow = {
  dates: string[]
  tickers: string[]
  prices: number[][]
}

export type Metrics = {
  end_val: number
  mult: number
  cagr: number
  vol: number
  sharpe: number
  mdd: number
  ann_turnover: number
  rebal_count: number
  years: number
}

export type TradeLeg = {
  ticker: string
  side: "buy" | "sell"
  amount: number
}

export type RebalanceEvent = {
  date: string
  preWeights: number[]
  targetWeights: number[]
  buys: TradeLeg[]
  sells: TradeLeg[]
  tradedNotional: number
  costPaid: number
  stcg: number
  ltcg: number
  taxPaid: number
  portfolioValue: number
}

export type SimResult = {
  equity: number[]
  weights: number[][]
  turnover: number
  rebalCount: number
  costPaid: number
  taxPaid: number
  events: RebalanceEvent[]
}

export type TaxConfig = {
  enabled: boolean
  stcgRate: number
  ltcgRate: number
  ltcgExemption: number
}

export const DEFAULT_TAX: TaxConfig = {
  enabled: false,
  stcgRate: 0.2,
  ltcgRate: 0.125,
  ltcgExemption: 125_000,
}

export const RF_DEFAULT = 0.06
export const COST_NSE_DEFAULT = 0.0025
export const START_CAPITAL_DEFAULT = 100_000
