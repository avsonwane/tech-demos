import { useEffect, useState } from "react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Separator } from "@/components/ui/separator"
import { CompareView } from "@/features/lens/CompareView"
import { analyze, compareProviders, fetchHealth } from "@/features/lens/api"
import { cell, fiscalLabel, formatFact, formatMoney, formatRange, rowSource, sourceLabel } from "@/features/lens/format"
import type { Comparison, Health, Study, YearRow } from "@/features/lens/types"

const MARKETS = [
  { id: "auto", label: "Auto" },
  { id: "US", label: "US" },
  { id: "IN", label: "India" },
] as const

const ROWS: { field: string; label: string }[] = [
  { field: "revenue", label: "Revenue" },
  { field: "operating_margin", label: "Operating margin" },
  { field: "net_margin", label: "Net margin" },
  { field: "roe", label: "Return on equity" },
  { field: "roic", label: "Return on capital" },
  { field: "debt", label: "Debt" },
  { field: "free_cash_flow", label: "Free cash flow" },
  { field: "shares", label: "Share count" },
  { field: "owner_earnings", label: "Owner earnings" },
]

export function LensApp() {
  const [ticker, setTicker] = useState("AAPL")
  const [market, setMarket] = useState<(typeof MARKETS)[number]["id"]>("auto")
  const [health, setHealth] = useState<Health | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [study, setStudy] = useState<Study | null>(null)
  const [comparison, setComparison] = useState<Comparison | null>(null)

  useEffect(() => {
    void fetchHealth().then(setHealth)
  }, [])

  async function run(nextTicker: string, nextMarket: typeof market, sample: boolean) {
    setTicker(nextTicker)
    setMarket(nextMarket)
    setLoading(true)
    setError(null)
    setComparison(null)
    try {
      setStudy(await analyze(nextTicker, nextMarket, sample))
    } catch (err) {
      setStudy(null)
      setError(err instanceof Error ? err.message : "The study did not run.")
    } finally {
      setLoading(false)
    }
  }

  async function runCompare(nextTicker: string, nextMarket: typeof market, sample: boolean) {
    setTicker(nextTicker)
    setMarket(nextMarket)
    setLoading(true)
    setError(null)
    setStudy(null)
    try {
      setComparison(await compareProviders(nextTicker, nextMarket, sample))
    } catch (err) {
      setComparison(null)
      setError(err instanceof Error ? err.message : "The comparison did not run.")
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="border-b">
        <div className="mx-auto flex max-w-5xl flex-col gap-4 px-6 py-10">
          <p className="text-[0.625rem] font-semibold tracking-widest text-muted-foreground uppercase">
            Study desk
          </p>
          <div className="flex flex-col gap-3">
            <h1 className="font-heading text-5xl tracking-tight">Buffett Lens</h1>
            <p className="max-w-2xl text-sm leading-6 text-muted-foreground">
              Eight questions, in the order of the{" "}
              <a className="underline underline-offset-4" href="https://hft.md/warren-buffett">
                hft.md Warren Buffett pack
              </a>
              . US statements come from SEC EDGAR. Indian statements come from Yahoo Finance. A range is not a
              target, and this is not investment advice.
            </p>
          </div>
          <p className="text-sm leading-6">{DISCLAIMER}</p>
        </div>
      </header>

      <main className="mx-auto flex max-w-5xl flex-col gap-8 px-6 py-8">
        <Card>
          <CardContent className="flex flex-col gap-6 pt-6">
            <form
              className="flex flex-col gap-4"
              onSubmit={(event) => {
                event.preventDefault()
                void run(ticker, market, false)
              }}
            >
              <div className="flex flex-col gap-2">
                <Label htmlFor="ticker">Ticker</Label>
                <Input
                  id="ticker"
                  value={ticker}
                  autoCapitalize="characters"
                  spellCheck={false}
                  placeholder="AAPL, RELIANCE.NS, TCS.BO"
                  onChange={(event) => setTicker(event.target.value)}
                />
              </div>
              <div className="flex flex-col gap-2">
                <span className="text-sm font-medium" id="market-label">
                  Market
                </span>
                <div className="flex flex-wrap gap-2" role="group" aria-labelledby="market-label">
                  {MARKETS.map((item) => (
                    <Button
                      key={item.id}
                      type="button"
                      variant={market === item.id ? "default" : "outline"}
                      aria-pressed={market === item.id}
                      onClick={() => setMarket(item.id)}
                    >
                      {item.label}
                    </Button>
                  ))}
                </div>
                <p className="text-xs leading-5 text-muted-foreground">
                  Auto treats a .NS or .BO suffix as India and anything else as the US. India appends .NS when you
                  leave the suffix off.
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <Button type="submit" disabled={loading || ticker.trim() === ""}>
                  {loading ? "Reading the record…" : "Run checklist"}
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  disabled={loading || ticker.trim() === ""}
                  onClick={() => void runCompare(ticker, market, false)}
                >
                  Compare Claude and Gemini
                </Button>
                <Button type="button" variant="outline" disabled={loading} onClick={() => void run("AAPL", "US", true)}>
                  Cached AAPL
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  disabled={loading}
                  onClick={() => void run("ASIANPAINT.NS", "IN", true)}
                >
                  Cached ASIANPAINT.NS
                </Button>
              </div>
            </form>
            <p className="text-xs leading-5 text-muted-foreground">{health ? voiceLine(health) : "The study service starts with bun run dev."}</p>
          </CardContent>
        </Card>

        {error ? (
          <Card>
            <CardContent className="pt-6 text-sm leading-6">{error}</CardContent>
          </Card>
        ) : null}

        {study ? <StudyView study={study} /> : null}
        {comparison ? (
          <>
            <CompareView study={comparison} />
            <NumbersTable
              years={comparison.fundamentals.years}
              currency={comparison.fundamentals.currency}
              gaps={comparison.fundamentals.gaps}
            />
          </>
        ) : null}
      </main>
    </div>
  )
}

function voiceLine(health: Health): string {
  const selected = health.chat_provider === "gemini" ? "Gemini" : "Claude"
  const model = health.chat_model ? ` (${health.chat_model})` : ""
  const voice = health.llm_configured
    ? `${selected}${model}, with the computed verdict kept`
    : `deterministic sample, ${selected} selected, no API key`
  return `Checklist voice: ${voice}. Compare runs Claude and Gemini together. Indian price provider: ${health.india_price_provider}.`
}

const DISCLAIMER =
  "Not investment advice. This page does not give a price target and does not say buy or sell. Berkshire Hathaway and the Buffett family do not endorse it."

function StudyView({ study }: { study: Study }) {
  const { fundamentals: fund, review, price } = study
  const band = review.intrinsic_value_range
  return (
    <div className="flex flex-col gap-8">
      <section className="flex flex-col gap-3">
        <div className="flex flex-wrap items-baseline gap-3">
          <h2 className="font-heading text-4xl tracking-tight">{fund.name}</h2>
          <span className="text-sm text-muted-foreground">{study.ticker}</span>
        </div>
        <div className="flex flex-wrap gap-x-4 gap-y-1">
          <Badge>{fund.market === "IN" ? "India" : "United States"}</Badge>
          <Badge variant="secondary">{fund.currency}</Badge>
          <Badge variant="secondary">{fund.statement_label}</Badge>
          <Badge variant="secondary">{study.origin === "cached-sample" ? "Cached sample" : "Live fetch"}</Badge>
          <Badge variant="secondary">{review.mode_label}</Badge>
        </div>
        <p className="max-w-3xl text-sm leading-6 text-muted-foreground">{study.origin_note}</p>
        <p className="max-w-3xl text-sm leading-6 text-muted-foreground">{review.mode_note}</p>
        <p className="text-sm leading-6">{fiscalLabel(fund.fiscal_year_end_month, fund.market)}</p>
        <p className="max-w-3xl text-sm leading-6 text-muted-foreground">{fund.statement_note}</p>
      </section>

      <section className="grid gap-4 md:grid-cols-3">
        <Card className="md:col-span-1">
          <CardContent className="flex flex-col gap-2 pt-6">
            <p className="text-[0.625rem] font-semibold tracking-widest text-muted-foreground uppercase">Verdict</p>
            <p className="font-heading text-3xl tracking-tight">
              {review.verdict ?? "Verdict withheld"}
            </p>
            <p className="text-sm leading-6">{review.verdict_reason}</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="flex flex-col gap-2 pt-6">
            <p className="text-[0.625rem] font-semibold tracking-widest text-muted-foreground uppercase">
              Intrinsic value range
            </p>
            <p className="font-heading text-2xl tracking-tight whitespace-nowrap">
              {formatRange(band.low, band.high, band.currency)}
            </p>
            <p className="text-sm leading-6 text-muted-foreground">per share, no-growth band</p>
            <p className="text-sm leading-6">{band.note}</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="flex flex-col gap-2 pt-6">
            <p className="text-[0.625rem] font-semibold tracking-widest text-muted-foreground uppercase">
              Margin of safety
            </p>
            <p className="text-sm leading-6">
              Price {formatMoney(price.value, price.currency)} · {price.provider_label}
            </p>
            {price.note ? <p className="text-sm leading-6 text-muted-foreground">{price.note}</p> : null}
            <p className="text-sm leading-6">{review.margin_of_safety.framing}</p>
          </CardContent>
        </Card>
      </section>

      <section className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardContent className="flex flex-col gap-3 pt-6">
            <h3 className="font-heading text-2xl">What we know</h3>
            <ul className="flex flex-col gap-2 text-sm leading-6">
              {review.known.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="flex flex-col gap-3 pt-6">
            <h3 className="font-heading text-2xl">What we don't know</h3>
            <ul className="flex flex-col gap-2 text-sm leading-6">
              {review.unknown.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </CardContent>
        </Card>
      </section>

      <NumbersTable years={fund.years} currency={fund.currency} gaps={fund.gaps} />

      <section className="flex flex-col gap-6">
        <h3 className="font-heading text-3xl">The checklist</h3>
        {review.steps.map((step) => (
          <article key={step.id} className="flex flex-col gap-3 border-t pt-4">
            <h4 className="font-heading text-2xl">
              {step.n}. {step.title}
            </h4>
            <p className="max-w-3xl text-sm leading-6">{step.assessment}</p>
            <ul className="flex flex-col gap-2">
              {step.letters.map((letter) => (
                <li key={`${step.id}-${letter.year}-${letter.work}`} className="text-sm leading-6 text-muted-foreground">
                  <a className="underline underline-offset-4" href={letter.url}>
                    {letter.year} {letter.work}
                  </a>
                  . {letter.paraphrase}
                </li>
              ))}
            </ul>
          </article>
        ))}
      </section>

      <Separator />
      <section className="flex flex-col gap-3 text-sm leading-6">
        <p>{review.next_question}</p>
        <p className="text-muted-foreground">{review.index_fund_note}</p>
        <p>{review.disclaimer}</p>
        <p className="text-muted-foreground">
          Source:{" "}
          <a className="underline underline-offset-4" href={review.source.url}>
            {review.source.title}
          </a>
          . Bookmark:{" "}
          <a className="underline underline-offset-4" href={review.source.bookmark}>
            the X post this demo came from
          </a>
          .
        </p>
      </section>
    </div>
  )
}

function NumbersTable({ years, currency, gaps }: { years: YearRow[]; currency: string; gaps: string[] }) {
  return (
    <section className="flex flex-col gap-3">
      <h3 className="font-heading text-3xl">The numbers</h3>
      <div className="overflow-x-auto border">
        <table className="w-full border-collapse text-sm">
          <thead>
            <tr className="border-b text-left">
              <th className="px-3 py-2 font-medium">Line</th>
              {years.map((year) => (
                <th key={year.fy} className="px-3 py-2 font-medium tabular-nums">
                  FY{year.fy}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {ROWS.map((row) => {
              const source = rowSource(years, row.field)
              return (
                <tr key={row.field} className="border-b last:border-b-0">
                  <th className="px-3 py-2 text-left font-medium">
                    <span className="block">{row.label}</span>
                    {source ? (
                      <Badge variant="secondary">{source === "mixed" ? "Mixed sources" : sourceLabel(source)}</Badge>
                    ) : (
                      <Badge variant="secondary">Gap</Badge>
                    )}
                  </th>
                  {years.map((year) => (
                    <td key={`${row.field}-${year.fy}`} className="px-3 py-2 tabular-nums">
                      {formatFact(cell(year, row.field), currency)}
                    </td>
                  ))}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      {gaps.length ? (
        <div className="flex flex-col gap-2">
          <p className="text-[0.625rem] font-semibold tracking-widest text-muted-foreground uppercase">Data gaps</p>
          <ul className="flex flex-col gap-1 text-sm leading-6 text-muted-foreground">
            {gaps.map((gap) => (
              <li key={gap}>{gap}</li>
            ))}
          </ul>
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">No data gaps were recorded for these lines.</p>
      )}
    </section>
  )
}
