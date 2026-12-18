/** Screen 4 - Skill gaps, with an "Employer tests" tab. */
import { useRef, useState } from "react";

import { api, type EmployerTest, type Gap, type Level, type MatchScore } from "../api";
import type { ScreenProps } from "../App";
import { useI18n } from "../i18n";
import { Async, Badge, Card, confidenceTone, ErrorBox, SampleTag, ScoreBar, useAsync } from "../ui";
import WhyPanel from "./Why";

interface GapsResponse {
  items: Gap[];
  match_score: MatchScore;
  projected_match_score: MatchScore;
  /** Whether the vacancies behind the score are for this programme's trade. */
  specialty_coverage?: {
    specialty: string;
    in_demand: number;
    from_this_specialty: number;
    demand_is_other_specialty: boolean;
  };
  statuses: Gap["status"][];
}

const LEVELS: Level[] = ["Beginner", "Middle", "Senior"];
const TASK_TONES = { covered: "good", partly: "warn", not_covered: "bad" } as const;
const TASK_ICONS = { covered: "✓", partly: "◐", not_covered: "○" } as const;

function GapRow({
  gap,
  syllabusId,
  region,
  occupationCode,
  onChanged,
}: {
  gap: Gap;
  syllabusId: number;
  region?: string;
  occupationCode?: string;
  onChanged: () => void;
}) {
  const { t, lang } = useI18n();
  const [why, setWhy] = useState<Gap["id"] | null>(null);
  const [evidence, setEvidence] = useState<Parameters<typeof WhyPanel>[0]["evidence"] | null>(null);
  const [reason, setReason] = useState(gap.status_reason ?? "");
  const [error, setError] = useState<unknown>(null);
  const plan = gap.analysis?.levels?.[gap.chosen_level ?? gap.recommended_level ?? "Middle"];
  const warnings = gap.analysis?.warnings?.[gap.chosen_level ?? "Middle"] ?? [];
  const planSource = gap.analysis?.ai_source;
  const scopeParams = new URLSearchParams({ lang });
  if (region) scopeParams.set("region", region);
  if (occupationCode) scopeParams.set("occupation_code", occupationCode);
  const sourceLabel = planSource === "llm"
    ? t("ai.plan_source_llm", "Live AI suggestion")
    : planSource === "demo"
      ? t("ai.plan_source_demo", "Recorded demo suggestion")
      : planSource === "fallback"
        ? t("ai.plan_source_fallback", "Fallback plan")
        : null;

  const openWhy = async () => {
    if (why) {
      setWhy(null);
      return;
    }
    try {
      setEvidence(await api.get(`/syllabi/${syllabusId}/gaps/${gap.id}/why?${scopeParams}`));
      setWhy(gap.id);
    } catch (e) {
      setError(e);
    }
  };

  const setStatus = (status: Gap["status"]) =>
    api
      .post(`/syllabi/${syllabusId}/gaps/${gap.id}/status?${scopeParams}`, { status, reason })
      .then(onChanged)
      .catch(setError);

  const setLevel = (level: Level) =>
    api
      .post(`/syllabi/${syllabusId}/gaps/${gap.id}/level?${scopeParams}`, { level })
      .then(onChanged)
      .catch(setError);

  return (
    <article className="card p-4">
      {error != null && <ErrorBox error={error} onRetry={() => setError(null)} />}
      <header className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-ink">{gap.skill.name}</h3>
          <p className="text-xs text-ink-soft">
            {gap.skill.name_kk} / {gap.skill.name_ru} / {gap.skill.name_en}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1">
          <Badge
            tone={gap.status === "covered" ? "good" : gap.status === "to_add" ? "warn" : "neutral"}
            icon={gap.status === "covered" ? "✓" : gap.status === "to_add" ? "+" : "◐"}
          >
            {t(`gaps.${gap.status}`)}
          </Badge>
          <Badge tone={confidenceTone(gap.confidence.label)}>
            {t("scores.confidence")} {gap.confidence.total} · {t(`scores.${gap.confidence.label}`)}
          </Badge>
          <Badge tone="brand">
            {t("vacancies.unique_employers")}: {gap.confidence.unique_employers}
          </Badge>
          {sourceLabel && (
            <Badge tone={planSource === "llm" ? "warn" : "neutral"}>{sourceLabel}</Badge>
          )}
          {gap.status_overridden && <Badge tone="brand">методист</Badge>}
        </div>
      </header>

      {gap.status_reason && <p className="mt-2 text-xs text-ink-soft">{gap.status_reason}</p>}

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <span className="label">{t("common.level")}</span>
        {LEVELS.map((lvl) => (
          <button
            key={lvl}
            type="button"
            className={`btn ${(gap.chosen_level ?? gap.recommended_level) === lvl ? "btn-primary" : ""}`}
            aria-pressed={(gap.chosen_level ?? gap.recommended_level) === lvl}
            onClick={() => setLevel(lvl)}
          >
            {t(`levels.${lvl}`, lvl)}
            {gap.recommended_level === lvl && <span title={t("levels.recommended")}> ★</span>}
          </button>
        ))}
        <span className="text-xs text-ink-soft">
          ★ {t("levels.recommended")} ({gap.recommended_level})
        </span>
      </div>

      {warnings.length > 0 && (
        <ul className="mt-2 space-y-1">
          {warnings.map((w, i) => (
            <li key={i} className="rounded border border-warn bg-warn-light p-2 text-xs text-warn">
              ⚠ {w.code} {JSON.stringify(w.detail)}
            </li>
          ))}
        </ul>
      )}

      {plan && (
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer font-medium text-brand-dark">
            {t("common.level")}: {t(`levels.${plan.level}`, plan.level)} — {plan.theory_hours}+
            {plan.practice_hours} {t("common.hours")}
          </summary>
          <p className="mt-2">{plan.learning_outcome}</p>
          <ol className="mt-2 list-decimal space-y-1 pl-5 text-ink-soft">
            {plan.lesson_plan.map((s, i) => (
              <li key={i}>{s}</li>
            ))}
          </ol>
          <p className="mt-2 text-ink-soft">{plan.assessment_task}</p>
          <ul className="mt-2 space-y-1">
            {plan.adaptations.map((a) => (
              <li key={a.need} className="rounded border border-line bg-paper p-2 text-xs">
                <strong>{t(`inclusivity.${a.need}`)}:</strong> {a.adaptation}
              </li>
            ))}
          </ul>
        </details>
      )}

      <div className="mt-3 flex flex-wrap items-end gap-2">
        <label className="min-w-[14rem] flex-1 text-sm">
          <span className="label">{t("gaps.exclusion_reason")}</span>
          <input className="input mt-1" value={reason} onChange={(e) => setReason(e.target.value)} />
        </label>
        {(["covered", "to_add", "learned_in_practice", "not_for_specialty"] as const).map((s) => (
          <button
            key={s}
            type="button"
            className={`btn ${gap.status === s ? "btn-primary" : ""}`}
            onClick={() => setStatus(s)}
          >
            {t(`gaps.${s}`)}
          </button>
        ))}
        <button type="button" className="btn" aria-expanded={why === gap.id} onClick={openWhy}>
          ? {t("common.why")}
        </button>
      </div>

      {why === gap.id && evidence && <WhyPanel evidence={evidence} onClose={() => setWhy(null)} />}
    </article>
  );
}

