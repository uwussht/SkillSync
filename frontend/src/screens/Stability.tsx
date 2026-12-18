/** Screen 8 - Stability: how lasting a skill is and where it belongs.
 *
 * The AI only splits a skill into a stable and a changing part. Every point,
 * the total and the recommendation come from the API, computed in code; the
 * methodist corrects the split and makes the final decision.
 */
import { useState } from "react";

import {
  api,
  type CatalogCourse,
  type CompanyRequest,
  type FutureNeed,
  type PlanAction,
  type Recommendation,
  type SkillRoutePlan,
  type SkillRoutePlans,
  type SkillType,
  type Stability,
} from "../api";
import { useI18n } from "../i18n";
import { Async, Badge, Card, ErrorBox, SampleTag, ScoreBar, useAsync, type Tone } from "../ui";

const SKILL_TYPES: SkillType[] = [
  "general",
  "mixed",
  "product_specific",
  "company_internal",
  "unclear",
];
const RECOMMENDATIONS: Recommendation[] = [
  "syllabus",
  "short_course",
  "company_training",
  "watch_list",
];
const FUTURE_NEEDS: FutureNeed[] = ["yes", "no", "not_sure"];

/** Every recommendation carries its own icon and words, never colour alone. */
const REC_TONE: Record<Recommendation, Tone> = {
  syllabus: "good",
  short_course: "brand",
  company_training: "warn",
  watch_list: "neutral",
};
const REC_ICON: Record<Recommendation, string> = {
  syllabus: "★",
  short_course: "◐",
  company_training: "⌂",
  watch_list: "👁",
};

function SplitEditor({
  row,
  onSaved,
  onError,
}: {
  row: Stability;
  onSaved: () => void;
  onError: (e: unknown) => void;
}) {
  const { t } = useI18n();
  const c = row.classification;
  const [stable, setStable] = useState(c?.stable_part ?? "");
  const [changing, setChanging] = useState(c?.changing_part ?? "");
  const [type, setType] = useState<SkillType>(c?.skill_type ?? "mixed");
  const [busy, setBusy] = useState(false);

  const save = () => {
    if (!row.skill) return;
    setBusy(true);
    api
      .post(`/stability/${row.skill.id}/classification`, {
        stable_part: stable,
        changing_part: changing.trim() === "" ? null : changing,
        skill_type: type,
        reason: c?.reason ?? null,
      })
      .then(onSaved)
      .catch(onError)
      .finally(() => setBusy(false));
  };

  return (
    <div className="mt-3 rounded-md border border-line bg-paper p-3">
      <div className="grid gap-2 md:grid-cols-3">
        <label className="block text-sm">
          <span className="label">{t("stability.stable_part")}</span>
          <input className="input mt-1 w-full" value={stable} onChange={(e) => setStable(e.target.value)} />
        </label>
        <label className="block text-sm">
          <span className="label">{t("stability.changing_part")}</span>
          <input className="input mt-1 w-full" value={changing} onChange={(e) => setChanging(e.target.value)} />
        </label>
        <label className="block text-sm">
          <span className="label">{t("stability.type")}</span>
          <select
            className="input mt-1 w-full"
            value={type}
            onChange={(e) => setType(e.target.value as SkillType)}
          >
            {SKILL_TYPES.map((x) => (
              <option key={x} value={x}>
                {t(`stability.${x}`)}
              </option>
            ))}
          </select>
        </label>
      </div>
      <button type="button" className="btn btn-primary mt-2" onClick={save} disabled={busy}>
        ✓ {t("stability.save_split")}
      </button>
    </div>
  );
}

