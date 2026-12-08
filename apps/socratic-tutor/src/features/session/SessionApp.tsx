import { useEffect, useRef, useState } from "react"

import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { emptyMap } from "@/features/tutor/reduce"
import { SAMPLE_OPENING, SAMPLE_TOPIC } from "@/features/tutor/sample"
import type { SkillMap } from "@/features/tutor/types"
import { fetchHealth, postTurn, type Health } from "@/features/session/api"
import { SkillPanel } from "@/features/session/SkillPanel"

const PRESETS = [
  { title: "Options greeks", detail: "Delta, gamma, theta, vega, and rho." },
  { title: "Bayesian probability", detail: "Priors, likelihood, and how a belief moves." },
  { title: "SQL joins", detail: "Inner, left, and the rows that disappear." },
]

type Bubble = { role: "user" | "assistant"; content: string }

export function SessionApp() {
  const [health, setHealth] = useState<Health | null>(null)
  const [healthError, setHealthError] = useState<string | null>(null)
  const [topic, setTopic] = useState(PRESETS[0]?.title ?? "")
  const [screen, setScreen] = useState<"pick" | "lesson">("pick")
  const [sample, setSample] = useState(false)
  const [messages, setMessages] = useState<Bubble[]>([])
  const [map, setMap] = useState<SkillMap>(() => emptyMap(PRESETS[0]?.title ?? ""))
  const [draft, setDraft] = useState("")
  const [busy, setBusy] = useState(false)
  const busyRef = useRef(false)
  const [error, setError] = useState<string | null>(null)
  const [warning, setWarning] = useState<string | null>(null)
  const [modeLabel, setModeLabel] = useState("Sample")
  const [sampleDone, setSampleDone] = useState(false)
  const threadEnd = useRef<HTMLDivElement>(null)

  useEffect(() => {
    fetchHealth()
      .then(setHealth)
      .catch((reason: unknown) => {
        setHealthError(reason instanceof Error ? reason.message : "The tutor service is not reachable.")
      })
  }, [])

  useEffect(() => {
    threadEnd.current?.scrollIntoView({ block: "end" })
  }, [messages, busy])

  async function send(text: string, base: Bubble[], current: SkillMap, useSample: boolean, lessonTopic: string) {
    const trimmed = text.trim()
    if (!trimmed || busyRef.current) return
    busyRef.current = true
    setBusy(true)
    setError(null)
    try {
      const response = await postTurn({
        topic: lessonTopic,
        sample: useSample,
        history: base,
        map: current,
        message: trimmed,
      })
      setMessages([...base, { role: "user", content: trimmed }, { role: "assistant", content: response.message }])
      setMap(response.map)
      setModeLabel(response.modeLabel)
      setWarning(response.warning)
      setSampleDone(response.sampleDone)
      setDraft(useSample ? (response.sampleReply ?? "") : "")
    } catch (reason) {
      setDraft(trimmed)
      setError(reason instanceof Error ? reason.message : "The tutor could not answer.")
    } finally {
      busyRef.current = false
      setBusy(false)
    }
  }

  function begin(useSample: boolean) {
    const lessonTopic = useSample ? SAMPLE_TOPIC : topic.trim()
    if (!lessonTopic) {
      setError("Type a topic, or pick one.")
      return
    }
    const opening = useSample
      ? SAMPLE_OPENING
      : `Teach me ${lessonTopic}. I want a proper lesson, not a quick answer.`
    const nextMap = emptyMap(lessonTopic)
    setSample(useSample)
    setScreen("lesson")
    setMessages([])
    setMap(nextMap)
    setError(null)
    setWarning(null)
    setSampleDone(false)
    setModeLabel(useSample ? "Sample" : (health?.model ?? "Lesson"))
    setDraft("")
    void send(opening, [], nextMap, useSample, lessonTopic)
  }

  function reset() {
    setScreen("pick")
    setMessages([])
    setDraft("")
    setError(null)
    setWarning(null)
    setBusy(false)
    setSampleDone(false)
  }

  return (
    <div className="mx-auto flex min-h-svh w-full max-w-6xl flex-col px-4 py-8 sm:px-6">
      <header className="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-6">
        <div>
          <p className="text-[0.625rem] font-semibold tracking-widest text-muted-foreground uppercase">Jane Street skill</p>
          <h1 className="mt-2 font-heading text-4xl tracking-wide">Socratic Tutor</h1>
          <p className="mt-2 max-w-xl text-sm leading-relaxed text-muted-foreground">
            One question at a time. The skill text is vendored unchanged and used as the system prompt.
          </p>
        </div>
        <p className="text-[0.625rem] font-semibold tracking-widest uppercase">{screen === "lesson" ? modeLabel : "Local"}</p>
      </header>

      {screen === "pick" ? (
        <main className="grid flex-1 gap-8 py-8 lg:grid-cols-[minmax(0,1fr)_18rem]">
          <section className="flex flex-col gap-6">
            <div>
              <h2 className="font-heading text-2xl tracking-wide">Pick a topic</h2>
              <p className="mt-2 max-w-xl text-sm leading-relaxed text-muted-foreground">
                A live lesson needs a key in <span className="font-mono">.env</span>. The recorded options-greeks session does not.
              </p>
            </div>
            <div className="grid gap-3 sm:grid-cols-3">
              {PRESETS.map((preset) => {
                const selected = topic === preset.title
                return (
                  <button
                    key={preset.title}
                    type="button"
                    onClick={() => setTopic(preset.title)}
                    className={
                      selected
                        ? "border border-foreground px-4 py-4 text-left"
                        : "border border-border px-4 py-4 text-left hover:border-foreground"
                    }
                  >
                    <span className="block text-sm">{preset.title}</span>
                    <span className="mt-1 block text-xs leading-relaxed text-muted-foreground">{preset.detail}</span>
                  </button>
                )
              })}
            </div>
            <label className="flex flex-col gap-2 text-sm">
              <span className="text-[0.625rem] font-semibold tracking-widest uppercase">Or type one</span>
              <Input value={topic} onChange={(event) => setTopic(event.target.value)} maxLength={120} />
            </label>
            {error ? <p className="text-sm text-destructive">{error}</p> : null}
            {healthError ? <p className="text-sm text-destructive">{healthError}</p> : null}
            {health && !health.configured ? (
              <p className="text-sm leading-relaxed text-muted-foreground">
                No API key is set. The sample still runs. A live lesson needs {health.provider === "gemini" ? "GEMINI_API_KEY" : "ANTHROPIC_API_KEY"}.
              </p>
            ) : null}
            {health?.configured ? (
              <p className="text-sm text-muted-foreground">
                Live lessons use {health.provider} · {health.model}.
              </p>
            ) : null}
            <div className="flex flex-wrap gap-3">
              <Button type="button" onClick={() => begin(true)}>
                Play sample
              </Button>
              <Button type="button" variant="outline" onClick={() => begin(false)} disabled={health?.configured === false}>
                Start lesson
              </Button>
            </div>
          </section>
          <aside className="border border-border p-5 text-sm leading-relaxed">
            <p className="text-[0.625rem] font-semibold tracking-widest text-muted-foreground uppercase">How a lesson runs</p>
            <ol className="mt-4 flex list-decimal flex-col gap-3 pl-4">
              <li>A few diagnostic questions, one at a time.</li>
              <li>A skill map. Each subskill sits from 0 (unaware) to 5 (can teach it).</li>
              <li>Teaching, then a spaced-review check on something earlier.</li>
              <li>A final test and a score.</li>
            </ol>
          </aside>
        </main>
      ) : (
        <main className="grid flex-1 gap-6 py-8 lg:grid-cols-[minmax(0,1fr)_20rem]">
          <section className="flex min-w-0 flex-col gap-4">
            {sample ? (
              <p className="border border-foreground px-3 py-3 text-sm leading-relaxed">
                Sample. This is a recorded options-greeks lesson. No model is called. The next box is the recorded answer. The tutor follows the recording and does not grade edits.
              </p>
            ) : null}
            <div className="flex flex-col border border-border">
              {messages.map((message, index) => (
                <article key={`${message.role}-${index}`} className="border-b border-border px-4 py-4 last:border-b-0">
                  <p className="text-[0.625rem] font-semibold tracking-widest text-muted-foreground uppercase">
                    {message.role === "user" ? "You" : "Tutor"}
                  </p>
                  <p className="mt-2 text-sm leading-relaxed whitespace-pre-wrap">{message.content}</p>
                </article>
              ))}
              {busy ? <p className="px-4 py-4 text-sm text-muted-foreground">The tutor is writing.</p> : null}
              <div ref={threadEnd} />
            </div>
            {warning ? (
              <p className="text-sm leading-relaxed text-muted-foreground">
                The skill map on that reply could not be read, so the panel is unchanged.
              </p>
            ) : null}
            {error ? <p className="text-sm text-destructive">{error}</p> : null}
            <form
              className="flex flex-col gap-3"
              onSubmit={(event) => {
                event.preventDefault()
                void send(draft, messages, map, sample, map.topic)
              }}
            >
              <label className="flex flex-col gap-2 text-sm">
                <span className="text-[0.625rem] font-semibold tracking-widest uppercase">
                  {sample ? "Recorded answer" : "Your answer"}
                </span>
                <Textarea
                  value={draft}
                  onChange={(event) => setDraft(event.target.value)}
                  rows={4}
                  disabled={busy || sampleDone}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" && !event.shiftKey) {
                      event.preventDefault()
                      void send(draft, messages, map, sample, map.topic)
                    }
                  }}
                />
              </label>
              <div className="flex flex-wrap gap-3">
                <Button type="submit" disabled={busy || sampleDone || !draft.trim()}>
                  Send
                </Button>
                <Button type="button" variant="outline" onClick={reset}>
                  New topic
                </Button>
              </div>
            </form>
          </section>
          <SkillPanel map={map} />
        </main>
      )}
    </div>
  )
}
