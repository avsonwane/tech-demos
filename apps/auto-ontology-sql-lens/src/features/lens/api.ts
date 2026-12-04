import type { AskResponse, BuildStatus, Health, OntologyView, Preset, SchemaView } from "./types"

async function readJson<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const text = await response.text()
    throw new Error(text || `Request failed (${response.status})`)
  }
  return response.json() as Promise<T>
}

export function fetchHealth(): Promise<Health> {
  return fetch("/api/health").then((response) => readJson<Health>(response))
}

export function fetchSchema(): Promise<SchemaView> {
  return fetch("/api/schema").then((response) => readJson<SchemaView>(response))
}

export function fetchPresets(): Promise<{ presets: Preset[]; calendar_note: string }> {
  return fetch("/api/presets").then((response) => readJson(response))
}

export function fetchOntology(): Promise<OntologyView> {
  return fetch("/api/ontology").then((response) => readJson<OntologyView>(response))
}

export function askPreset(presetId: string, compare = false): Promise<AskResponse> {
  return fetch("/api/ask", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ preset_id: presetId, compare }),
  }).then((response) => readJson<AskResponse>(response))
}

export function askQuestion(question: string, compare = false): Promise<AskResponse> {
  return fetch("/api/ask", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ question, compare }),
  }).then((response) => readJson<AskResponse>(response))
}

export function fetchBuild(): Promise<BuildStatus> {
  return fetch("/api/ontology/build").then((response) => readJson<BuildStatus>(response))
}

export function resetOntology(): Promise<BuildStatus> {
  return fetch("/api/ontology/reset", { method: "POST" }).then((response) => readJson<BuildStatus>(response))
}

export function startBuild(omitSampleValues: boolean): Promise<BuildStatus> {
  return fetch("/api/ontology/build", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ omit_sample_values: omitSampleValues }),
  }).then((response) => readJson<BuildStatus>(response))
}

export function savePrivacy(omitSampleValues: boolean): Promise<{ omit_sample_values: boolean }> {
  return fetch("/api/privacy", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ omit_sample_values: omitSampleValues }),
  }).then((response) => readJson(response))
}
