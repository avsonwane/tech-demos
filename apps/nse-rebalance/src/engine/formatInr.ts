function indianGroup(n: number): string {
  const sign = n < 0 ? "-" : ""
  const abs = Math.abs(n)
  const [whole, frac] = abs.toFixed(abs % 1 === 0 ? 0 : 2).split(".")
  const last3 = whole.slice(-3)
  const rest = whole.slice(0, -3)
  const grouped = rest ? `${rest.replace(/\B(?=(\d{2})+(?!\d))/g, ",")},${last3}` : last3
  return frac ? `${sign}${grouped}.${frac}` : `${sign}${grouped}`
}

function trimNum(n: number, digits: number): string {
  const s = n.toFixed(digits)
  return s.replace(/\.0+$/, "").replace(/(\.\d*?)0+$/, "$1")
}

/** Format INR using lakh / crore / lakh-crore units. */
export function formatInr(value: number, opts?: { digits?: number }): string {
  if (!Number.isFinite(value)) return "—"
  const sign = value < 0 ? "-" : ""
  const abs = Math.abs(value)
  if (abs >= 1e12) {
    return `${sign}₹${trimNum(abs / 1e12, opts?.digits ?? 2)} lakh crore`
  }
  if (abs >= 1e7) {
    return `${sign}₹${(abs / 1e7).toFixed(2)} crore`
  }
  if (abs >= 1e5) {
    return `${sign}₹${(abs / 1e5).toFixed(2)} lakh`
  }
  const grouped = indianGroup(Number(abs.toFixed(2)))
  return `${sign}₹${grouped}`
}

export function formatPct(value: number, digits = 2): string {
  if (!Number.isFinite(value)) return "—"
  const sign = value > 0 ? "+" : ""
  return `${sign}${value.toFixed(digits)}%`
}

export function formatNum(value: number, digits = 2): string {
  if (!Number.isFinite(value)) return "—"
  return value.toFixed(digits)
}
