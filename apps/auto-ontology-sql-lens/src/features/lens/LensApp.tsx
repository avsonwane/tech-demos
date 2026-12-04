import { useEffect, useState } from "react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Separator } from "@/components/ui/separator"
import { Textarea } from "@/components/ui/textarea"
import {
  askPreset,
  askQuestion,
  fetchBuild,
  fetchHealth,
  fetchOntology,
  fetchPresets,
  fetchSchema,
  resetOntology,
  savePrivacy,
  startBuild,
} from "./api"
import { formatCell, verdictWord } from "./format"
import type { AskResponse, Health, Lane, OntologyView, Preset, ProviderAnswer, SchemaView } from "./types"

export function LensApp() {
  const [health, setHealth] = useState<Health | null>(null)
  const [schema, setSchema] = useState<SchemaView | null>(null)
  const [presets, setPresets] = useState<Preset[]>([])
  const [ontology, setOntology] = useState<OntologyView | null>(null)
  const [activeId, setActiveId] = useState("revenue-by-region")
  const [draft, setDraft] = useState("")
  const [answer, setAnswer] = useState<AskResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [showDdl, setShowDdl] = useState(false)
  const [omitSamples, setOmitSamples] = useState(false)
  const [compare, setCompare] = useState(false)

  useEffect(() => {
    let cancelled = false
    Promise.all([fetchHealth(), fetchSchema(), fetchPresets(), fetchOntology()])
      .then(async ([nextHealth, nextSchema, nextPresets, nextOntology]) => {
        if (cancelled) return
        setHealth(nextHealth)
        setSchema(nextSchema)
        setPresets(nextPresets.presets)
        setOntology(nextOntology)
        setOmitSamples(Boolean(nextHealth.omit_sample_values))
        if (nextHealth.mode === "sample") {
          const nextAnswer = await askPreset("revenue-by-region")
          if (cancelled) return
          setAnswer(nextAnswer)
          setDraft(nextAnswer.question)
        } else if (nextPresets.presets[0]) {
          setDraft(nextPresets.presets[0].question)
        }
      })
      .catch((reason: unknown) => {
        if (!cancelled) setError(reason instanceof Error ? reason.message : "The sidecar is not reachable.")
      })
    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    if (health?.build?.state !== "running") return
    const timer = window.setInterval(() => {
      fetchBuild()
        .then(async (next) => {
          setHealth((current) => (current ? { ...current, build: next } : current))
          if (next.state !== "running") {
            setOntology(await fetchOntology())
          }
        })
        .catch(() => undefined)
    }, 800)
    return () => window.clearInterval(timer)
  }, [health?.build?.state])

  async function resetStore() {
    const confirmed = window.confirm(
      "Delete the compiled catalog, terms, and vectors in the ontology store and migrate it again? The source database is not modified.",
    )
    if (!confirmed) return
    setBusy(true)
    setError(null)
    try {
      const next = await resetOntology()
      setHealth((current) => (current ? { ...current, build: next } : current))
      setOntology(await fetchOntology())
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "The store was not reset.")
    } finally {
      setBusy(false)
    }
  }

  async function buildOntology() {
    setBusy(true)
    setError(null)
    try {
      const next = await startBuild(omitSamples)
      setHealth((current) => (current ? { ...current, build: next, omit_sample_values: omitSamples } : current))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "The build did not start.")
    } finally {
      setBusy(false)
    }
  }

  async function runPreset(id: string) {
    const preset = presets.find((item) => item.id === id)
    setActiveId(id)
    if (preset) setDraft(preset.question)
    setBusy(true)
    setError(null)
    try {
      setAnswer(await askPreset(id, compare))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "The question failed.")
    } finally {
      setBusy(false)
    }
  }

  async function runDraft() {
    const question = draft.trim()
    if (!question) return
    setActiveId("")
    setBusy(true)
    setError(null)
    try {
      setAnswer(await askQuestion(question, compare))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "The question failed.")
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="border-b border-border">
        <div className="mx-auto flex max-w-6xl flex-col gap-4 px-6 py-6 sm:flex-row sm:items-end sm:justify-between">
          <div className="max-w-2xl">
            <p className="text-[0.625rem] font-semibold tracking-widest text-muted-foreground uppercase">
              NVIDIA Auto Ontology 1.3.0
            </p>
            <h1 className="font-heading text-4xl leading-tight">SQL Lens</h1>
            <p className="mt-2 text-sm text-muted-foreground">
              {health?.mode === "live"
                ? "One lane sees only the schema. The other consults the ontology you build from this database. A live database has no known answer, so these lanes are not marked correct or incorrect."
                : "The same question, two ways. One lane sees only the cryptic schema. The other consults the semantic graph — terms, valid joins, reusable metrics, and synonyms — then both statements run on the sample database."}
            </p>
          </div>
          {health ? (
            <div className="text-right">
              <Badge data-testid="mode-badge">
                {health.mode === "sample" ? "Sample mode" : health.models === "mock" ? "Live mode, mock models" : "Live mode"}
              </Badge>
              <p className="mt-2 max-w-sm text-xs text-muted-foreground">{health.detail}</p>
            </div>
          ) : null}
        </div>
      </header>

      <main className="mx-auto flex max-w-6xl flex-col gap-8 px-6 py-6">
        {health?.privacy ? (
          <p className="border border-border p-3 text-sm" data-testid="privacy-note">
            {health.privacy}
          </p>
        ) : null}
        {health?.mode === "live" ? (
          <section className="flex flex-col gap-3 border border-border p-4" data-testid="build-panel">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="font-heading text-xl">Build ontology</h2>
                <p className="mt-1 text-xs text-muted-foreground">
                  Runs Auto Ontology ingest and run_semantic_compilation against the read-only source.
                  Tables that already have a term are left as they are, so a partial build needs a reset
                  before it will compile those tables again.
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="normal-case tracking-normal"
                  data-testid="reset-ontology"
                  disabled={busy || health.build?.state === "running"}
                  onClick={() => void resetStore()}
                >
                  Reset ontology store
                </Button>
                <Button
                  type="button"
                  size="sm"
                  className="normal-case tracking-normal"
                  data-testid="build-ontology"
                  disabled={busy || health.build?.state === "running"}
                  onClick={() => void buildOntology()}
                >
                  {health.build?.state === "running" ? "Building" : "Build ontology"}
                </Button>
              </div>
            </div>
            <label className="flex items-start gap-2 text-sm">
              <input
                type="checkbox"
                className="mt-1"
                data-testid="skip-samples"
                checked={omitSamples}
                onChange={(event) => {
                  const next = event.target.checked
                  setOmitSamples(next)
                  void savePrivacy(next)
                }}
              />
              <span>
                Skip sample row values. Auto Ontology will not profile column values or probe them while
                inferring joins. Question results are still sent to the model.
              </span>
            </label>
            {health.build && health.build.stages.length ? (
              <ol className="list-decimal space-y-1 pl-4 text-sm" data-testid="build-progress">
                {health.build.stages.map((stage) => (
                  <li key={stage}>{stage}</li>
                ))}
              </ol>
            ) : null}
            {health.build?.skipped?.length ? (
              <div className="text-sm" data-testid="skipped-tables">
                <p>
                  {health.build.skipped.length}{" "}
                  {health.build.skipped.length === 1 ? "table" : "tables"} left out of sample
                  profiling, or skipped after a sample-free retry. The rest of the ontology still
                  builds.
                </p>
                <ul className="mt-2 max-h-48 space-y-1 overflow-auto pl-4">
                  {health.build.skipped.slice(0, 40).map((item) => (
                    <li key={`${item.table}-${item.reason}`}>
                      {item.table} — {item.reason}
                    </li>
                  ))}
                </ul>
                {health.build.skipped.length > 40 ? (
                  <p className="mt-1 text-xs text-muted-foreground">
                    {health.build.skipped.length - 40} more tables are in the build status.
                  </p>
                ) : null}
              </div>
            ) : null}
            {health.build?.error ? (
              <p className="text-sm whitespace-pre-wrap text-destructive" data-testid="build-error">
                {health.build.error}
              </p>
            ) : null}
          </section>
        ) : null}
        {error ? <p className="text-sm text-destructive">{error}</p> : null}

        <section className="flex flex-col gap-3">
          <div className="flex flex-wrap gap-2">
            {presets.map((preset) => (
              <Button
                key={preset.id}
                type="button"
                size="sm"
                variant={activeId === preset.id ? "default" : "outline"}
                className="normal-case tracking-normal"
                disabled={busy}
                onClick={() => runPreset(preset.id)}
              >
                {preset.question}
              </Button>
            ))}
          </div>
          <Textarea
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            rows={2}
            aria-label="Question"
          />
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-col gap-2">
              <p className="text-xs text-muted-foreground">{health?.calendar_note}</p>
              <label className="flex items-start gap-2 text-sm">
                <input
                  type="checkbox"
                  className="mt-1"
                  data-testid="compare-providers"
                  checked={compare}
                  onChange={(event) => setCompare(event.target.checked)}
                />
                <span>
                  Compare Claude and Gemini. The question runs on both, for the raw schema and for Auto
                  Ontology.
                  {health?.chat_provider ? (
                    <span className="mt-1 block text-xs text-muted-foreground">
                      Single-provider chat is {health.chat_provider === "gemini" ? "Gemini" : "Claude"}
                      {health.chat_model ? ` (${health.chat_model})` : ""}. Embeddings stay on
                      gemini-embedding-001.
                    </span>
                  ) : null}
                </span>
              </label>
            </div>
            <Button type="button" size="sm" data-testid="ask" disabled={busy || !draft.trim()} onClick={runDraft}>
              {busy ? "Running" : "Ask"}
            </Button>
          </div>
          {schema ? (
            <p className="text-xs text-muted-foreground">
              Tables {schema.tables.join(", ")}
              {schema.engine === "sqlite" ? ". Columns include amt_x, flg_st, flg_act, ship_reg." : "."}
              <button
                type="button"
                className="ml-2 underline underline-offset-2"
                onClick={() => setShowDdl((open) => !open)}
              >
                {showDdl ? "Hide schema" : "Show schema"}
              </button>
            </p>
          ) : null}
          {showDdl && schema ? (
            <pre className="overflow-x-auto border border-border p-3 font-mono text-xs leading-relaxed">{schema.ddl}</pre>
          ) : null}
        </section>

        {answer?.compare && answer.providers ? (
          <section className="grid gap-4 lg:grid-cols-2" data-testid="provider-compare">
            <ProviderColumn
              title="Claude"
              block={answer.providers.anthropic}
              testId="provider-anthropic"
              sample={health?.mode === "sample"}
            />
            <ProviderColumn
              title="Gemini"
              block={answer.providers.gemini}
              testId="provider-gemini"
              sample={health?.mode === "sample"}
            />
          </section>
        ) : (
          <section className="grid gap-4 lg:grid-cols-2" data-testid="comparison">
            <LaneCard
              title="Raw schema"
              lane={answer?.raw ?? null}
              testId="lane-raw"
              empty={health?.mode === "live" ? "Ask a question to run both lanes." : "Loading the recorded comparison."}
            />
            <LaneCard
              title="Auto Ontology"
              lane={answer?.ontology ?? null}
              testId="lane-ontology"
              empty={health?.mode === "live" ? "Ask a question to run both lanes." : "Loading the recorded comparison."}
            />
          </section>
        )}

        {ontology ? <OntologyPanel view={ontology} /> : null}
      </main>
    </div>
  )
}

