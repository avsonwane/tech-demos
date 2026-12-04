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

const LAKH = 100_000
const CRORE = 10_000_000
const LAKH_CRORE = 1_000_000_000_000

function compact(value: number): string {
  const sign = value < 0 ? "-" : ""
  const number = Math.abs(value)
  if (number >= 1e12) return `${sign}${(number / 1e12).toFixed(1)}T`
  if (number >= 1e9) return `${sign}${(number / 1e9).toFixed(1)}B`
  if (number >= 1e6) return `${sign}${(number / 1e6).toFixed(1)}M`
  if (number >= 1e3) return `${sign}${(number / 1e3).toFixed(1)}k`
  return `${sign}${number.toFixed(2)}`
}

export function groupIndian(whole: number): string {
  const digits = String(Math.abs(Math.trunc(whole)))
  if (digits.length <= 3) return digits
  const tail = digits.slice(-3)
  let head = digits.slice(0, -3)
  const parts: string[] = []
  while (head.length > 0) {
    parts.push(head.slice(-2))
    head = head.slice(0, -2)
  }
  return `${parts.reverse().join(",")},${tail}`
}

function scaledInr(number: number, unit: number): string {
  const scaled = Math.round((number / unit) * 100) / 100
  const [whole, frac] = scaled.toFixed(2).split(".")
  const grouped = groupIndian(Number(whole))
  if (frac === "00") return grouped
  return `${grouped}.${frac.replace(/0+$/, "")}`
}

export function formatInr(value: number): string {
  const sign = value < 0 ? "-" : ""
  const number = Math.abs(value)
  let body: string
  if (number >= LAKH_CRORE) body = `${scaledInr(number, LAKH_CRORE)} lakh crore`
  else if (number >= CRORE) body = `${scaledInr(number, CRORE)} crore`
  else if (number >= LAKH) body = `${scaledInr(number, LAKH)} lakh`
  else body = `${groupIndian(Math.trunc(number))}.${number.toFixed(2).split(".")[1]}`
  return `${sign}₹${body}`
}

function isInr(currency: string): boolean {
  return currency.trim().toUpperCase() === "INR"
}

export function formatFact(cell: Fact | undefined, currency: string): string {
  if (!cell || cell.value == null || Number.isNaN(cell.value)) return "—"
  if (cell.unit === "ratio") return `${(cell.value * 100).toFixed(1)}%`
  if (cell.unit === "shares") return compact(cell.value)
  if (isInr(currency)) return formatInr(cell.value)
  if (Math.abs(cell.value) < 1000) return `${currency} ${cell.value.toFixed(2)}`
  return `${currency} ${compact(cell.value)}`
}

export function formatMoney(value: number | null, currency: string): string {
  if (value == null || Number.isNaN(value)) return "—"
  if (isInr(currency)) return formatInr(value)
  if (Math.abs(value) >= 1_000_000) return `${currency} ${compact(value)}`
  return `${currency} ${value.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
}

export function formatRange(low: number | null, high: number | null, currency: string): string {
  if (low == null || high == null) return "—"
  if (isInr(currency)) return `${formatInr(low)}–${formatInr(high)}`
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
