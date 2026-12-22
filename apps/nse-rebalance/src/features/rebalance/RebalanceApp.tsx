import { useEffect, useMemo, useState } from "react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Slider } from "@/components/ui/slider"
import { Switch } from "@/components/ui/switch"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { formatInr, formatNum, formatPct } from "@/engine/formatInr"
import { calcMetrics } from "@/engine/metrics"
import { displayName, displayTicker, PRESETS } from "@/engine/names"
import { buyAndHoldCurve, runStrategy, simulatePortfolio } from "@/engine/simulate"
import { simulateWithTax } from "@/engine/simulateTax"
import { lastFinitePrices, loadSnapshot, PERIODS, sliceWindow, type Snapshot } from "@/engine/snapshot"
import { tradeToday } from "@/engine/tradeToday"
import {
  COST_NSE_DEFAULT,
  RF_DEFAULT,
  START_CAPITAL_DEFAULT,
  type RebalanceMode,
  type SimResult,
} from "@/engine/types"
import { EquityChart, WeightChart } from "./charts"

const MODES: { id: RebalanceMode; label: string }[] = [
  { id: "bh", label: "Buy & Hold" },
  { id: "daily", label: "Daily" },
  { id: "weekly", label: "Weekly" },
  { id: "monthly", label: "Monthly" },
  { id: "quarterly", label: "Quarterly" },
  { id: "annual", label: "Annual" },
  { id: "band", label: "Drift Band" },
  { id: "inv_vol_monthly", label: "Inverse-Vol Monthly" },
  { id: "inv_vol_band", label: "Inverse-Vol Band" },
  { id: "universal_daily", label: "Cover Universal (Daily)" },
  { id: "universal_monthly", label: "Cover Universal (Monthly)" },
]

function downloadCsv(filename: string, rows: string[][]) {
  const csv = rows.map((r) => r.map((c) => `"${String(c).replaceAll('"', '""')}"`).join(",")).join("\n")
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8" })
  const url = URL.createObjectURL(blob)
  const a = document.createElement("a")
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}

