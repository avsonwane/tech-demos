import { useEffect, useState } from "react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Separator } from "@/components/ui/separator"
import { Textarea } from "@/components/ui/textarea"
import { askPreset, askQuestion, fetchHealth, fetchOntology, fetchPresets, fetchSchema } from "./api"
import { formatCell, verdictWord } from "./format"
import type { AskResponse, Health, Lane, OntologyView, Preset, SchemaView } from "./types"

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

  useEffect(() => {
    let cancelled = false
    Promise.all([fetchHealth(), fetchSchema(), fetchPresets(), fetchOntology(), askPreset("revenue-by-region")])
      .then(([nextHealth, nextSchema, nextPresets, nextOntology, nextAnswer]) => {
        if (cancelled) return
        setHealth(nextHealth)
        setSchema(nextSchema)
        setPresets(nextPresets.presets)
        setOntology(nextOntology)
        setAnswer(nextAnswer)
        setDraft(nextAnswer.question)
      })
      .catch((reason: unknown) => {
        if (!cancelled) setError(reason instanceof Error ? reason.message : "The sidecar is not reachable.")
      })
    return () => {
      cancelled = true
    }
  }, [])

  async function runPreset(id: string) {
    const preset = presets.find((item) => item.id === id)
    setActiveId(id)
    if (preset) setDraft(preset.question)
    setBusy(true)
    setError(null)
    try {
      setAnswer(await askPreset(id))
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
      setAnswer(await askQuestion(question))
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
              The same question, two ways. One lane sees only the cryptic schema. The other consults the
              semantic graph Auto Ontology builds — terms, valid joins, reusable metrics, and synonyms — then
              both statements run on the sample database.
            </p>
          </div>
          {health ? (
            <div className="text-right">
              <Badge data-testid="mode-badge">{health.mode === "sample" ? "Sample mode" : "Live mode"}</Badge>
              <p className="mt-2 max-w-sm text-xs text-muted-foreground">{health.detail}</p>
            </div>
          ) : null}
        </div>
      </header>

      <main className="mx-auto flex max-w-6xl flex-col gap-8 px-6 py-6">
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
            <p className="text-xs text-muted-foreground">{health?.calendar_note}</p>
            <Button type="button" size="sm" disabled={busy || !draft.trim()} onClick={runDraft}>
              {busy ? "Running" : "Ask"}
            </Button>
          </div>
          {schema ? (
            <p className="text-xs text-muted-foreground">
              Tables {schema.tables.join(", ")}. Columns include amt_x, flg_st, flg_act, ship_reg.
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

        <section className="grid gap-4 lg:grid-cols-2" data-testid="comparison">
          <LaneCard title="Raw schema" lane={answer?.raw ?? null} testId="lane-raw" />
          <LaneCard title="Auto Ontology" lane={answer?.ontology ?? null} testId="lane-ontology" />
        </section>

        {ontology ? <OntologyPanel view={ontology} /> : null}
      </main>
    </div>
  )
}

function LaneCard({ title, lane, testId }: { title: string; lane: Lane | null; testId: string }) {
  return (
    <Card size="sm" data-testid={testId}>
      <CardHeader>
        <div className="flex items-start justify-between gap-3">
          <CardTitle>{title}</CardTitle>
          {lane ? <Verdict marker={lane.marker} /> : null}
        </div>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {lane ? (
          <>
            <p className="text-xs text-muted-foreground">{lane.note}</p>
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
          <p className="text-sm text-muted-foreground">Loading the recorded comparison.</p>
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