function DecisionRow({
  row,
  onSaved,
  onError,
}: {
  row: Stability;
  onSaved: () => void;
  onError: (e: unknown) => void;
}) {
  const { t } = useI18n();
  const [choice, setChoice] = useState<Recommendation>(row.decision ?? row.recommendation);
  const [reason, setReason] = useState(row.override_reason ?? "");
  const [busy, setBusy] = useState(false);
  const needsReason = choice !== row.recommendation;

  const save = () => {
    if (!row.skill) return;
    setBusy(true);
    api
      .post(`/stability/${row.skill.id}/decision`, { decision: choice, reason: reason || null })
      .then(onSaved)
      .catch(onError)
      .finally(() => setBusy(false));
  };

  return (
    <div className="mt-3 border-t border-line pt-3">
      <p className="label">{t("stability.decision")}</p>
      <div className="mt-1 flex flex-wrap gap-1">
        {RECOMMENDATIONS.map((r) => (
          <button
            key={r}
            type="button"
            className={`btn ${choice === r ? "btn-primary" : ""}`}
            aria-pressed={choice === r}
            onClick={() => setChoice(r)}
          >
            {REC_ICON[r]} {t(`stability.${r}`)}
          </button>
        ))}
      </div>
      {needsReason && (
        <label className="mt-2 block text-sm">
          <span className="label">{t("stability.override_reason")} *</span>
          <input className="input mt-1 w-full" value={reason} onChange={(e) => setReason(e.target.value)} />
        </label>
      )}
      <button
        type="button"
        className="btn mt-2"
        onClick={save}
        disabled={busy || (needsReason && reason.trim() === "")}
      >
        ✓ {t("stability.decide")}
      </button>
      {row.decision && (
        <p className="mt-2 text-xs text-good">
          ✓ {t("stability.decided")}: {t(`stability.${row.decision}`)}
          {row.override_reason ? ` — ${row.override_reason}` : ""}
        </p>
      )}
    </div>
  );
}


/** Fill {name} placeholders in a translated string - t() does no interpolation. */
function fill(text: string, values: Record<string, string | number>) {
  return Object.entries(values).reduce(
    (out, [key, value]) => out.split(`{${key}}`).join(String(value)),
    text,
  );
}

function CourseRow({ course }: { course: CatalogCourse }) {
  const { t } = useI18n();
  return (
    <li className="rounded-lg border border-line bg-white p-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="font-semibold text-ink">{course.title}</p>
        <span className="text-xs tabular-nums text-ink-soft">{course.score}</span>
      </div>
      <p className="mt-1 text-xs text-ink-soft">
        {t("plan.provider")}: {course.provider || "—"}
        {course.level ? ` · ${course.level}` : ""}
        {course.duration ? ` · ${course.duration}` : ""}
        {course.track ? ` · ${course.track}` : ""}
      </p>
      {course.matched.length > 0 && (
        <p className="mt-1 text-xs">
          <span className="label">{t("plan.matched")}:</span> {course.matched.join(" · ")}
        </p>
      )}
      {course.missing.length > 0 && (
        <p className="mt-1 text-xs text-warn-dark">
          <span className="label">{t("plan.missing")}:</span>{" "}
          {course.missing
            .map((m) => (m.startsWith("level:") ? t("plan.level_mismatch") : m))
            .join(" · ")}
        </p>
      )}
      {course.url && (
        <a className="mt-1 inline-block text-xs underline" href={course.url}
           target="_blank" rel="noreferrer">
          {t("plan.open_course")} ↗
        </a>
      )}
    </li>
  );
}