export function RebalanceApp() {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [tickers, setTickers] = useState<string[]>(["BEL.NS", "DIVISLAB.NS"])
  const [weights, setWeights] = useState<number[]>([0.5, 0.5])
  const [capital, setCapital] = useState(START_CAPITAL_DEFAULT)
  const [period, setPeriod] = useState<"3Y" | "5Y" | "10Y" | "15Y" | "custom">("15Y")
  const [customStart, setCustomStart] = useState("2011-12-22")
  const [customEnd, setCustomEnd] = useState("2026-12-22")
  const [mode, setMode] = useState<RebalanceMode>("band")
  const [bandPct, setBandPct] = useState(10)
  const [costPct, setCostPct] = useState(0.25)
  const [rfPct, setRfPct] = useState(6)
  const [taxOn, setTaxOn] = useState(false)
  const [stcgPct, setStcgPct] = useState(20)
  const [ltcgPct, setLtcgPct] = useState(12.5)
  const [exemption, setExemption] = useState(125_000)
  const [logScale, setLogScale] = useState(true)
  const [query, setQuery] = useState("")
  const [sector, setSector] = useState("all")
  const [logOpen, setLogOpen] = useState(false)
  const [holdMode, setHoldMode] = useState<"shares" | "value">("value")
  const [holdings, setHoldings] = useState<Record<string, string>>({
    "BEL.NS": "52000",
    "DIVISLAB.NS": "48000",
  })

  useEffect(() => {
    loadSnapshot()
      .then(setSnapshot)
      .catch((err: unknown) => setLoadError(err instanceof Error ? err.message : String(err)))
  }, [])

  const range = period === "custom" ? { start: customStart, end: customEnd } : PERIODS[period]
  const band = bandPct / 100
  const cost = costPct / 100
  const rf = rfPct / 100
  const universal = mode === "universal_daily" || mode === "universal_monthly"
  const bandMode = mode === "band" || mode === "inv_vol_band"

  const sectors = useMemo(() => {
    if (!snapshot) return []
    return Array.from(new Set(snapshot.meta.tickers.map((t) => snapshot.universe[t] ?? "Other"))).sort()
  }, [snapshot])

  const picker = useMemo(() => {
    if (!snapshot) return []
    const q = query.trim().toLowerCase()
    return snapshot.meta.tickers.filter((t) => {
      const sec = snapshot.universe[t] ?? "Other"
      if (sector !== "all" && sec !== sector) return false
      if (!q) return true
      return t.toLowerCase().includes(q) || displayName(t).toLowerCase().includes(q) || sec.toLowerCase().includes(q)
    })
  }, [snapshot, query, sector])

  const computed = useMemo(() => {
    if (!snapshot) return null
    if (tickers.length < 2 || tickers.length > 6) return { error: "Pick 2 to 6 assets." }
    if (universal && tickers.length !== 2) {
      return { error: "Cover's Universal Portfolio needs exactly two assets." }
    }
    try {
      const window = sliceWindow(snapshot, tickers, range.start, range.end)
      const niftyWindow = sliceWindow(snapshot, ["^NSEI"], range.start, range.end)
      const tw = weights.length === tickers.length ? weights : tickers.map(() => 1 / tickers.length)
      const tax = {
        enabled: taxOn,
        stcgRate: stcgPct / 100,
        ltcgRate: ltcgPct / 100,
        ltcgExemption: exemption,
      }
      const selected: SimResult = taxOn
        ? simulateWithTax(window, { targetWeights: tw, mode, band, costPerSide: cost, capital, tax })
        : runStrategy(window, mode, { targetWeights: tw, band, costPerSide: cost, capital })
      const bh = simulatePortfolio(window, { targetWeights: tw, mode: "bh", capital })
      const daily: SimResult = taxOn
        ? simulateWithTax(window, {
            targetWeights: tw,
            mode: "daily",
            band,
            costPerSide: cost,
            capital,
            tax,
          })
        : simulatePortfolio(window, {
            targetWeights: tw,
            mode: "daily",
            costPerSide: cost,
            capital,
          })
      const legs = tickers.map((ticker, i) => ({
        ticker,
        equity: buyAndHoldCurve(window, i),
      }))
      const nifty = buyAndHoldCurve(niftyWindow, 0)
      const niftyByDate = new Map(niftyWindow.dates.map((d, i) => [d, nifty[i]]))
      return { window, selected, bh, daily, legs, niftyByDate, tw, error: null as string | null }
    } catch (err) {
      return { error: err instanceof Error ? err.message : String(err) }
    }
  }, [snapshot, tickers, weights, range.start, range.end, mode, band, cost, capital, taxOn, stcgPct, ltcgPct, exemption, universal])

  const today = useMemo(() => {
    if (!snapshot) return null
    const prices = lastFinitePrices(snapshot, tickers)
    return tradeToday({
      tickers,
      holdings: tickers.map((ticker) => {
        const raw = Number(holdings[ticker] ?? 0)
        return holdMode === "shares" ? { ticker, shares: raw } : { ticker, value: raw }
      }),
      prices,
      targetWeights: weights,
      band,
      costPerSide: cost,
    })
  }, [snapshot, tickers, holdings, holdMode, weights, band, cost])

  function applyPreset(next: readonly string[]) {
    setTickers([...next])
    setWeights(next.map(() => 1 / next.length))
    const nextHold: Record<string, string> = {}
    next.forEach((t) => {
      nextHold[t] = String(Math.round(capital / next.length))
    })
    setHoldings(nextHold)
  }

  function toggleTicker(ticker: string) {
    setTickers((prev) => {
      let next: string[]
      if (prev.includes(ticker)) next = prev.filter((t) => t !== ticker)
      else if (prev.length >= 6) return prev
      else next = [...prev, ticker]
      setWeights(next.map(() => 1 / Math.max(next.length, 1)))
      setHoldings((h) => {
        const copy = { ...h }
        if (!copy[ticker]) copy[ticker] = String(Math.round(capital / Math.max(next.length, 1)))
        return copy
      })
      return next
    })
  }

  if (loadError) {
    return <div className="p-8 text-destructive">Could not load the NSE snapshot: {loadError}</div>
  }
  if (!snapshot || !computed) {
    return <div className="p-8 text-muted-foreground">Loading 15-year NSE snapshot…</div>
  }

  const selectedMetrics =
    "selected" in computed && computed.selected
      ? calcMetrics(
          computed.selected.equity,
          computed.window.dates,
          computed.selected.turnover,
          computed.selected.rebalCount,
          rf,
        )
      : null

  return (
    <div className="min-h-svh bg-background text-foreground">
      <header className="border-b border-border/70 px-4 py-5 md:px-8">
        <p className="text-xs tracking-[0.2em] text-muted-foreground uppercase">NSE · Cover CRP</p>
        <h1 className="font-heading mt-1 text-3xl tracking-wide md:text-4xl">Constant Rebalanced Portfolio</h1>
        <p className="mt-2 max-w-3xl text-sm leading-relaxed text-muted-foreground">
          Interactive calculator for volatility pumping on a bundled 15-year NSE snapshot (Jan 2011–Dec 2026).
          Research demo only — not investment advice. Adjusted prices, no live quotes.
        </p>
      </header>

      <main className="mx-auto flex w-full max-w-7xl flex-col gap-5 overflow-x-hidden px-4 py-5 md:px-8">
        <div className="flex flex-wrap gap-2">
          {PRESETS.map((preset) => (
            <Button
              key={preset.id}
              variant={tickers.join() === preset.tickers.join() ? "default" : "outline"}
              onClick={() => applyPreset(preset.tickers)}
            >
              {preset.label}
            </Button>
          ))}
        </div>

        <div className="grid gap-5 lg:grid-cols-[minmax(0,320px)_minmax(0,1fr)]">
          <Card className="min-w-0">
            <CardHeader>
              <CardTitle>Portfolio</CardTitle>
              <CardDescription>2–6 names, editable target weights, INR capital.</CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-3">
              <div className="grid gap-1.5">
                <Label htmlFor="capital">Starting capital</Label>
                <Input
                  id="capital"
                  type="number"
                  value={capital}
                  onChange={(e) => setCapital(Number(e.target.value) || 0)}
                />
                <p className="text-xs text-muted-foreground">{formatInr(capital)}</p>
              </div>
              <div className="grid gap-1.5">
                <Label>Search tickers</Label>
                <Input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="BEL, pharma, gold…" />
              </div>
              <Select value={sector} onValueChange={setSector}>
                <SelectTrigger className="w-full">
                  <SelectValue placeholder="Sector" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All sectors</SelectItem>
                  {sectors.map((s) => (
                    <SelectItem key={s} value={s}>
                      {s}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <div className="max-h-40 overflow-auto rounded-none border border-border/70 p-2">
                {picker.map((t) => (
                  <button
                    key={t}
                    type="button"
                    onClick={() => toggleTicker(t)}
                    className={`flex w-full items-center justify-between px-1 py-1 text-left text-xs ${
                      tickers.includes(t) ? "bg-muted" : ""
                    }`}
                  >
                    <span>
                      {displayTicker(t)} · {displayName(t)}
                    </span>
                    <span className="text-muted-foreground">{snapshot.universe[t]}</span>
                  </button>
                ))}
              </div>
              <div className="flex flex-col gap-2">
                {tickers.map((t, i) => (
                  <div key={t} className="grid grid-cols-[1fr_80px] items-center gap-2">
                    <div>
                      <div className="text-sm">{displayName(t)}</div>
                      <div className="text-xs text-muted-foreground">{snapshot.universe[t]}</div>
                    </div>
                    <Input
                      type="number"
                      step="0.01"
                      value={weights[i] ?? 0}
                      onChange={(e) => {
                        const next = weights.slice()
                        next[i] = Number(e.target.value)
                        setWeights(next)
                      }}
                    />
                  </div>
                ))}
                <Button
                  variant="outline"
                  onClick={() => {
                    const sum = weights.reduce((a, b) => a + b, 0) || 1
                    setWeights(weights.map((w) => w / sum))
                  }}
                >
                  Normalize weights
                </Button>
              </div>
            </CardContent>
          </Card>

          <div className="flex min-w-0 flex-col gap-5">
            <Card>
              <CardHeader>
                <CardTitle>Strategy controls</CardTitle>
                <CardDescription>Every slider recalculates in the browser.</CardDescription>
              </CardHeader>
              <CardContent className="grid gap-4 md:grid-cols-2">
                <div className="grid gap-1.5">
                  <Label>Date range</Label>
                  <Select value={period} onValueChange={(v) => setPeriod(v as typeof period)}>
                    <SelectTrigger className="w-full">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="3Y">3Y</SelectItem>
                      <SelectItem value="5Y">5Y</SelectItem>
                      <SelectItem value="10Y">10Y</SelectItem>
                      <SelectItem value="15Y">15Y</SelectItem>
                      <SelectItem value="custom">Custom</SelectItem>
                    </SelectContent>
                  </Select>
                  {period === "custom" && (
                    <div className="grid grid-cols-2 gap-2">
                      <Input type="date" value={customStart} onChange={(e) => setCustomStart(e.target.value)} />
                      <Input type="date" value={customEnd} onChange={(e) => setCustomEnd(e.target.value)} />
                    </div>
                  )}
                </div>
                <div className="grid gap-1.5">
                  <Label>Rebalancing rule</Label>
                  <Select value={mode} onValueChange={(v) => setMode(v as RebalanceMode)}>
                    <SelectTrigger className="w-full">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {MODES.map((m) => (
                        <SelectItem key={m.id} value={m.id}>
                          {m.label}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                {bandMode && (
                  <div className="grid gap-1.5">
                    <Label>Drift band ±{bandPct}%</Label>
                    <Slider min={1} max={30} step={1} value={[bandPct]} onValueChange={(v) => setBandPct(v[0] ?? 10)} />
                  </div>
                )}
                <div className="grid gap-1.5">
                  <Label>NSE cost {costPct.toFixed(2)}% per side</Label>
                  <Slider min={0} max={1} step={0.01} value={[costPct]} onValueChange={(v) => setCostPct(v[0] ?? 0.25)} />
                </div>
                <div className="grid gap-1.5">
                  <Label htmlFor="rf">Risk-free rate %</Label>
                  <Input id="rf" type="number" step="0.1" value={rfPct} onChange={(e) => setRfPct(Number(e.target.value))} />
                </div>
                <div className="flex items-center justify-between gap-3 rounded-none border border-border/70 px-3 py-2">
                  <div>
                    <div className="flex items-center gap-2 text-sm">
                      Indian STCG/LTCG tax drag
                      <Tooltip>
                        <TooltipTrigger className="text-xs underline">assumptions</TooltipTrigger>
                        <TooltipContent className="max-w-xs text-xs leading-relaxed">
                          FIFO lots on every rebalance sell. STCG 20% if held &lt; 365 days. LTCG 12.5% if held ≥ 365
                          days, after a ₹1.25 lakh exemption per Indian FY (1 Apr–31 Mar). STCL offsets STCG then LTCG;
                          LTCL offsets LTCG only. No surcharge or cess. GOLDBEES is modeled with the same listed-equity
                          rates. Tax is paid from the portfolio on the rebalance date. Buy-and-hold realizes no tax until
                          a modeled sell.
                        </TooltipContent>
                      </Tooltip>
                    </div>
                    <p className="text-xs text-muted-foreground">Toggle to see post-tax CAGR and tax paid.</p>
                  </div>
                  <Switch checked={taxOn} onCheckedChange={setTaxOn} />
                </div>
                {taxOn && (
                  <div className="grid grid-cols-3 gap-2 md:col-span-2">
                    <div>
                      <Label>STCG %</Label>
                      <Input type="number" value={stcgPct} onChange={(e) => setStcgPct(Number(e.target.value))} />
                    </div>
                    <div>
                      <Label>LTCG %</Label>
                      <Input type="number" value={ltcgPct} onChange={(e) => setLtcgPct(Number(e.target.value))} />
                    </div>
                    <div>
                      <Label>LTCG exemption ₹</Label>
                      <Input type="number" value={exemption} onChange={(e) => setExemption(Number(e.target.value))} />
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>

            {computed.error && <p className="text-sm text-destructive">{computed.error}</p>}

            {"selected" in computed && computed.selected && selectedMetrics && (
              <>
                <Card className="min-w-0">
                  <CardHeader className="flex flex-row items-start justify-between gap-3">
                    <div>
                      <CardTitle>Equity curve</CardTitle>
                      <CardDescription>
                        Selected strategy vs buy & hold, daily rebalance, each leg, and Nifty 50. Dots mark rebalance
                        dates.
                      </CardDescription>
                    </div>
                    <Button variant="outline" onClick={() => setLogScale((v) => !v)}>
                      {logScale ? "Scale: Log" : "Scale: Linear"}
                    </Button>
                  </CardHeader>
                  <CardContent>
                    <EquityChart
                      log={logScale}
                      markers={
                        computed.selected.events.length <= 120
                          ? computed.selected.events.map((e) => e.date)
                          : []
                      }
                      series={[
                        {
                          name: "Selected",
                          data: computed.window.dates.map((d, i) => ({
                            time: d,
                            value: computed.selected.equity[i] * capital,
                          })),
                        },
                        {
                          name: "Buy & Hold",
                          color: "#78716c",
                          data: computed.window.dates.map((d, i) => ({
                            time: d,
                            value: computed.bh.equity[i] * capital,
                          })),
                        },
                        {
                          name: "Daily",
                          color: "#1d4ed8",
                          data: computed.window.dates.map((d, i) => ({
                            time: d,
                            value: computed.daily.equity[i] * capital,
                          })),
                        },
                        ...computed.legs.map((leg, i) => ({
                          name: displayTicker(leg.ticker),
                          color: ["#7c3aed", "#be123c", "#0f766e", "#b45309"][i % 4],
                          data: computed.window.dates.map((d, idx) => ({
                            time: d,
                            value: leg.equity[idx] * capital,
                          })),
                        })),
                        {
                          name: "Nifty 50",
                          color: "#44403c",
                          data: computed.window.dates
                            .filter((d) => computed.niftyByDate.has(d))
                            .map((d) => ({
                              time: d,
                              value: (computed.niftyByDate.get(d) ?? 1) * capital,
                            })),
                        },
                      ]}
                    />
                    <div className="mt-3 flex flex-wrap gap-2 text-xs text-muted-foreground">
                      <Badge variant="outline">Selected</Badge>
                      <Badge variant="outline">Buy & Hold</Badge>
                      <Badge variant="outline">Daily</Badge>
                      {tickers.map((t) => (
                        <Badge key={t} variant="outline">
                          {displayTicker(t)}
                        </Badge>
                      ))}
                      <Badge variant="outline">Nifty 50</Badge>
                    </div>
                  </CardContent>
                </Card>

                <Card className="min-w-0">
                  <CardHeader>
                    <CardTitle>Weight drift</CardTitle>
                    <CardDescription>
                      Asset weights over time
                      {bandMode ? ` with the ±${bandPct}% corridor and snap-back at each rebalance.` : "."}
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <WeightChart
                      dates={computed.window.dates}
                      weights={computed.selected.weights}
                      tickers={tickers}
                      band={bandMode ? band : null}
                      targets={computed.tw}
                    />
                  </CardContent>
                </Card>

                <Card className="min-w-0">
                  <CardHeader>
                    <CardTitle>Metrics</CardTitle>
                    <CardDescription>
                      End value uses the chosen starting capital. Sharpe uses the risk-free rate above.
                      {taxOn ? " Selected strategy figures are post-tax." : ""}
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <MetricsTable
                      capital={capital}
                      rf={rf}
                      taxOn={taxOn}
                      rows={[
                        { name: "Selected", sim: computed.selected, dates: computed.window.dates },
                        { name: "Buy & Hold", sim: computed.bh, dates: computed.window.dates },
                        { name: "Daily rebalance", sim: computed.daily, dates: computed.window.dates },
                      ]}
                    />
                    <p className="mt-3 text-xs text-muted-foreground">
                      Transaction cost drag is the rupee cost paid on rebalance trades. Tax paid is FIFO STCG/LTCG
                      settled on those sells. Drift-band rules usually realize fewer short-term lots than daily or
                      monthly rebalancing.
                    </p>
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader className="flex flex-row items-center justify-between">
                    <div>
                      <CardTitle>Rebalance trade log</CardTitle>
                      <CardDescription>{computed.selected.events.length} events</CardDescription>
                    </div>
                    <div className="flex gap-2">
                      <Button variant="outline" onClick={() => setLogOpen((v) => !v)}>
                        {logOpen ? "Collapse" : "Expand"}
                      </Button>
                      <Button
                        variant="outline"
                        onClick={() =>
                          downloadCsv("rebalance-log.csv", [
                            [
                              "date",
                              "pre_weights",
                              "buys",
                              "sells",
                              "cost_paid",
                              "stcg",
                              "ltcg",
                              "tax_paid",
                              "portfolio_value",
                            ],
                            ...computed.selected.events.map((e) => [
                              e.date,
                              e.preWeights.map((w) => w.toFixed(4)).join("|"),
                              e.buys.map((b) => `${b.ticker}:${b.amount.toFixed(2)}`).join("|"),
                              e.sells.map((b) => `${b.ticker}:${b.amount.toFixed(2)}`).join("|"),
                              e.costPaid.toFixed(2),
                              e.stcg.toFixed(2),
                              e.ltcg.toFixed(2),
                              e.taxPaid.toFixed(2),
                              e.portfolioValue.toFixed(2),
                            ]),
                          ])
                        }
                      >
                        Export CSV
                      </Button>
                    </div>
                  </CardHeader>
                  {logOpen && (
                    <CardContent>
                      <Table>
                        <TableHeader>
                          <TableRow>
                            <TableHead>Date</TableHead>
                            <TableHead>Pre-trade weights</TableHead>
                            <TableHead>Buys / sells</TableHead>
                            <TableHead>Cost</TableHead>
                            {taxOn && <TableHead>STCG / LTCG / tax</TableHead>}
                          </TableRow>
                        </TableHeader>
                        <TableBody>
                          {computed.selected.events.map((e) => (
                            <TableRow key={e.date + e.portfolioValue}>
                              <TableCell>{e.date}</TableCell>
                              <TableCell className="text-xs">
                                {e.preWeights.map((w, i) => `${displayTicker(tickers[i])} ${(w * 100).toFixed(1)}%`).join(" · ")}
                              </TableCell>
                              <TableCell className="text-xs">
                                {e.sells.map((s) => `Sell ${displayTicker(s.ticker)} ${formatInr(s.amount)}`).join(" · ")}
                                {e.sells.length && e.buys.length ? " · " : ""}
                                {e.buys.map((s) => `Buy ${displayTicker(s.ticker)} ${formatInr(s.amount)}`).join(" · ")}
                              </TableCell>
                              <TableCell>{formatInr(e.costPaid)}</TableCell>
                              {taxOn && (
                                <TableCell className="text-xs">
                                  {formatInr(e.stcg)} / {formatInr(e.ltcg)} / {formatInr(e.taxPaid)}
                                </TableCell>
                              )}
                            </TableRow>
                          ))}
                        </TableBody>
                      </Table>
                    </CardContent>
                  )}
                </Card>
              </>
            )}
          </div>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>What to Trade Today</CardTitle>
            <CardDescription>
              Enter current holdings, keep the target weights and drift band, and get a hold or the exact rupee orders.
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-4 md:grid-cols-2">
            <div className="flex flex-col gap-3">
              <div className="flex gap-2">
                <Button variant={holdMode === "value" ? "default" : "outline"} onClick={() => setHoldMode("value")}>
                  ₹ value
                </Button>
                <Button variant={holdMode === "shares" ? "default" : "outline"} onClick={() => setHoldMode("shares")}>
                  Shares
                </Button>
              </div>
              {tickers.map((t) => (
                <div key={t} className="grid grid-cols-[1fr_140px] items-center gap-2">
                  <Label>{displayName(t)}</Label>
                  <Input
                    value={holdings[t] ?? ""}
                    onChange={(e) => setHoldings((h) => ({ ...h, [t]: e.target.value }))}
                  />
                </div>
              ))}
            </div>
            {today && (
              <div className="border border-border/70 p-4">
                <p className="text-sm">
                  Portfolio {formatInr(today.total)} · max drift {(today.maxDrift * 100).toFixed(1)}% vs ±{bandPct}%
                </p>
                <p className="mt-2 font-heading text-2xl uppercase">
                  {today.action === "hold" ? "Hold — inside the band" : "Rebalance — band breached"}
                </p>
                {today.action === "rebalance" && (
                  <ul className="mt-3 space-y-1 text-sm">
                    {today.orders
                      .filter((o) => o.side !== "hold")
                      .map((o) => (
                        <li key={o.ticker}>
                          {o.side === "buy" ? "Buy" : "Sell"} {displayName(o.ticker)} {formatInr(o.amount)}
                        </li>
                      ))}
                    <li className="text-muted-foreground">Estimated NSE cost {formatInr(today.estimatedCost)}</li>
                  </ul>
                )}
              </div>
            )}
          </CardContent>
        </Card>

        <p className="pb-8 text-xs leading-relaxed text-muted-foreground">
          Snapshot: 68 series from the bundled CSV (66 NSE stocks + GOLDBEES + Nifty 50). universe.json also lists
          VEDL.NS and TATAMOTORS.NS, which have no prices here. Default cost 0.25%/side stands in for STT, charges, and
          slippage. Default risk-free rate {RF_DEFAULT * 100}%. Cost default {COST_NSE_DEFAULT * 100}% .
        </p>
      </main>
    </div>
  )
}

function MetricsTable({
  rows,
  capital,
  rf,
  taxOn,
}: {
  rows: { name: string; sim: SimResult; dates: string[] }[]
  capital: number
  rf: number
  taxOn: boolean
}) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Strategy</TableHead>
          <TableHead>End value</TableHead>
          <TableHead>Multiple</TableHead>
          <TableHead>CAGR</TableHead>
          <TableHead>Vol</TableHead>
          <TableHead>Sharpe</TableHead>
          <TableHead>Max DD</TableHead>
          <TableHead>Rebalances</TableHead>
          <TableHead>Ann. turnover</TableHead>
          <TableHead>Cost drag</TableHead>
          {taxOn && <TableHead>Tax paid</TableHead>}
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((row) => {
          const m = calcMetrics(row.sim.equity, row.dates, row.sim.turnover, row.sim.rebalCount, rf)
          const end = (row.sim.equity[row.sim.equity.length - 1] ?? 1) * capital
          return (
            <TableRow key={row.name}>
              <TableCell>{row.name}</TableCell>
              <TableCell>{formatInr(end)}</TableCell>
              <TableCell>{m ? `${formatNum(end / capital)}×` : "—"}</TableCell>
              <TableCell>{m ? formatPct(m.cagr) : "—"}</TableCell>
              <TableCell>{m ? `${formatNum(m.vol)}%` : "—"}</TableCell>
              <TableCell>{m ? formatNum(m.sharpe) : "—"}</TableCell>
              <TableCell>{m ? formatPct(m.mdd) : "—"}</TableCell>
              <TableCell>{row.sim.rebalCount}</TableCell>
              <TableCell>{m ? `${formatNum(m.ann_turnover, 1)}%` : "—"}</TableCell>
              <TableCell>{formatInr(row.sim.costPaid)}</TableCell>
              {taxOn && <TableCell>{formatInr(row.sim.taxPaid)}</TableCell>}
            </TableRow>
          )
        })}
      </TableBody>
    </Table>
  )
}
