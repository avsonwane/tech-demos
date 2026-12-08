import { blockBar, levelLabel, overallPercent } from "@/features/tutor/reduce"
import type { Phase, SkillMap } from "@/features/tutor/types"

const PHASE_LABEL: Record<Phase, string> = {
  diagnostic: "Diagnostic",
  tutoring: "Teaching",
  review: "Spaced review",
  final_test: "Final test",
  complete: "Score",
}

export function SkillPanel({ map }: { map: SkillMap }) {
  const percent = overallPercent(map.skills)
  return (
    <aside className="flex flex-col gap-6 border border-border p-5 lg:sticky lg:top-6 lg:max-h-[calc(100svh-3rem)] lg:self-start lg:overflow-auto">
      <div>
        <p className="text-[0.625rem] font-semibold tracking-widest text-muted-foreground uppercase">Skill map</p>
        <h2 className="mt-2 font-heading text-2xl tracking-wide">{map.topic}</h2>
        <p className="mt-2 text-sm text-muted-foreground">
          {PHASE_LABEL[map.phase]} · {percent}% overall
        </p>
      </div>

      <div className={map.reviewDue ? "border border-foreground px-3 py-3" : "border border-border px-3 py-3"}>
        <p className="text-[0.625rem] font-semibold tracking-widest uppercase">Spaced review</p>
        <p className="mt-1 text-sm leading-relaxed">
          {map.reviewDue ? map.reviewNote || "This question revisits an earlier subskill." : "Not this turn."}
        </p>
      </div>

      {map.skills.length === 0 ? (
        <p className="text-sm leading-relaxed text-muted-foreground">
          Subskills show up here once the tutor names them, each scored from 0 to 5.
        </p>
      ) : (
        <ul className="flex flex-col gap-4">
          {map.skills.map((skill) => (
            <li key={skill.id}>
              <div className="flex items-baseline justify-between gap-3">
                <p className="text-sm">{skill.name}</p>
                <p className="text-xs text-muted-foreground">
                  {skill.score}/5 · {levelLabel(skill.score)}
                </p>
              </div>
              <p className="mt-1 font-mono text-sm tracking-tight" aria-hidden="true">
                {blockBar(skill.score)}
              </p>
              {skill.focus ? (
                <p className="mt-1 text-[0.625rem] font-semibold tracking-widest uppercase">Current focus</p>
              ) : null}
            </li>
          ))}
        </ul>
      )}

      {map.finalTest && (map.finalTest.score !== null || map.finalTest.summary) ? (
        <div className="border-t border-border pt-4">
          <p className="text-[0.625rem] font-semibold tracking-widest text-muted-foreground uppercase">Final test</p>
          {map.finalTest.score !== null ? (
            <p className="mt-2 font-heading text-4xl tracking-wide">{map.finalTest.score}</p>
          ) : (
            <p className="mt-2 text-sm">In progress</p>
          )}
          {map.finalTest.score !== null ? <p className="text-xs text-muted-foreground">out of 100</p> : null}
          {map.finalTest.summary ? <p className="mt-3 text-sm leading-relaxed">{map.finalTest.summary}</p> : null}
        </div>
      ) : null}
    </aside>
  )
}
