import { Badge } from "@/components/ui/badge"
import { Card, CardContent } from "@/components/ui/card"
import { formatMoney, formatRange } from "@/features/lens/format"
import type { CompareSide, Comparison, Step } from "@/features/lens/types"

function tokens(side: CompareSide): string {
  const usage = side.usage
  if (!usage || (usage.input_tokens == null && usage.output_tokens == null)) return "Tokens not returned"
  const input = usage.input_tokens ?? "—"
  const output = usage.output_tokens ?? "—"
  return `${input} in / ${output} out`
}

function Column({
  name,
  side,
  differIds,
}: {
  name: string
  side: CompareSide
  differIds: Set<string>
}) {
  const steps = side.review?.steps ?? []
  return (
    <Card>
      <CardContent className="flex flex-col gap-4 pt-6">
        <div className="flex flex-col gap-1">
          <p className="text-[0.625rem] font-semibold tracking-widest text-muted-foreground uppercase">{name}</p>
          <p className="font-heading text-3xl tracking-tight">{side.ok ? side.mode_label : "Did not run"}</p>
          {side.model ? <p className="text-sm text-muted-foreground">{side.model}</p> : null}
          <p className="text-sm text-muted-foreground">
            {side.latency_ms == null ? "Latency not recorded" : `${side.latency_ms} ms`} · {tokens(side)}
          </p>
          {side.mode_note ? <p className="text-sm leading-6">{side.mode_note}</p> : null}
        </div>
        {side.error ? <p className="text-sm leading-6">{side.error}</p> : null}
        {steps.map((step) => (
          <StepBlock key={step.id} step={step} differs={differIds.has(step.id)} />
        ))}
      </CardContent>
    </Card>
  )
}

function StepBlock({ step, differs }: { step: Step; differs: boolean }) {
  return (
    <article className="flex flex-col gap-2 border-t pt-3">
      <h4 className="flex flex-wrap items-center gap-2 font-heading text-xl">
        {step.n}. {step.title}
        {differs ? <Badge>Differs</Badge> : null}
      </h4>
      <p className="text-sm leading-6">{step.assessment}</p>
    </article>
  )
}

export function CompareView({ study }: { study: Comparison }) {
  const { fundamentals: fund, price, shared } = study
  const band = shared.intrinsic_value_range
  const differIds = new Set(study.differences.map((item) => item.id))
  const priceDiffers = differIds.has("price")
  const bothMissed = !study.anthropic.ok && !study.gemini.ok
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
          <Badge variant="secondary">Claude vs Gemini</Badge>
          <Badge variant="secondary">{study.origin === "cached-sample" ? "Cached sample" : "Live fetch"}</Badge>
        </div>
        <p className="max-w-3xl text-sm leading-6 text-muted-foreground">{study.origin_note}</p>
      </section>

      <section className="grid gap-4 md:grid-cols-3">
        <Card>
          <CardContent className="flex flex-col gap-2 pt-6">
            <p className="text-[0.625rem] font-semibold tracking-widest text-muted-foreground uppercase">
              Computed verdict
            </p>
            <p className="font-heading text-3xl tracking-tight">{shared.verdict ?? "Verdict withheld"}</p>
            <p className="text-sm leading-6">{shared.verdict_reason}</p>
            <p className="text-sm leading-6 text-muted-foreground">{study.verdict_comparison.note}</p>
            {priceDiffers ? (
              <p className="text-sm leading-6">
                The price step differs. That is the writing about the margin, not a second verdict.
              </p>
            ) : null}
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
            <p className="text-sm leading-6 text-muted-foreground">per share, same band on both sides</p>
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
            <p className="text-sm leading-6">{shared.margin_of_safety.framing}</p>
          </CardContent>
        </Card>
      </section>

      <Card>
        <CardContent className="flex flex-col gap-3 pt-6">
          <h3 className="font-heading text-2xl">Where the writing differs</h3>
          <p className="text-sm leading-6">{study.comparison_note}</p>
          {study.differences.length ? (
            <ul className="flex flex-col gap-1 text-sm leading-6">
              {study.differences.map((item) => (
                <li key={item.id}>{item.title}</li>
              ))}
            </ul>
          ) : null}
        </CardContent>
      </Card>

      <section className="grid gap-4 lg:grid-cols-2">
        <Column name="Claude" side={study.anthropic} differIds={differIds} />
        <Column name="Gemini" side={study.gemini} differIds={differIds} />
      </section>

      {bothMissed && shared.steps?.length ? (
        <section className="flex flex-col gap-4">
          <h3 className="font-heading text-3xl">Computed checklist</h3>
          <p className="max-w-3xl text-sm leading-6 text-muted-foreground">
            Neither model ran. These paragraphs were computed in the app. They are not a Claude or Gemini reply.
          </p>
          {shared.steps.map((step) => (
            <article key={step.id} className="flex flex-col gap-2 border-t pt-3">
              <h4 className="font-heading text-xl">
                {step.n}. {step.title}
              </h4>
              <p className="text-sm leading-6">{step.assessment}</p>
            </article>
          ))}
        </section>
      ) : null}

      <p className="text-sm leading-6 text-muted-foreground">{shared.disclaimer}</p>
    </div>
  )
}
