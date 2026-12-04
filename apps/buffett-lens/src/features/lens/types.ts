export type Fact = {
  value: number
  source: string
  unit: string
}

export type YearRow = {
  fy: number
  period_end: string | null
  roe_basis?: string
  owner_earnings_note?: string
  tax_rate_basis?: string
} & Record<string, Fact | number | string | null | undefined>

export type Fundamentals = {
  ticker: string
  name: string
  market: "US" | "IN"
  currency: string
  fiscal_year_end_month: number | null
  statement_source: string
  statement_label: string
  statement_note: string
  years: YearRow[]
  gaps: string[]
}

export type PriceQuote = {
  value: number | null
  currency: string
  share_basis?: string | null
  provider: string
  provider_label: string
  as_of: string | null
  note: string
}

export type LetterNote = {
  year: number
  work: string
  url: string
  paraphrase: string
}

export type Step = {
  id: string
  n: number
  title: string
  assessment: string
  letters: LetterNote[]
}

export type Review = {
  mode: "sample" | "llm"
  mode_label: string
  mode_note: string
  model: string | null
  verdict: "worth studying" | "wait for price" | "too hard" | null
  verdict_reason: string
  known: string[]
  unknown: string[]
  next_question: string
  intrinsic_value_range: {
    low: number | null
    high: number | null
    currency: string
    share_basis?: string | null
    per: string
    method: string
    multiple_low: number | null
    multiple_high: number | null
    owner_earnings_per_share: number | null
    years_used: number[]
    note: string
  }
  margin_of_safety: {
    status: "comparable" | "not comparable" | "not applicable"
    reason: string | null
    price: number | null
    price_currency: string | null
    price_provider: string | null
    price_provider_label: string | null
    currency: string
    band_currency: string
    share_basis: string | null
    band_share_basis: string | null
    low: number | null
    high: number | null
    gap_to_low: number | null
    framing: string
  }
  steps: Step[]
  disclaimer: string
  index_fund_note: string
  source: { title: string; url: string; bookmark: string }
}

export type Study = {
  ticker: string
  market: "US" | "IN"
  origin: "live" | "cached-sample"
  origin_note: string
  fundamentals: Fundamentals
  price: PriceQuote
  review: Review
}

export type Health = {
  ok: boolean
  llm_configured: boolean
  chat_provider?: "anthropic" | "gemini"
  chat_model?: string
  anthropic_configured?: boolean
  gemini_configured?: boolean
  india_price_provider: string
}

export type TokenUse = {
  input_tokens: number | null
  output_tokens: number | null
  total_tokens?: number | null
}

export type CompareSide = {
  ok: boolean
  error: string | null
  latency_ms: number | null
  usage: TokenUse | null
  model: string | null
  mode: string | null
  mode_label: string | null
  mode_note: string | null
  review: Review | null
}

export type Comparison = {
  ticker: string
  market: "US" | "IN"
  origin: "live" | "cached-sample"
  origin_note: string
  fundamentals: Fundamentals
  price: PriceQuote
  shared: {
    verdict: Review["verdict"]
    verdict_reason: string
    intrinsic_value_range: Review["intrinsic_value_range"]
    margin_of_safety: Review["margin_of_safety"]
    disclaimer: string
    steps?: Step[]
  }
  anthropic: CompareSide
  gemini: CompareSide
  differences: { id: string; title: string }[]
  verdict_comparison: { shared: Review["verdict"]; differs: boolean; note: string }
  comparison_note: string
}
