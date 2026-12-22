/**
 * Compact prices_clean.csv into a columnar Float64 snapshot.
 *
 * Full IEEE-754 precision is kept so the TypeScript simulator can match
 * run_backtests.py / results.json. Two-decimal rounding would change daily
 * returns and break parity.
 *
 * Usage (from apps/nse-rebalance):
 *   bun scripts/compact-prices.ts
 */
import { mkdirSync, readFileSync, writeFileSync } from "node:fs"
import { dirname, join } from "node:path"
import { fileURLToPath } from "node:url"
import { gzipSync } from "node:zlib"

const root = join(dirname(fileURLToPath(import.meta.url)), "..")
const csvPath = join(root, "data/source/prices_clean.csv")
const universeSrc = join(root, "data/source/universe.json")
const outDir = join(root, "public/data")

function parseCsv(text: string): { header: string[]; rows: string[][] } {
  const lines = text.replace(/^\uFEFF/, "").trimEnd().split(/\r?\n/)
  const header = lines[0].split(",")
  const rows = lines.slice(1).map((line) => line.split(","))
  return { header, rows }
}

const csv = parseCsv(readFileSync(csvPath, "utf8"))
const tickers = csv.header.slice(1)
const dates = csv.rows.map((row) => row[0])
const nDays = dates.length
const nAssets = tickers.length

const prices = new Float64Array(nDays * nAssets)
for (let t = 0; t < nDays; t++) {
  const row = csv.rows[t]
  if (row.length !== csv.header.length) {
    throw new Error(`Row ${dates[t]} has ${row.length} fields, expected ${csv.header.length}`)
  }
  for (let i = 0; i < nAssets; i++) {
    const raw = row[i + 1]
    prices[t * nAssets + i] = raw === "" ? Number.NaN : Number(raw)
  }
}

mkdirSync(outDir, { recursive: true })
const bin = Buffer.from(prices.buffer, prices.byteOffset, prices.byteLength)
writeFileSync(join(outDir, "prices.f64"), bin)

const meta = {
  source: "data/source/prices_clean.csv",
  dtype: "float64-le",
  layout: "row-major",
  missing: "NaN",
  rows: nDays,
  cols: nAssets,
  start: dates[0],
  end: dates[dates.length - 1],
  dates,
  tickers,
}
writeFileSync(join(outDir, "prices-meta.json"), JSON.stringify(meta))
writeFileSync(join(outDir, "universe.json"), readFileSync(universeSrc))

const gz = gzipSync(bin, { level: 9 })
console.log(
  JSON.stringify(
    {
      days: nDays,
      tickers: nAssets,
      bytes: bin.byteLength,
      gzipBytes: gz.byteLength,
      gzipMB: Number((gz.byteLength / (1024 * 1024)).toFixed(3)),
      start: dates[0],
      end: dates[dates.length - 1],
    },
    null,
    2,
  ),
)