/** The body of the panel: one shape per route, never two at once. */
function ActionBody({ action }: { action: PlanAction }) {
  const { t } = useI18n();

  if (action.kind === "study_plan") {
    return (
      <dl className="space-y-1 text-sm">
        {action.module && (
          <div>
            <dt className="label">{t("plan.module")}</dt>
            <dd>
              {action.module.code}. {action.module.title}
            </dd>
          </div>
        )}
        {action.topic_title && (
          <div>
            <dt className="label">{t("plan.topic")}</dt>
            <dd>{action.topic_title}</dd>
          </div>
        )}
        {action.hours && (
          <div>
            <dt className="label">{t("plan.hours")}</dt>
            <dd className="tabular-nums">
              {action.hours.total} ({t("plan.theory")} {action.hours.theory} ·{" "}
              {t("plan.practice")} {action.hours.practice})
            </dd>
          </div>
        )}
        {(action.outcomes ?? []).length > 0 && (
          <div>
            <dt className="label">{t("plan.outcome")}</dt>
            <dd>{(action.outcomes ?? [])[0]}</dd>
          </div>
        )}
        {action.proposal && (
          <div>
            <dt className="label">{t("plan.proposal")}</dt>
            <dd>
              {action.proposal.title}{" "}
              <Badge tone="neutral">
                {t(`changes.status_${action.proposal.status}`, action.proposal.status)}
              </Badge>
            </dd>
          </div>
        )}
      </dl>
    );
  }

  if (action.kind === "courses") {
    const courses = action.courses ?? [];
    return (
      <div className="text-sm">
        {action.catalog && (
          <p className="text-xs text-ink-soft">
            {fill(t("plan.catalog_source"), {
              file: action.catalog.source_file || "—",
              count: action.catalog.count,
            })}
          </p>
        )}
        {courses.length > 0 ? (
          <ul className="mt-2 flex flex-col gap-2">
            {courses.map((c) => (
              <CourseRow key={c.id} course={c} />
            ))}
          </ul>
        ) : (
          <p className="mt-2">
            {action.catalog?.count ? t("plan.no_courses") : t("plan.no_catalog")}
          </p>
        )}
        {action.build_new && (
          <p className="mt-2 text-sm">
            ✎ {t("plan.build_course_title")} —{" "}
            {fill(t("plan.build_course_hours"), { hours: action.build_new.hours })}
          </p>
        )}
      </div>
    );
  }

  if (action.kind === "company_training") {
    const companies = action.companies ?? [];
    return (
      <ul className="space-y-2 text-sm">
        {companies.map((c) => (
          <li key={`${c.name}-${c.date ?? ""}`} className="rounded-lg border border-line bg-white p-2">
            <p className="font-semibold">{c.name}</p>
            {c.date && <p className="text-xs text-ink-soft">{c.date}</p>}
            {c.quote && (
              <blockquote className="mt-1 border-l-2 border-brand pl-2 text-xs text-ink-soft">
                «{c.quote}»
              </blockquote>
            )}
          </li>
        ))}
      </ul>
    );
  }

  return (
    <div className="text-sm">
      <ul className="list-disc space-y-1 pl-5">
        {(action.missing ?? []).map((m) => (
          <li key={m.key}>{fill(t(m.key), { have: m.have, need: m.need })}</li>
        ))}
      </ul>
      {action.recheck_after && (
        <p className="mt-2 text-xs text-ink-soft">
          {t("plan.recheck_after")}: {action.recheck_after}
        </p>
      )}
    </div>
  );
}

/** "This skill is X, so it goes to Y, and here is Y." */
function PlanPanel({ plan }: { plan: SkillRoutePlan }) {
  const { t } = useI18n();
  const action = plan.action;
  return (
    <section className="mt-3 rounded-xl border border-brand/30 bg-brand-light/40 p-3">
      <div className="flex flex-wrap items-center gap-2">
        <p className="label">{t("plan.title")}</p>
        <Badge tone="neutral">{t(`stability.${plan.skill_type}`)}</Badge>
        <span aria-hidden="true">→</span>
        <Badge tone={REC_TONE[plan.route]}>
          {REC_ICON[plan.route]} {t(`stability.${plan.route}`)}
        </Badge>
        {plan.decided && <Badge tone="good">✓ {t("stability.decided")}</Badge>}
      </div>
      <p className="mt-2 text-sm font-semibold text-ink">{t(action.headline_key)}</p>
      <p className="mt-1 text-xs text-ink-soft">{t(plan.why_key)}</p>
      <div className="mt-2">
        <ActionBody action={action} />
      </div>
      <p className="mt-2 text-sm">→ {t(action.next_step_key)}</p>
    </section>
  );
}