function ProviderColumn({
  title,
  block,
  testId,
  sample,
}: {
  title: string
  block: ProviderAnswer | undefined
  testId: string
  sample: boolean
}) {
  return (
    <div className="flex flex-col gap-3" data-testid={testId}>
      <div>
        <h2 className="font-heading text-2xl">{title}</h2>
        <p className="text-xs text-muted-foreground">{block?.model ?? "—"}</p>
        {sample ? (
          <p className="mt-1 text-xs text-muted-foreground">
            Sample mode replays the recorded answer here. This column does not call the provider.
          </p>
        ) : null}
      </div>
      <LaneCard title="Raw schema" lane={block?.raw ?? null} testId={`${testId}-raw`} empty="No result." />
      <LaneCard title="Auto Ontology" lane={block?.ontology ?? null} testId={`${testId}-ontology`} empty="No result." />
    </div>
  )
}

function LaneMeta({ lane }: { lane: Lane }) {
  const tokens =
    lane.input_tokens != null || lane.output_tokens != null
      ? `${lane.input_tokens ?? "—"} in / ${lane.output_tokens ?? "—"} out`
      : "Tokens not reported"
  const latency = lane.latency_ms != null ? `${lane.latency_ms} ms` : "Latency unavailable"
  return (
    <p className="text-xs text-muted-foreground" data-testid="lane-meta">
      {latency} · {tokens}
    </p>
  )
}