/** Upload a company test. The methodist confirms the company's permission here. */
function TestUploadForm({ onUploaded }: { onUploaded: () => void }) {
  const { t, lang } = useI18n();
  const fileRef = useRef<HTMLInputElement>(null);
  const [permission, setPermission] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [done, setDone] = useState<string | null>(null);

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const file = fileRef.current?.files?.[0];
    if (!file) return;
    // currentTarget is null once the handler has awaited, so keep the form now.
    const formEl = event.currentTarget;
    const form = new FormData(formEl);
    // Optional fields left blank must not be sent at all: an empty string is
    // not a valid date or number and the API would answer 422.
    for (const [key, value] of [...form.entries()]) {
      if (typeof value === "string" && value.trim() === "") form.delete(key);
    }
    form.set("permission_confirmed", permission ? "true" : "false");
    form.set("language", lang);
    setBusy(true);
    setError(null);
    setDone(null);
    try {
      const body = await api.upload<{ tasks?: unknown[] }>("/employer-tests/upload/file", form);
      setDone(`${t("tests.uploaded")} — ${t("tests.tasks_found")}: ${body.tasks?.length ?? 0}`);
      formEl.reset();
      setPermission(false);
      onUploaded();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card title={t("tests.upload")}>
      {error != null && <ErrorBox error={error} onRetry={() => setError(null)} />}
      <form className="space-y-3" onSubmit={submit}>
        <div className="grid gap-3 md:grid-cols-2">
          <label className="block text-sm">
            <span className="label">{t("tests.company")} *</span>
            <input name="company" required className="input mt-1 w-full" />
          </label>
          <label className="block text-sm">
            <span className="label">{t("tests.position")}</span>
            <input name="position" className="input mt-1 w-full" />
          </label>
          <label className="block text-sm">
            <span className="label">{t("tests.date")}</span>
            <input name="date" type="date" className="input mt-1 w-full" />
          </label>
          <label className="block text-sm">
            <span className="label">{t("tests.passing_score")}</span>
            <input name="passing_score" type="number" step="0.1" min="0" className="input mt-1 w-full" />
          </label>
        </div>

        <label className="block text-sm">
          <span className="label">{t("tests.choose_file")} *</span>
          <input
            ref={fileRef}
            name="file"
            type="file"
            required
            accept=".docx,.pdf,.txt,.md"
            aria-describedby="test-upload-hint"
            className="mt-1 w-full text-sm"
          />
        </label>

        <fieldset className="rounded-md border border-line p-3">
          <legend className="label px-1">{t("tests.permission")}</legend>
          <label className="flex items-start gap-2 text-sm">
            <input
              type="checkbox"
              checked={permission}
              onChange={(e) => setPermission(e.target.checked)}
              className="mt-1"
              aria-describedby="test-upload-hint"
            />
            <span>{t("tests.permission")}</span>
          </label>
          <p id="test-upload-hint" className="mt-2 text-xs text-ink-soft">
            {t("tests.upload_hint")}
          </p>
          <label className="mt-2 block text-sm">
            <span className="label">{t("tests.permission_note")}</span>
            <input name="permission_note" className="input mt-1 w-full" />
          </label>
        </fieldset>

        <div className="flex flex-wrap items-center gap-2">
          <button type="submit" className="btn btn-primary" disabled={busy || !permission}>
            {busy ? t("common.loading") : t("tests.upload")}
          </button>
          {!permission && (
            <span className="text-xs text-ink-soft">{t("tests.permission_required")}</span>
          )}
        </div>

        <p aria-live="polite" className="text-sm">
          {done != null && <span className="text-good">✓ {done}</span>}
        </p>
      </form>
    </Card>
  );
}