function StabilityCard({
  row,
  plan,
  onChanged,
}: {
  row: Stability;
  plan: SkillRoutePlan | null;
  onChanged: () => void;
}) {
  const { t } = useI18n();
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const c = row.classification;

  const saved = () => {
    setEditing(false);
    onChanged();
  };

  return (
    <Card
      title={row.skill?.name ?? ""}
      action={
        <div className="flex flex-wrap items-center gap-1">
          {c?.needs_review && <Badge tone="warn">⚠ {t("stability.needs_review")}</Badge>}
          <Badge tone="neutral">{t(`stability.${row.signals.skill_type}`)}</Badge>
          <Badge tone={REC_TONE[row.recommendation]}>
            {REC_ICON[row.recommendation]} {t(`stability.${row.recommendation}`)}
          </Badge>
        </div>
      }
    >
      {error != null && <ErrorBox error={error} onRetry={() => setError(null)} />}

      <div className="grid gap-3 md:grid-cols-2">
        <div>
          <ScoreBar
            label={t("stability.score")}
            value={row.total}
            max={row.max_points.total}
            tone={row.total >= 70 ? "good" : row.total >= 40 ? "warn" : "neutral"}
            caption={`${row.total} / ${row.max_points.total}`}
          />
          <dl className="mt-2 space-y-1 text-sm">
            {(
              [
                ["demand", row.points.demand, row.max_points.demand,
                 `${t("stability.unique_employers")}: ${row.signals.unique_employers}`],
                ["persistence", row.points.persistence, row.max_points.persistence,
                 row.signals.enough_history
                   ? `${t("stability.distinct_months")}: ${row.signals.distinct_months}`
                   : `⚠ ${t("stability.not_enough_history")}`],
                ["future", row.points.future, row.max_points.future,
                 `${t("stability.future_companies")}: ${row.signals.future_companies}`],
                ["generality", row.points.generality, row.max_points.generality,
                 t(`stability.${row.signals.skill_type}`)],
              ] as const
            ).map(([key, value, max, caption]) => (
              <div key={key} className="flex items-baseline justify-between gap-2">
                <dt>
                  {t(`stability.${key}`)}{" "}
                  <span className="text-xs text-ink-soft">({caption})</span>
                </dt>
                <dd className="tabular-nums font-semibold">
                  {value} / {max}
                </dd>
              </div>
            ))}
          </dl>
        </div>

        <div className="text-sm">
          <p className="label">{t("stability.stable_part")}</p>
          <p>{c?.stable_part || "—"}</p>
          <p className="label mt-2">{t("stability.changing_part")}</p>
          <p>{c?.changing_part || "—"}</p>
          {(c?.reason || c?.reason_key) && (
            <>
              <p className="label mt-2">{t("stability.reason")}</p>
              <p className="text-ink-soft">
                {c.reason ?? t(c.reason_key as string)}
              </p>
            </>
          )}
          {c?.quote && (
            <blockquote className="mt-2 border-l-2 border-brand pl-2 text-xs text-ink-soft">
              «{c.quote}»
            </blockquote>
          )}
          <button
            type="button"
            className="btn mt-2"
            aria-expanded={editing}
            onClick={() => setEditing((x) => !x)}
          >
            ✎ {t("stability.edit_split")}
          </button>
        </div>
      </div>

      {editing && <SplitEditor row={row} onSaved={saved} onError={setError} />}
      {plan && <PlanPanel plan={plan} />}
      <DecisionRow row={row} onSaved={onChanged} onError={setError} />
    </Card>
  );
}

function RequestForm({ onSaved }: { onSaved: () => void }) {
  const { t, lang } = useI18n();
  const [company, setCompany] = useState("");
  const [date, setDate] = useState("");
  const [text, setText] = useState("");
  const [future, setFuture] = useState<FutureNeed>("not_sure");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const submit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    setBusy(true);
    setError(null);
    api
      .post("/company-requests", {
        company,
        date: date || null,
        text,
        language: lang,
        future_need: future,
      })
      .then(() => {
        form.reset();
        setCompany("");
        setDate("");
        setText("");
        setFuture("not_sure");
        onSaved();
      })
      .catch(setError)
      .finally(() => setBusy(false));
  };

  return (
    <Card title={t("stability.add_request")}>
      {error != null && <ErrorBox error={error} onRetry={() => setError(null)} />}
      <form className="space-y-2" onSubmit={submit}>
        <div className="grid gap-2 md:grid-cols-2">
          <label className="block text-sm">
            <span className="label">{t("stability.company")} *</span>
            <input
              required
              className="input mt-1 w-full"
              value={company}
              onChange={(e) => setCompany(e.target.value)}
            />
          </label>
          <label className="block text-sm">
            <span className="label">{t("stability.date")}</span>
            <input
              type="date"
              className="input mt-1 w-full"
              value={date}
              onChange={(e) => setDate(e.target.value)}
            />
          </label>
        </div>
        <label className="block text-sm">
          <span className="label">{t("stability.request_text")}</span>
          <textarea
            className="input mt-1 w-full"
            rows={3}
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
        </label>
        <fieldset className="rounded-md border border-line p-2">
          <legend className="label px-1">{t("stability.future_question")}</legend>
          <div className="flex flex-wrap gap-1">
            {FUTURE_NEEDS.map((f) => (
              <button
                key={f}
                type="button"
                className={`btn ${future === f ? "btn-primary" : ""}`}
                aria-pressed={future === f}
                onClick={() => setFuture(f)}
              >
                {t(`stability.${f}`)}
              </button>
            ))}
          </div>
        </fieldset>
        <button type="submit" className="btn btn-primary" disabled={busy || !company.trim()}>
          ⭱ {t("stability.add_request")}
        </button>
      </form>
    </Card>
  );
}