function LaneCard({
  title,
  lane,
  testId,
  empty,
}: {
  title: string
  lane: Lane | null
  testId: string
  empty: string
}) {
  return (
    <Card size="sm" data-testid={testId}>
      <CardHeader>
        <div className="flex items-start justify-between gap-3">
          <CardTitle>{title}</CardTitle>
          {lane && lane.marker !== "ungraded" ? <Verdict marker={lane.marker} /> : null}
        </div>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {lane ? (
          <>
            <p className="text-xs text-muted-foreground">{lane.note}</p>
            <LaneMeta lane={lane} />
            {lane.error ? <p className="text-sm text-destructive">{lane.error}</p> : <ResultTable lane={lane} />}
            <div>
              <p className="text-[0.625rem] font-semibold tracking-widest text-muted-foreground uppercase">SQL</p>
              <pre className="mt-2 overflow-x-auto font-mono text-xs leading-relaxed whitespace-pre-wrap">
                {lane.sql || "—"}
              </pre>
            </div>
            <div>
              <p className="text-[0.625rem] font-semibold tracking-widest text-muted-foreground uppercase">Steps</p>
              {lane.steps.length ? (
                <ol className="mt-2 list-decimal space-y-1 pl-4 text-sm">
                  {lane.steps.map((step) => (
                    <li key={step}>{step}</li>
                  ))}
                </ol>
              ) : (
                <p className="mt-2 text-sm text-muted-foreground">—</p>
              )}
            </div>
          </>
        ) : (
          <p className="text-sm text-muted-foreground">
            {empty}
          </p>
        )}
      </CardContent>
    </Card>
  )
}

