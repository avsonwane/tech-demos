import { useEffect, useMemo, useState } from "react"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Separator } from "@/components/ui/separator"
import { Textarea } from "@/components/ui/textarea"
import { pairBudget } from "@/lib/budget"
import { DEFAULT_PRICES, estimateCost, type PriceTable } from "@/lib/cost"
import { applyUnifiedDiffs, type DiffSkip } from "@/lib/diff-apply"
import { readHarnessFlags } from "@/lib/flags"
import { PRESETS, type Preset } from "@/lib/presets"
import {
  SAMPLE_COMPARISON,
  SAMPLE_FINDINGS,
  SAMPLE_LABEL,
  SAMPLE_REVISED,
  type RecordedRun,
} from "@/lib/sample"
import type { AnthropicError, Finding } from "@/lib/structured"

type TaggedFinding = Finding & { audit?: "harness" | "prompt" }

type Side = RecordedRun & { error?: AnthropicError }

type Comparison = { original: Side; revised: Side; source: "sample" | "live" }

const fieldClass = "min-h-64 font-mono text-xs leading-5 [field-sizing:fixed]"

export function AuditApp() {
  const [presetId, setPresetId] = useState(PRESETS[0]?.id ?? "support")
  const [systemPrompt, setSystemPrompt] = useState(PRESETS[0]?.systemPrompt ?? "")
  const [harness, setHarness] = useState(PRESETS[0]?.harness ?? "")
  const [findings, setFindings] = useState<TaggedFinding[]>([])
  const [summary, setSummary] = useState("")
  const [auditSource, setAuditSource] = useState<"sample" | "live" | null>(null)
  const [revisedPrompt, setRevisedPrompt] = useState<string | null>(null)
  const [revisedHarness, setRevisedHarness] = useState<string | null>(null)
  const [skipped, setSkipped] = useState<DiffSkip[]>([])
  const [comparison, setComparison] = useState<Comparison | null>(null)
  const [error, setError] = useState<AnthropicError | null>(null)
  const [busy, setBusy] = useState<"audit" | "compare" | null>(null)
  const [hasKey, setHasKey] = useState(false)
  const [model, setModel] = useState("claude-sonnet-4-5")
  const [prices, setPrices] = useState({
    inputPerMillion: String(DEFAULT_PRICES.inputPerMillion),
    outputPerMillion: String(DEFAULT_PRICES.outputPerMillion),
    cacheWritePerMillion: String(DEFAULT_PRICES.cacheWritePerMillion),
    cacheReadPerMillion: String(DEFAULT_PRICES.cacheReadPerMillion),
  })

  useEffect(() => {
    void fetch("/api/health")
      .then((response) => response.json())
      .then((body: { hasKey?: boolean; model?: string }) => {
        setHasKey(Boolean(body.hasKey))
        if (body.model) setModel(body.model)
      })
      .catch(() => setHasKey(false))
  }, [])

  const priceTable = useMemo(() => parsePrices(prices), [prices])
  const originalFlags = useMemo(() => readHarnessFlags(harness), [harness])
  const revisedFlags = useMemo(
    () => (revisedHarness === null ? null : readHarnessFlags(revisedHarness)),
    [revisedHarness],
  )
  const budget = revisedFlags ? pairBudget(originalFlags, revisedFlags) : null
  const mentionsAny = /toolChoice|tool_choice/.test(harness) && /any/.test(harness)

  function loadPreset(preset: Preset) {
    setPresetId(preset.id)
    setSystemPrompt(preset.systemPrompt)
    setHarness(preset.harness)
    setFindings([])
    setSummary("")
    setAuditSource(null)
    setRevisedPrompt(null)
    setRevisedHarness(null)
    setSkipped([])
    setComparison(null)
    setError(null)
  }

  function loadSample() {
    const preset = PRESETS[0]
    if (!preset) return
    setPresetId(preset.id)
    setSystemPrompt(preset.systemPrompt)
    setHarness(preset.harness)
    setFindings(SAMPLE_FINDINGS.map((finding) => ({ ...finding, audit: finding.name === "Redundant review steps" ? "harness" : "prompt" })))
    setSummary("Recorded findings for the support-desk preset. The refund policy stays. The rituals, the reviewer, the boosters, and the brainstorm tag come out.")
    setAuditSource("sample")
    setRevisedPrompt(SAMPLE_REVISED.prompt)
    setRevisedHarness(SAMPLE_REVISED.harness)
    setSkipped([])
    setComparison({ original: SAMPLE_COMPARISON.original, revised: SAMPLE_COMPARISON.revised, source: "sample" })
    setError(null)
  }

  function applyDiffs(list: TaggedFinding[]) {
    const applied = applyUnifiedDiffs(
      systemPrompt,
      harness,
      list.map((finding) => finding.diff),
    )
    setRevisedPrompt(applied.prompt)
    setRevisedHarness(applied.harness)
    setSkipped(applied.skipped)
    if (auditSource !== "sample") setComparison(null)
  }

  async function runAudit() {
    setBusy("audit")
    setError(null)
    try {
      const response = await fetch("/api/audit", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ systemPrompt, harness }),
      })
      const body = (await response.json()) as {
        ok?: boolean
        findings?: TaggedFinding[]
        summary?: string
        error?: AnthropicError
      }
      if (body.findings) setFindings(body.findings)
      if (typeof body.summary === "string") setSummary(body.summary)
      setAuditSource(body.ok ? "live" : null)
      setRevisedPrompt(null)
      setRevisedHarness(null)
      setComparison(null)
      setSkipped([])
      setError(body.error ?? null)
    } catch (caught) {
      setError({ type: "connection_error", message: caught instanceof Error ? caught.message : "The audit request failed." })
    } finally {
      setBusy(null)
    }
  }

  async function runCompare() {
    if (revisedPrompt === null || revisedHarness === null) return
    setBusy("compare")
    setError(null)
    try {
      const response = await fetch("/api/compare", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ systemPrompt, harness, revisedPrompt, revisedHarness }),
      })
      const body = (await response.json()) as {
        ok?: boolean
        original?: Side
        revised?: Side
        error?: AnthropicError
      }
      if (body.ok && body.original && body.revised) {
        setComparison({ original: body.original, revised: body.revised, source: "live" })
        setError(body.original.error ?? body.revised.error ?? null)
      } else {
        setError(body.error ?? { type: "api_error", message: "The comparison did not return a run." })
      }
    } catch (caught) {
      setError({ type: "connection_error", message: caught instanceof Error ? caught.message : "The comparison request failed." })
    } finally {
      setBusy(null)
    }
  }

  return (
    <main className="mx-auto flex max-w-5xl flex-col gap-10 px-6 py-12">
      <header className="flex flex-col gap-4">
        <p className="text-xs font-semibold tracking-widest text-muted-foreground uppercase">Claude API</p>
        <h1 className="font-heading text-4xl font-semibold tracking-tight">Harness audit lens</h1>
        <p className="max-w-3xl text-base leading-relaxed text-muted-foreground">
          Paste an agent system prompt and its harness. The page runs Anthropic’s harness-audit and prompt-audit guides, lists the anti-patterns with a diff, and compares a two-ticket support desk before and after.
        </p>
        <p className="text-sm leading-relaxed">
          <a className="underline underline-offset-4" href="https://claude.dev/blog/unhobbling-agent-harnesses/">
            Unhobbling agent harnesses
          </a>
          {" · "}
          <a className="underline underline-offset-4" href="https://github.com/anthropics/skills/tree/c82f95bc9d46711013adb11f692bcd915f559ce0/skills/claude-api">
            claude-api skill
          </a>
          {" · "}
          <a className="underline underline-offset-4" href="https://x.com/ClaudeDevs/status/2130377920824877172">
            Bookmark
          </a>
        </p>
        <p className="text-sm text-muted-foreground">
          Model {model}. {hasKey ? "API key is set." : "No API key. Sample mode still runs."} The key stays on the server.
        </p>
      </header>

      <section className="flex flex-col gap-4">
        <div className="flex flex-wrap gap-2">
          {PRESETS.map((preset) => (
            <Button
              key={preset.id}
              type="button"
              variant={preset.id === presetId ? "default" : "outline"}
              onClick={() => loadPreset(preset)}
            >
              {preset.label}
            </Button>
          ))}
        </div>
        <p className="text-sm text-muted-foreground">{PRESETS.find((preset) => preset.id === presetId)?.blurb}</p>
        <div className="grid gap-6 md:grid-cols-2">
          <div className="flex flex-col gap-2">
            <Label htmlFor="system-prompt">System prompt</Label>
            <Textarea
              id="system-prompt"
              data-testid="system-prompt"
              className={fieldClass}
              value={systemPrompt}
              onChange={(event) => setSystemPrompt(event.target.value)}
            />
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="harness-config">Harness config</Label>
            <Textarea
              id="harness-config"
              data-testid="harness-config"
              className={fieldClass}
              value={harness}
              onChange={(event) => setHarness(event.target.value)}
              placeholder="JSON, YAML, or plain text"
            />
          </div>
        </div>
        {mentionsAny ? (
          <p className="text-sm">
            This config mentions tool_choice any. Live calls from this app send tool_choice auto, which is what current Sonnet accepts.
          </p>
        ) : null}
        <div className="flex flex-wrap gap-2">
          <Button type="button" data-testid="run-audit" disabled={busy !== null || !hasKey} onClick={() => void runAudit()}>
            {busy === "audit" ? "Auditing…" : "Run both audits"}
          </Button>
          <Button type="button" variant="outline" data-testid="load-sample" onClick={loadSample}>
            Load sample recording
          </Button>
        </div>
        <p className="text-sm text-muted-foreground">
          A live audit makes 2 model calls and sends both guides in full. The sample is a saved support-desk audit and comparison.
        </p>
      </section>

      {error ? (
        <Card data-testid="api-error" size="sm">
          <CardHeader>
            <CardTitle>Request failed</CardTitle>
            <CardDescription>
              {error.type}: {error.message}
            </CardDescription>
          </CardHeader>
        </Card>
      ) : null}

      {auditSource === "sample" ? (
        <p data-testid="sample-banner" className="border border-border px-4 py-3 text-sm">
          {SAMPLE_LABEL}
        </p>
      ) : null}

      {summary ? <p className="max-w-3xl text-sm leading-relaxed">{summary}</p> : null}

      {findings.length > 0 ? (
        <section className="flex flex-col gap-4">
          <div className="flex items-center justify-between gap-4">
            <h2 className="font-heading text-2xl font-semibold tracking-tight">Findings</h2>
            <Button type="button" data-testid="apply-all" onClick={() => applyDiffs(findings)}>
              Apply all
            </Button>
          </div>
          {[...findings]
            .map((finding, index) => ({ finding, index }))
            .sort((a, b) => severityRank(b.finding.severity) - severityRank(a.finding.severity))
            .map(({ finding, index }) => (
            <Card key={`${finding.name}-${index}`} data-testid="finding" size="sm">
              <CardHeader>
                <CardTitle className="flex flex-wrap items-center gap-3">
                  <span>{finding.name}</span>
                  <span className={severityClass(finding.severity)}>{finding.severity}</span>
                  {finding.audit ? <span className="text-xs font-semibold tracking-normal text-muted-foreground uppercase">{finding.audit}</span> : null}
                </CardTitle>
                <CardDescription>
                  {finding.location} · {finding.action}
                </CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-4">
                <blockquote className="border-l-2 border-border pl-4 text-sm leading-relaxed">“{finding.evidence}”</blockquote>
                <p className="text-sm leading-relaxed">{finding.why}</p>
                <DiffView diff={finding.diff} />
                <div>
                  <Button type="button" variant="outline" onClick={() => applyDiffs([finding])}>
                    Apply this diff
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
          {skipped.length > 0 ? (
            <p className="text-sm text-destructive">
              Skipped {skipped.map((item) => `diff ${item.index + 1} (${item.reason})`).join(", ")}.
            </p>
          ) : null}
        </section>
      ) : null}

      {revisedPrompt !== null && revisedHarness !== null ? (
        <section className="flex flex-col gap-4">
          <h2 className="font-heading text-2xl font-semibold tracking-tight">Revised</h2>
          <div className="grid gap-6 md:grid-cols-2">
            <div className="flex flex-col gap-2">
              <Label htmlFor="revised-prompt">Revised system prompt</Label>
              <Textarea id="revised-prompt" data-testid="revised-prompt" className={fieldClass} value={revisedPrompt} readOnly />
            </div>
            <div className="flex flex-col gap-2">
              <Label htmlFor="revised-harness">Revised harness</Label>
              <Textarea id="revised-harness" data-testid="revised-harness" className={fieldClass} value={revisedHarness} readOnly />
            </div>
          </div>
        </section>
      ) : null}

      <Separator />

      <section className="flex flex-col gap-4">
        <h2 className="font-heading text-2xl font-semibold tracking-tight">Before and after</h2>
        <p className="max-w-3xl text-sm leading-relaxed text-muted-foreground">
          Two tickets. Order 1042 is a cracked mug delivered 3 days ago: refund 2400 cents. Order 1043 is a change of mind at 80 days: decline. The loop stops at the call budget. Cost is an estimate from the token counts and the price table, not an invoice.
        </p>
        <p data-testid="expected-calls" className="text-sm">
          {budget
            ? `A live run stops after ${budget.original} model calls on the original and ${budget.revised} on the revised (${budget.total} total, cap ${budget.cap}).`
            : "Apply a diff to see the revised call budget."}
          {budget && !budget.ok ? " That is over the cap, so the live run stays off." : ""}
        </p>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <PriceField label="Input / MTok" value={prices.inputPerMillion} onChange={(value) => setPrices({ ...prices, inputPerMillion: value })} />
          <PriceField label="Output / MTok" value={prices.outputPerMillion} onChange={(value) => setPrices({ ...prices, outputPerMillion: value })} />
          <PriceField label="Cache write / MTok" value={prices.cacheWritePerMillion} onChange={(value) => setPrices({ ...prices, cacheWritePerMillion: value })} />
          <PriceField label="Cache read / MTok" value={prices.cacheReadPerMillion} onChange={(value) => setPrices({ ...prices, cacheReadPerMillion: value })} />
        </div>
        <p className="text-xs text-muted-foreground">
          Defaults are Claude Sonnet 4.5 standard global list prices, in USD per million tokens. Edit them. They are not read from your account.
        </p>
        {!priceTable ? <p className="text-sm text-destructive">Enter a number in each price.</p> : null}
        <Button
          type="button"
          data-testid="run-compare"
          disabled={busy !== null || !hasKey || !budget?.ok || revisedPrompt === null}
          onClick={() => void runCompare()}
        >
          {busy === "compare" ? "Running both desks…" : "Run live comparison"}
        </Button>
        {comparison ? (
          <div className="flex flex-col gap-3" data-testid="comparison">
            {comparison.source === "sample" ? (
              <p className="text-sm">
                {SAMPLE_LABEL} Call counts, tokens, and latency are from that recording. A live run stops at the budget above. Dollars follow the price table and the recorded token counts.
              </p>
            ) : (
              <p className="text-sm">Live comparison on {model}.</p>
            )}
            <div className="grid gap-4 md:grid-cols-2">
              <RunCard title="Original" run={comparison.original} prices={priceTable} />
              <RunCard title="Revised" run={comparison.revised} prices={priceTable} />
            </div>
          </div>
        ) : null}
      </section>
    </main>
  )
}

function PriceField({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) {
  const id = label.toLowerCase().replace(/[^a-z]+/g, "-")
  return (
    <div className="flex flex-col gap-2">
      <Label htmlFor={id}>{label}</Label>
      <Input id={id} inputMode="decimal" value={value} onChange={(event) => onChange(event.target.value)} />
    </div>
  )
}

function RunCard({ title, run, prices }: { title: string; run: Side; prices: PriceTable | null }) {
  const correct = run.tickets.filter((ticket) => ticket.correct).length
  const cost = prices ? estimateCost(run, prices) : null
  return (
    <Card size="sm">
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription>
          {correct} of {run.tickets.length} tickets correct{run.capped ? " · stopped at the call budget" : ""}
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-2 text-sm">
        <Metric label="Model calls" value={String(run.calls)} />
        <Metric label="Input tokens" value={String(run.inputTokens)} />
        <Metric label="Output tokens" value={String(run.outputTokens)} />
        {run.cacheWriteTokens || run.cacheReadTokens ? (
          <Metric label="Cache write / read" value={`${run.cacheWriteTokens} / ${run.cacheReadTokens}`} />
        ) : null}
        <Metric label="Latency" value={`${(run.latencyMs / 1000).toFixed(1)} s`} />
        <Metric label="Estimated cost" value={cost === null ? "—" : formatUsd(cost)} />
        <ul className="mt-2 flex flex-col gap-1">
          {run.tickets.map((ticket) => (
            <li key={ticket.id}>
              Order {ticket.orderId}: {ticket.got} {ticket.correct ? "(correct)" : "(incorrect)"}
            </li>
          ))}
        </ul>
        {run.error ? (
          <p>
            {run.error.type}: {run.error.message}
          </p>
        ) : null}
      </CardContent>
    </Card>
  )
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-4">
      <span className="text-muted-foreground">{label}</span>
      <span className="font-mono">{value}</span>
    </div>
  )
}

function DiffView({ diff }: { diff: string }) {
  if (!diff.trim()) return <p className="text-sm text-muted-foreground">No hunk. The audit flagged this and did not propose an edit.</p>
  return (
    <pre data-testid="diff" className="overflow-x-auto bg-muted p-4 font-mono text-xs leading-5">
      {diff.split("\n").map((line, index) => (
        <div key={index} className={lineClass(line)}>
          {line || " "}
        </div>
      ))}
    </pre>
  )
}

function severityClass(severity: Finding["severity"]): string {
  const tone = severity === "high" ? "text-destructive" : severity === "low" ? "text-muted-foreground" : "text-foreground"
  return `text-xs font-semibold tracking-normal uppercase ${tone}`
}

function severityRank(severity: Finding["severity"]): number {
  if (severity === "high") return 3
  if (severity === "medium") return 2
  return 1
}

function lineClass(line: string): string {
  if (line.startsWith("@@")) return "text-foreground"
  if (line.startsWith("+") && !line.startsWith("+++")) return "text-emerald-800 dark:text-emerald-300"
  if (line.startsWith("-") && !line.startsWith("---")) return "text-destructive"
  return "text-muted-foreground"
}

function parsePrices(input: {
  inputPerMillion: string
  outputPerMillion: string
  cacheWritePerMillion: string
  cacheReadPerMillion: string
}): PriceTable | null {
  const inputPerMillion = Number(input.inputPerMillion)
  const outputPerMillion = Number(input.outputPerMillion)
  const cacheWritePerMillion = Number(input.cacheWritePerMillion)
  const cacheReadPerMillion = Number(input.cacheReadPerMillion)
  if (![inputPerMillion, outputPerMillion, cacheWritePerMillion, cacheReadPerMillion].every(Number.isFinite)) return null
  return { inputPerMillion, outputPerMillion, cacheWritePerMillion, cacheReadPerMillion }
}

function formatUsd(value: number): string {
  return value.toLocaleString("en-US", { style: "currency", currency: "USD", minimumFractionDigits: 4, maximumFractionDigits: 4 })
}