function TestsTab({ syllabusId }: { syllabusId: number }) {
  const { t, lang } = useI18n();
  const [error, setError] = useState<unknown>(null);
  const [practice, setPractice] = useState<Record<string, unknown> | null>(null);
  const tests = useAsync<EmployerTest[]>(() => api.get<EmployerTest[]>(`/employer-tests?lang=${lang}`), [lang]);

  const act = (fn: () => Promise<unknown>) =>
    fn()
      .then(() => tests.reload())
      .catch(setError);

  return (
    <div className="space-y-4">
      {error != null && <ErrorBox error={error} onRetry={() => setError(null)} />}
      <p className="rounded-md border border-brand bg-brand-light p-3 text-xs text-brand-dark">
        ⓘ {t("tests.readiness_disclaimer")}
      </p>

      <TestUploadForm onUploaded={tests.reload} />

      <Async state={tests} onRetry={tests.reload} isEmpty={(d) => d.length === 0}>
        {(data) =>
          data.map((test) => (
            <Card
              key={test.id}
              title={`${test.company} — ${test.position ?? ""}`}
              action={
                <div className="flex flex-wrap items-center gap-1">
                  {test.is_sample && <SampleTag />}
                  <Badge tone={test.permission_confirmed ? "good" : "bad"}>
                    {test.permission_confirmed ? `✓ ${t("tests.permission")}` : t("tests.permission_required")}
                  </Badge>
                </div>
              }
            >
              <div className="grid gap-3 md:grid-cols-2">
                <ScoreBar
                  label={t("scores.readiness")}
                  value={test.readiness?.score ?? 0}
                  tone="brand"
                  caption={`${test.readiness?.earned ?? 0} / ${test.readiness?.total ?? 0} ${
                    test.readiness?.equal_weights ? "(равные веса)" : "баллов"
                  }`}
                />
                <dl className="grid grid-cols-3 gap-2 text-center text-sm">
                  {(["covered", "partly", "not_covered"] as const).map((k) => (
                    <div key={k} className="rounded border border-line bg-paper p-2">
                      <dt className="label">{t(`tests.${k}`)}</dt>
                      <dd className="text-lg font-semibold tabular-nums">{test.readiness?.[k] ?? 0}</dd>
                    </div>
                  ))}
                </dl>
              </div>

              <div className="mt-3 flex flex-wrap gap-2">
                <button
                  type="button"
                  className="btn"
                  onClick={() => act(() => api.post(`/employer-tests/${test.id}/analyze?syllabus_id=${syllabusId}&lang=${lang}`))}
                >
                  ↻ {t("nav.gaps")}
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={() => act(() => api.post(`/employer-tests/${test.id}/propose-changes?syllabus_id=${syllabusId}&lang=${lang}`))}
                >
                  + {t("nav.review")}
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={() =>
                    api
                      .post<Record<string, unknown>>(`/employer-tests/${test.id}/practice-test?lang=${lang}`)
                      .then(setPractice)
                      .catch(setError)
                  }
                >
                  ✎ {t("tests.practice_test")}
                </button>
              </div>

              <table className="mt-3 w-full border-collapse text-sm">
                <caption className="sr-only">{test.company}</caption>
                <thead>
                  <tr>
                    {["№", t("common.status"), t("nav.gaps"), t("common.level"), t("common.actions")].map((h) => (
                      <th key={h} scope="col" className="border border-line bg-paper p-2 text-left text-xs">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {test.tasks.map((task) => (
                    <tr key={task.id}>
                      <td className="border border-line p-2 align-top text-xs tabular-nums">
                        {task.number}
                        {task.points ? ` (${task.points})` : ""}
                      </td>
                      <td className="border border-line p-2 align-top">
                        <Badge tone={TASK_TONES[task.status]} icon={TASK_ICONS[task.status]}>
                          {t(`tests.${task.status}`)}
                        </Badge>
                        {task.status_overridden && <Badge tone="brand">методист</Badge>}
                        {task.explanation && (
                          <p className="mt-1 text-xs text-ink-soft">{task.explanation}</p>
                        )}
                      </td>
                      <td className="border border-line p-2 align-top text-xs">
                        {task.skill?.name ?? "—"}
                        <p className="mt-1 text-ink-soft">{task.text.slice(0, 120)}…</p>
                      </td>
                      <td className="border border-line p-2 align-top text-xs">{task.level}</td>
                      <td className="border border-line p-2 align-top">
                        <div className="flex flex-col gap-1">
                          {(["covered", "partly", "not_covered"] as const).map((s) => (
                            <button
                              key={s}
                              type="button"
                              className={`btn px-2 py-0.5 text-xs ${task.status === s ? "btn-primary" : ""}`}
                              onClick={() =>
                                act(() =>
                                  api.post(`/employer-tests/${test.id}/tasks/${task.id}/status?lang=${lang}`, {
                                    status: s,
                                    explanation: "Статус уточнён методистом",
                                  }),
                                )
                              }
                            >
                              {t(`tests.${s}`)}
                            </button>
                          ))}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          ))
        }
      </Async>

      {practice && (
        <Card title={t("tests.practice_test")}>
          <pre className="max-h-96 overflow-auto whitespace-pre-wrap rounded bg-paper p-3 text-xs">
            {JSON.stringify(practice, null, 2)}
          </pre>
        </Card>
      )}
    </div>
  );
}

export default function GapsScreen({
  syllabusId,
  reloadDashboard,
  region,
  occupationCode,
}: ScreenProps & { region?: string; occupationCode?: string }) {
  const { t, lang } = useI18n();
  const [tab, setTab] = useState<"gaps" | "tests">("gaps");
  const params = new URLSearchParams({ lang });
  if (region) params.set("region", region);
  if (occupationCode) params.set("occupation_code", occupationCode);
  const [analysisBusy, setAnalysisBusy] = useState(false);
  const [analysisError, setAnalysisError] = useState<unknown>(null);
  const gaps = useAsync<GapsResponse | null>(
    () => (syllabusId ? api.get<GapsResponse>(`/syllabi/${syllabusId}/gaps?${params}`) : Promise.resolve(null)),
    [syllabusId, lang, region, occupationCode],
  );

  const runAnalysis = async () => {
    if (!syllabusId) return;
    setAnalysisBusy(true);
    setAnalysisError(null);
    try {
      await api.post(`/syllabi/${syllabusId}/analyze?${params}`);
      gaps.reload();
      reloadDashboard();
    } catch (error) {
      setAnalysisError(error);
    } finally {
      setAnalysisBusy(false);
    }
  };

  if (!syllabusId) return <ErrorBox error="Нет учебной программы." />;

  return (
    <div className="space-y-4">
      <div role="tablist" aria-label={t("nav.gaps")} className="flex gap-1 border-b border-line">
        {(["gaps", "tests"] as const).map((id) => (
          <button
            key={id}
            role="tab"
            type="button"
            aria-selected={tab === id}
            className={`rounded-t-md px-4 py-2 text-sm font-medium ${
              tab === id ? "border-x border-t border-line bg-white text-ink" : "text-ink-soft"
            }`}
            onClick={() => setTab(id)}
          >
            {t(id === "gaps" ? "nav.gaps" : "nav.tests")}
          </button>
        ))}
      </div>

      {tab === "gaps" ? (
        <Async state={gaps} onRetry={gaps.reload}>
          {(data) =>
            data ? (
              <div className="space-y-4">
                {analysisError != null && (
                  <ErrorBox error={analysisError} onRetry={runAnalysis} />
                )}
                <Card title={t("scores.match")}>
                  <div className="grid gap-4 md:grid-cols-2">
                    <ScoreBar
                      label={t("scores.current")}
                      value={data.match_score.score}
                      tone="brand"
                      caption={`${data.match_score.covered} / ${data.match_score.total} ${t("scores.covered_of")} · ${t("gaps.in_demand_note")}`}
                    />
                    <ScoreBar
                      label={t("scores.projected")}
                      value={data.projected_match_score.score}
                      tone={data.projected_match_score.score > data.match_score.score ? "good" : "neutral"}
                    />
                  </div>
                  {data.specialty_coverage?.demand_is_other_specialty && (
                    <p className="mt-2 rounded-md border border-warn bg-warn-light p-2 text-xs">
                      ⚠ {t("gaps.demand_is_other_specialty")}
                    </p>
                  )}
                  {data.match_score.excluded_skills.length > 0 && (
                    <p className="mt-2 text-xs text-ink-soft">
                      {t("gaps.not_for_specialty")}: {data.match_score.excluded_skills.join(", ")}
                    </p>
                  )}
                  <button
                    type="button"
                    className="btn mt-3"
                    disabled={analysisBusy}
                    onClick={runAnalysis}
                  >
                    ↻ {analysisBusy ? t("common.loading", "Working…") : t("changes.rerun", "Re-run analysis")}
                  </button>
                </Card>

                {data.items.length > 0 ? (
                  data.items.map((gap) => (
                    <GapRow
                      key={gap.id}
                      gap={gap}
                      syllabusId={syllabusId}
                      region={region}
                      occupationCode={occupationCode}
                      onChanged={() => {
                        gaps.reload();
                        reloadDashboard();
                      }}
                    />
                  ))
                ) : (
                  <Card title={t("nav.gaps")}>
                    <p className="text-sm text-ink-soft">
                      {t("gaps.none", "No analysis results yet. Run the analysis to load skill gaps from the backend.")}
                    </p>
                  </Card>
                )}
              </div>
            ) : null
          }
        </Async>
      ) : (
        <TestsTab syllabusId={syllabusId} />
      )}
    </div>
  );
}