export default function StabilityScreen() {
  const { t, lang } = useI18n();
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const scores = useAsync<{ items: Stability[]; needs_review: number }>(
    () => api.get(`/stability?lang=${lang}`),
    [lang],
  );
  const requests = useAsync<{ items: CompanyRequest[] }>(
    () => api.get(`/company-requests?lang=${lang}`),
    [lang],
  );
  /* What to do about each skill: the route turned into a study plan, courses
     from the catalogue, the company to send it back to, or a watch note. */
  const plans = useAsync<SkillRoutePlans>(
    () => api.get(`/stability/plans?lang=${lang}`),
    [lang],
  );
  const planBySkill = new Map<number, SkillRoutePlan>(
    (plans.data?.items ?? []).map((p) => [p.skill.id, p]),
  );

  const recalculate = () => {
    setBusy(true);
    api
      .post(`/stability/recalculate?lang=${lang}`, {})
      .then(() => {
        scores.reload();
        plans.reload();
      })
      .catch(setError)
      .finally(() => setBusy(false));
  };

  return (
    <div className="space-y-4">
      {error != null && <ErrorBox error={error} onRetry={() => setError(null)} />}

      <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-brand bg-brand-light p-3 text-xs text-brand-dark">
        <span>ⓘ {t("stability.ai_only_splits")}</span>
        <span>{t("stability.window")}</span>
      </div>

      <button type="button" className="btn btn-primary" onClick={recalculate} disabled={busy}>
        ↻ {busy ? t("common.loading") : t("stability.recalculate")}
      </button>

      <Async state={scores} onRetry={scores.reload} isEmpty={(d) => d.items.length === 0}>
        {(data) => (
          <div className="space-y-3">
            {data.items
              .filter((row) => row.total > 0 || row.classification)
              .map((row) => (
                <StabilityCard
                  key={row.skill?.id ?? Math.random()}
                  row={row}
                  plan={row.skill ? planBySkill.get(row.skill.id) ?? null : null}
                  onChanged={() => {
                    scores.reload();
                    plans.reload();
                  }}
                />
              ))}
          </div>
        )}
      </Async>

      <RequestForm
        onSaved={() => {
          requests.reload();
          scores.reload();
          plans.reload();
        }}
      />

      <Card title={t("stability.company_requests")}>
        <Async state={requests} onRetry={requests.reload} isEmpty={(d) => d.items.length === 0}>
          {(data) => (
            <ul className="space-y-2 text-sm">
              {data.items.map((r) => (
                <li key={r.id} className="rounded-md border border-line p-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold">{r.company}</span>
                    {r.is_sample && <SampleTag />}
                    <Badge tone={r.future_need === "yes" ? "good" : "neutral"}>
                      {t("stability.future_question")} {t(`stability.${r.future_need}`)}
                    </Badge>
                    <span className="text-xs text-ink-soft">{r.date}</span>
                  </div>
                  <p className="mt-1 whitespace-pre-line text-ink-soft">{r.text}</p>
                  {r.skills.length > 0 && (
                    <p className="mt-1 text-xs">
                      {r.skills
                        .map((s) => s.skill?.name)
                        .filter(Boolean)
                        .join(" · ")}
                    </p>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Async>
      </Card>
    </div>
  );
}