function Verdict({ marker }: { marker: Lane["marker"] }) {
  const className =
    marker === "correct" ? "text-emerald-800" : marker === "incorrect" ? "text-destructive" : "text-muted-foreground"
  return (
    <Badge variant={marker === "incorrect" ? "destructive" : "default"} className={className} data-testid="verdict">
      {verdictWord(marker)}
    </Badge>
  )
}

function ResultTable({ lane }: { lane: Lane }) {
  if (!lane.columns.length) return <p className="text-sm text-muted-foreground">No rows.</p>
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead>
          <tr className="border-b border-border text-[0.625rem] tracking-widest text-muted-foreground uppercase">
            {lane.columns.map((column) => (
              <th key={column} className="py-1 pr-4 font-semibold">
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {lane.rows.map((row, index) => (
            <tr key={index} className="border-b border-border/70">
              {row.map((cell, cellIndex) => (
                <td key={cellIndex} className="py-1.5 pr-4">
                  {formatCell(cell)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function OntologyPanel({ view }: { view: OntologyView }) {
  return (
    <section data-testid="ontology-view" className="flex flex-col gap-4">
      <div>
        <h2 className="font-heading text-2xl">Ontology</h2>
        <p className="mt-1 text-xs text-muted-foreground">
          {view.library}. {view.detail}
        </p>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card size="sm">
          <CardHeader>
            <CardTitle>Terms</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            {view.terms.length ? null : <p className="text-sm text-muted-foreground">No terms yet.</p>}
            {view.terms.map((term) => (
              <div key={term.name}>
                <p className="text-sm font-semibold">
                  {term.name}
                  {term.table ? <span className="ml-2 font-mono text-xs font-normal text-muted-foreground">{term.table}</span> : null}
                </p>
                <p className="mt-1 text-sm text-muted-foreground">{term.description}</p>
                {term.columns.length ? (
                  <p className="mt-1 font-mono text-xs text-muted-foreground">
                    {term.columns.map((column) => `${column.column} → ${column.label}`).join(" · ")}
                  </p>
                ) : null}
              </div>
            ))}
          </CardContent>
        </Card>
        <Card size="sm">
          <CardHeader>
            <CardTitle>Joins</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            {view.joins.length ? null : <p className="text-sm text-muted-foreground">No joins yet.</p>}
            {view.joins.map((join) => (
              <div key={`${join.from_table}.${join.from_column}`}>
                <p className="font-mono text-xs">
                  {join.from_table}.{join.from_column} → {join.to_table}.{join.to_column}
                </p>
                <p className="mt-1 text-sm text-muted-foreground">{join.note}</p>
                {join.valid_for ? (
                  <p className="text-[0.625rem] font-semibold tracking-widest text-muted-foreground uppercase">
                    {join.valid_for}
                  </p>
                ) : null}
              </div>
            ))}
          </CardContent>
        </Card>
        <Card size="sm">
          <CardHeader>
            <CardTitle>Metrics</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            {view.metrics.length ? null : <p className="text-sm text-muted-foreground">No metrics yet.</p>}
            {view.metrics.map((metric) => (
              <div key={metric.name}>
                <p className="text-sm font-semibold">{metric.name}</p>
                <p className="mt-1 text-sm text-muted-foreground">{metric.purpose}</p>
                <pre className="mt-1 font-mono text-xs whitespace-pre-wrap">{metric.sql}</pre>
              </div>
            ))}
          </CardContent>
        </Card>
        <Card size="sm">
          <CardHeader>
            <CardTitle>Synonyms</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-2">
            {view.synonyms.length ? null : <p className="text-sm text-muted-foreground">No synonyms yet.</p>}
            {view.synonyms.map((item) => (
              <p key={item.term} className="text-sm">
                <span className="font-semibold">{item.term}</span>
                <span className="text-muted-foreground"> {item.aliases.join(", ") || "—"}</span>
              </p>
            ))}
          </CardContent>
        </Card>
      </div>
      <Separator />
      <p className="text-xs text-muted-foreground">
        Joins come from {view.joins_from}. Source of terms and metrics: {view.source}.
      </p>
    </section>
  )
}
