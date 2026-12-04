export type Marker = "correct" | "incorrect" | "ungraded"

export type Lane = {
  sql: string
  steps: string[]
  columns: string[]
  rows: (string | number | null)[][]
  error: string | null
  correct: boolean | null
  marker: Marker
  note: string
  provider?: string
  model?: string
  latency_ms?: number | null
  input_tokens?: number | null
  output_tokens?: number | null
}

export type ProviderAnswer = {
  provider: string
  model: string
  raw: Lane
  ontology: Lane
}

export type AskResponse = {
  mode: "sample" | "live"
  preset_id: string | null
  question: string
  calendar_note: string
  raw: Lane
  ontology: Lane
  compare?: boolean
  provider?: string
  model?: string
  providers?: {
    anthropic?: ProviderAnswer
    gemini?: ProviderAnswer
  }
}

export type SkippedTable = {
  table: string
  reason: string
}

export type BuildStatus = {
  state: "idle" | "running" | "done" | "error"
  stage: string
  stages: string[]
  error: string | null
  omit_sample_values: boolean
  skipped?: SkippedTable[]
}

export type Health = {
  mode: "sample" | "live"
  library: string
  as_of: string
  last_quarter: string
  calendar_note: string
  detail: string
  engine?: "sqlite" | "postgres"
  graded?: boolean
  models?: "none" | "mock" | "live" | "missing-keys"
  omit_sample_values?: boolean
  privacy?: string | null
  build?: BuildStatus
  chat_provider?: string
  chat_model?: string
  gemini_chat_model?: string
}

export type Preset = {
  id: string
  question: string
}

export type OntologyTerm = {
  name: string
  table: string
  description: string
  synonyms: string[]
  columns: { column: string; label: string }[]
}

export type OntologyJoin = {
  from_table: string
  from_column: string
  to_table: string
  to_column: string
  note: string
  valid_for: string
}

export type OntologyMetric = {
  name: string
  term: string
  purpose: string
  synonyms: string[]
  sql: string
}

export type OntologyView = {
  source: "recorded" | "compiled" | "pending"
  detail: string
  library: string
  joins_from: string
  terms: OntologyTerm[]
  joins: OntologyJoin[]
  metrics: OntologyMetric[]
  synonyms: { term: string; aliases: string[] }[]
}

export type SchemaView = {
  ddl: string
  tables: string[]
  as_of: string
  engine?: "sqlite" | "postgres"
}
