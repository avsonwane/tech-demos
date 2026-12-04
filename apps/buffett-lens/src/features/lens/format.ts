import type { Fact, YearRow } from "@/features/lens/types"

const MONTHS = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
]

export function sourceLabel(source: string): string {
  if (source === "sec-edgar") return "SEC EDGAR"
  if (source === "yahoo-finance") return "Yahoo Finance"
  if (source === "computed") return "Computed"
  return source
}

export function fiscalLabel(month: number | null, market: string): string {
  if (!month) return "Fiscal year-end month was not in the extract."
  const name = MONTHS[month - 1] ?? String(month)
  if (market === "IN") {
    return `Year ended ${name}. Indian fiscal years usually end in March.`
  }
  return `Fiscal year ended ${name}.`
}

function compact(value: number): string {
  const sign = value < 0 ? "-" : ""
  const number = Math.abs(value)
  if (number >= 1e12) return `${sign}${(number / 1e12).toFixed(1)}T`
  if (number >= 1e9) return `${sign}${(number / 1e9).toFixed(1)}B`
  if (number >= 1e6) return `${sign}${(number / 1e6).toFixed(1)}M`
  if (number >= 1e3) return `${sign}${(number / 1e3).toFixed(1)}k`
  return `${sign}${number.toFixed(2)}`
}

export function formatFact(cell: Fact | undefined, currency: string): string {
  if (!cell || cell.value == null || Number.isNaN(cell.value)) return "—"
  if (cell.unit === "ratio") return `${(cell.value * 100).toFixed(1)}%`
  if (cell.unit === "shares") return compact(cell.value)
  if (Math.abs(cell.value) < 1000) return `${currency} ${cell.value.toFixed(2)}`
  return `${currency} ${compact(cell.value)}`
}

export function formatMoney(value: number | null, currency: string): string {
  if (value == null || Number.isNaN(value)) return "—"
  if (Math.abs(value) >= 1_000_000) return `${currency} ${compact(value)}`
  return `${currency} ${value.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
}

export function formatRange(low: number | null, high: number | null, currency: string): string {
  if (low == null || high == null) return "—"
  const body = (value: number) =>
    value.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })
  return `${currency} ${body(low)}–${body(high)}`
}

export function cell(year: YearRow, field: string): Fact | undefined {
  const value = year[field]
  if (!value || typeof value !== "object" || !("value" in value)) return undefined
  return value
}

export function rowSource(years: YearRow[], field: string): string | null {
  const sources = years
    .map((year) => cell(year, field)?.source)
    .filter((source): source is string => Boolean(source))
  if (!sources.length) return null
  const unique = new Set(sources)
  if (unique.size === 1) return sources[0]
  return "mixed"
}
