/** The guided eight-step workflow, from the design.
 *
 *  Every step runs on the real API: the steps that already have a full screen
 *  embed it rather than re-implementing it, and the steps that do not (scope,
 *  the evidence chain, approval, export) are built here from the same
 *  endpoints the screens use. Nothing on this screen is mock data.
 *
 *  Which steps count as done is read from the dashboard, never stored, so the
 *  strip tells the truth after a reload.
 */
import { useEffect, useMemo, useState } from "react";

import {
  api,
  type Dashboard,
  type Evidence,
  type Gap,
  type Proposal,
  type Quote,
} from "../api";
import { useI18n } from "../i18n";
import type { ScreenProps } from "../App";
import { Async, Badge, Card, Empty, ErrorBox, Loading, ScoreBar, useAsync } from "../ui";
import GapsScreen from "./Gaps";
import ReviewScreen from "./Review";
import StabilityScreen from "./Stability";
import SyllabusScreen from "./Syllabus";
import VacanciesScreen from "./Vacancies";

export const STEP_COUNT = 8;

interface CatalogRow {
  id: number;
  name_ru: string;
  name_en: string;
  name_kk: string;
}

const SCOPE_KEY = "skillsync.scope";

export interface Scope {
  regionId: string;
  specialtyId: string;
}

export function readScope(): Scope {
  try {
    const raw = window.localStorage.getItem(SCOPE_KEY);
    if (raw) return JSON.parse(raw) as Scope;
  } catch {
    /* a blocked or corrupt localStorage just means no saved scope */
  }
  return { regionId: "", specialtyId: "" };
}

function writeScope(scope: Scope) {
  try {
    window.localStorage.setItem(SCOPE_KEY, JSON.stringify(scope));
  } catch {
    /* saving the scope is a convenience, never a requirement */
  }
}

/** Which steps the collected data says are finished. Computed, never stored. */
export function doneSteps(d: Dashboard | undefined): boolean[] {
  const vacancies = d?.vacancies.counted ?? 0;
  const gaps = d?.gaps.length ?? 0;
  const decided = (d?.changes.accepted ?? 0) + (d?.changes.rejected ?? 0);
  const proposed = decided + (d?.changes.pending ?? 0);
  const versions = d?.syllabus?.versions ?? 0;
  return [
    Boolean(d?.syllabus?.region),          // 1 scope chosen
    Boolean(d?.syllabus),                  // 2 syllabus confirmed
    vacancies > 0,                         // 3 demand collected
    gaps > 0,                              // 4 analysed
    gaps > 0,                              // 5 evidence available to read
    proposed > 0 && decided === proposed,  // 6 every proposal decided
    versions > 1,                          // 7 a change was approved
    versions > 1,                          // 8 there is something to export
  ];
}

export default function WorkflowScreen(props: ScreenProps & { step: number }) {
  const { t } = useI18n();
  const { step, dashboard } = props;
  const meta = (key: string, fallback: string) => t(`workflow.${key}`, fallback);

  const done = doneSteps(dashboard);
  const source = STEP_SOURCE[step];

  return (
    <div className="mx-auto w-full max-w-7xl">
      <div className="grid gap-5 lg:grid-cols-[17rem_minmax(0,1fr)]">
        <WorkflowSidebar step={step} done={done} />

        <section className="flex min-w-0 flex-col gap-5">
          <CourseStrip step={step} dashboard={dashboard} />

          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="label text-brand">
                {meta("step_of", "Step {n} of {total}")
                  .replace("{n}", String(step))
                  .replace("{total}", String(STEP_COUNT))}
              </p>
              <h2 className="mt-1 text-2xl font-bold text-ink">
                {meta(`step${step}_title`, "")}
              </h2>
              <p className="mt-1 text-sm text-ink-soft">{meta(`step${step}_hint`, "")}</p>
            </div>
            {source === "rules" && (
              <Badge tone="brand" icon="∑">{t("ai.by_rules", "Calculated by rules")}</Badge>
            )}
            {source === "quotes" && (
              <Badge tone="good" icon="❝">{t("ai.from_quotes", "Built from verified quotes")}</Badge>
            )}
            {source === "ai" && (
              <Badge tone="warn" icon="✨">{t("ai.assisted", "AI-assisted — you decide")}</Badge>
            )}
          </div>

          {step === 1 && <StepScope {...props} />}
          {step === 2 && <SyllabusScreen {...props} />}
          {step === 3 && <StepCollect {...props} />}
          {step === 4 && <StepAnalyse {...props} />}
          {step === 5 && <StepEvidence {...props} />}
          {step === 6 && <ReviewScreen {...props} />}
          {step === 7 && <StepApprove {...props} />}
          {step === 8 && <StepExport {...props} />}

          <StepFooter step={step} />
        </section>
      </div>
    </div>
  );
}

/* --------------------------- the step sidebar -------------------------- */

function IconCheck() {
  return (
    <svg viewBox="0 0 20 20" aria-hidden="true" className="h-3.5 w-3.5">
      <path d="M4 10.5l4 4 8-9" fill="none" stroke="currentColor" strokeWidth="2.4"
        strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function IconLock() {
  return (
    <svg viewBox="0 0 20 20" aria-hidden="true" className="h-3.5 w-3.5">
      <rect x="4.5" y="9" width="11" height="8" rx="1.8" fill="none" stroke="currentColor" strokeWidth="1.8" />
      <path d="M7 9V6.8a3 3 0 016 0V9" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  );
}

/** The run, start to finish. It reports where you are; the arrows move you. */
function WorkflowSidebar({ step, done }: { step: number; done: boolean[] }) {
  const { t } = useI18n();
  return (
    <nav aria-label={t("workflow.title", "Workflow")} className="lg:sticky lg:top-4 lg:self-start">
      <div className="card p-3">
        <p className="label px-2 pb-2 text-ink-soft">{t("workflow.title", "Curriculum update flow")}</p>
        <ol className="flex flex-col gap-1">
          {Array.from({ length: STEP_COUNT }, (_, i) => i + 1).map((n) => {
            const isDone = done[n - 1];
            const current = n === step;
            return (
              <li key={n}>
                <span
                  aria-current={current ? "step" : undefined}
                  className={`flex items-start gap-2.5 rounded-lg px-2 py-2 text-sm ${
                    current ? "bg-brand-light font-semibold text-brand-dark" : "text-ink-soft"
                  }`}
                >
                  <span
                    className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full border text-[11px] font-bold tabular-nums ${
                      current
                        ? "border-brand bg-brand text-white"
                        : isDone
                          ? "border-good bg-good-light text-good"
                          : "border-line bg-paper text-ink-soft"
                    }`}
                  >
                    {current ? n : isDone ? <IconCheck /> : <IconLock />}
                  </span>
                  <span className="min-w-0">
                    <span className="sr-only">
                      {isDone ? t("dashboard.done", "done") : t("dashboard.todo", "to do")}:
                    </span>
                    <span className={`block ${current ? "" : "text-ink"}`}>
                      {n}. {t(`workflow.step${n}_title`, "")}
                    </span>
                    <span className="block text-xs font-normal text-ink-soft">
                      {t(`workflow.step${n}_hint`, "")}
                    </span>
                  </span>
                </span>
              </li>
            );
          })}
        </ol>
      </div>
    </nav>
  );
}

/* --------------------------- the course strip -------------------------- */

/** Which course this run is changing, and where its answers come from. Every
 *  value is read from the API: nothing here is decoration. */
function CourseStrip({ step, dashboard }: { step: number; dashboard: Dashboard | undefined }) {
  const { t } = useI18n();
  const ai = dashboard?.ai;
  const syllabus = dashboard?.syllabus;
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-md border border-line bg-paper px-3 py-2 text-xs">
      {syllabus && (
        <span className="text-ink-soft">
          {t("workflow.course", "Course")}:{" "}
          <strong className="text-ink">{syllabus.title}</strong>
          <span className="tabular-nums"> · v{syllabus.versions}</span>
        </span>
      )}
      {ai && (
        <>
          <span aria-hidden="true" className="text-line">|</span>
          <span className="text-ink-soft">
            {t("ai.demo_mode", "Demo mode")}:{" "}
            <strong className="text-ink">
              {ai.demo_mode ? t("common.on", "on") : t("common.off", "off")}
            </strong>
          </span>
          <span aria-hidden="true" className="text-line">|</span>
          <span className="text-ink-soft">
            {t("ai.provider", "Provider")}: <strong className="text-ink">{ai.provider}</strong>
          </span>
          <span aria-hidden="true" className="text-line">|</span>
          <span className="text-ink-soft">
            {t("ai.cached", "Recorded answers")}:{" "}
            <strong className="text-ink tabular-nums">{ai.cached_tasks.length}</strong>
          </span>
          <Badge tone={ai.api_key_configured ? "good" : "neutral"}>
            {ai.api_key_configured
              ? t("ai.key_set", "Model available")
              : t("ai.key_missing", "No model key — recorded answers only")}
          </Badge>
        </>
      )}
      <span className="ml-auto font-medium text-ink-soft tabular-nums">
        {t("workflow.step_of", "Step {n} of {total}")
          .replace("{n}", String(step))
          .replace("{total}", String(STEP_COUNT))}
      </span>
    </div>
  );
}

/* ---------------------------- provenance ------------------------------ */

/** Where the answers on this step come from. `rules` means code alone; `ai`
 *  means a model was involved and the step says so. Nothing here is a claim
 *  about a single answer -- each card carries its own mark. */
const STEP_SOURCE: Record<number, "rules" | "quotes" | "ai"> = { 4: "rules", 5: "quotes", 6: "ai" };

function StepFooter({ step }: { step: number }) {
  const { t } = useI18n();
  return (
    <div className="sticky bottom-0 z-10 flex items-center justify-between border-t border-line bg-white/95 px-1 py-3 backdrop-blur">
      {step > 1 ? (
        <a className="btn" href={`#/workflow-${step - 1}`}>
          ← {t("common.back", "Back")}
        </a>
      ) : (
        <span />
      )}
      <span className="text-xs text-ink-soft tabular-nums">
        {step} / {STEP_COUNT}
      </span>
      {step < STEP_COUNT ? (
        <a className="btn btn-primary" href={`#/workflow-${step + 1}`}>
          {t("common.next", "Next")} →
        </a>
      ) : (
        <span />
      )}
    </div>
  );
}

/* ------------------------------ step 1 -------------------------------- */

function StepScope({ dashboard }: ScreenProps) {
  const { t, lang, setLang } = useI18n();
  const regions = useAsync<CatalogRow[]>(() => api.get<CatalogRow[]>("/regions"), []);
  const specialties = useAsync<CatalogRow[]>(() => api.get<CatalogRow[]>("/specialties"), []);
  const [scope, setScope] = useState<Scope>(readScope);

  const name = (row: CatalogRow) =>
    lang === "kk" ? row.name_kk : lang === "en" ? row.name_en : row.name_ru;

  const update = (next: Scope) => {
    setScope(next);
    writeScope(next);
  };

  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Card title={t("workflow.scope", "Scope for the next upload")}>
        <p className="mb-3 text-sm text-ink-soft">
          {t(
            "workflow.scope_hint",
            "Region and specialty are data rows, not settings baked into the app. What you pick here is used for the syllabus you upload next.",
          )}
        </p>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block">
            <span className="label">{t("common.region")}</span>
            <select
              className="input"
              value={scope.regionId}
              onChange={(e) => update({ ...scope, regionId: e.target.value })}
            >
              <option value="">{t("common.default", "Default")}</option>
              {(regions.data ?? []).map((r) => (
                <option key={r.id} value={r.id}>
                  {name(r)}
                </option>
              ))}
            </select>
          </label>
          <label className="block">
            <span className="label">{t("common.specialty")}</span>
            <select
              className="input"
              value={scope.specialtyId}
              onChange={(e) => update({ ...scope, specialtyId: e.target.value })}
            >
              <option value="">{t("common.default", "Default")}</option>
              {(specialties.data ?? []).map((s) => (
                <option key={s.id} value={s.id}>
                  {name(s)}
                </option>
              ))}
            </select>
          </label>
        </div>
        <label className="mt-3 block">
          <span className="label">{t("common.language", "Language")}</span>
          <select
            className="input"
            value={lang}
            onChange={(e) => setLang(e.target.value as typeof lang)}
          >
            <option value="kk">Қазақша</option>
            <option value="ru">Русский</option>
            <option value="en">English</option>
          </select>
        </label>
      </Card>

      <Card title={t("workflow.active_scope", "What the workspace is showing now")}>
        {dashboard?.syllabus ? (
          <dl className="grid gap-2 text-sm">
            <Row label={t("common.region")} value={dashboard.syllabus.region ?? "—"} />
            <Row label={t("common.specialty")} value={dashboard.syllabus.specialty ?? "—"} />
            <Row label={t("nav.syllabus")} value={dashboard.syllabus.title} />
          </dl>
        ) : (
          <Empty>{t("workflow.no_syllabus", "No syllabus yet — step 2 uploads one.")}</Empty>
        )}
      </Card>
    </div>
  );
}

/** Catalog rows carry all three names; show the one for the chosen language. */
function skillName(s: Evidence["skill"], lang: string): string {
  return lang === "kk" ? s.name_kk : lang === "en" ? s.name_en : s.name_ru;
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between gap-4 border-b border-line pb-1 last:border-0">
      <dt className="text-ink-soft">{label}</dt>
      <dd className="font-medium text-ink">{value}</dd>
    </div>
  );
}

/* ------------------------------ step 3 -------------------------------- */

function StepCollect(props: ScreenProps) {
  const { t } = useI18n();
  const v = props.dashboard?.vacancies;
  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Tile label={t("workflow.read", "Read")} value={v?.total ?? 0} />
        <Tile label={t("workflow.counted", "Counted")} value={v?.counted ?? 0} />
        <Tile label={t("vacancies.duplicate", "Duplicate")} value={v?.duplicates ?? 0} />
        <Tile label={t("vacancies.irrelevant", "Irrelevant")} value={v?.irrelevant ?? 0} />
      </div>
      <p className="text-xs text-ink-soft">
        {t(
          "workflow.counted_hint",
          "Only relevant, non-duplicate vacancies feed the counts and the scores.",
        )}
      </p>
      <VacanciesScreen {...props} />
    </div>
  );
}

function Tile({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-2xl border border-line bg-white p-4 shadow-sm">
      <p className="text-xs text-ink-soft">{label}</p>
      <p className="mt-1 text-2xl font-bold tabular-nums text-ink">{value}</p>
    </div>
  );
}

/* ------------------------------ step 4 -------------------------------- */

function StepAnalyse(props: ScreenProps) {
  const { t } = useI18n();
  const [tab, setTab] = useState<"gaps" | "stability">("gaps");
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <div role="tablist" className="flex gap-1">
          {(["gaps", "stability"] as const).map((id) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={tab === id}
              onClick={() => setTab(id)}
              className={`btn ${tab === id ? "btn-primary" : ""}`}
            >
              {t(`nav.${id}`)}
            </button>
          ))}
        </div>
        <Badge tone="neutral">{t("workflow.by_rules", "Calculated by rules")}</Badge>
      </div>
      {tab === "gaps" ? <GapsScreen {...props} /> : <StabilityScreen />}
    </div>
  );
}

/* ------------------------------ step 5 -------------------------------- */

/** The evidence chain, inline: quotes → skill → missing outcome → change. */
function StepEvidence({ syllabusId }: ScreenProps) {
  const { t, lang } = useI18n();
  const gaps = useAsync<{ items: Gap[] }>(
    () =>
      syllabusId
        ? api.get<{ items: Gap[] }>(`/syllabi/${syllabusId}/gaps?lang=${lang}`)
        : Promise.resolve({ items: [] }),
    [syllabusId, lang],
  );
  const open = useMemo(
    () => (gaps.data?.items ?? []).filter((g) => g.status === "to_add"),
    [gaps.data],
  );
  const [chosen, setChosen] = useState<number | null>(null);
  useEffect(() => {
    if (chosen === null && open.length) setChosen(open[0].id);
  }, [open, chosen]);

  const evidence = useAsync<Evidence | null>(
    () =>
      syllabusId && chosen !== null
        ? api.get<Evidence>(`/syllabi/${syllabusId}/gaps/${chosen}/why`)
        : Promise.resolve(null),
    [syllabusId, chosen],
  );

  if (!syllabusId) return <Empty>{t("workflow.no_syllabus")}</Empty>;
  if (gaps.loading) return <Loading />;
  if (gaps.error) return <ErrorBox error={gaps.error} onRetry={gaps.reload} />;
  if (!open.length) return <Empty>{t("gaps.none", "No gaps to explain.")}</Empty>;

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap gap-2" role="group" aria-label={t("workflow.pick_gap", "Pick a gap")}>
        {open.map((g, i) => (
          <button
            key={g.id}
            type="button"
            onClick={() => setChosen(g.id)}
            aria-pressed={chosen === g.id}
            className={`btn ${chosen === g.id ? "btn-primary" : ""}`}
          >
            {i + 1}. {g.skill.name}
          </button>
        ))}
      </div>

      <Async state={evidence} onRetry={evidence.reload}>
        {(e) => (e ? <EvidenceChain evidence={e} /> : <Loading />)}
      </Async>
    </div>
  );
}

function EvidenceChain({ evidence }: { evidence: Evidence }) {
  const { t, lang } = useI18n();
  const all = [...evidence.quotes, ...evidence.mentor_quotes, ...evidence.test_quotes];
  return (
    <Card title={t("gaps.why", "Why?")}>
      <ol className="flex flex-col gap-3">
        <ChainBlock n={1} title={t("why.quotes", "Quotes from the sources")}>
          {all.length === 0 ? (
            <Empty>{t("why.no_quotes", "No verified quote for this skill.")}</Empty>
          ) : (
            <ul className="flex flex-col gap-2">
              {all.map((q, i) => (
                <QuoteLine key={i} quote={q} />
              ))}
            </ul>
          )}
        </ChainBlock>

        <ChainBlock n={2} title={t("why.skill", "Skill")}>
          <p className="font-semibold text-ink">{skillName(evidence.skill, lang)}</p>
          <p className="text-xs text-ink-soft">
            {t("why.employers", "Unique employers")}: {evidence.unique_employers} ·{" "}
            {t("common.confidence", "Confidence")}: {Math.round(evidence.confidence.total)}
          </p>
        </ChainBlock>

        <ChainBlock n={3} title={t("why.missing_outcome", "Missing learning outcome")}>
          <p className="text-sm text-ink">
            {evidence.missing_outcome
              ? t(
                  evidence.missing_outcome.detail_key ?? "why.no_outcome",
                  evidence.missing_outcome.detail,
                )
              : t("why.covered", "The syllabus already covers this skill.")}
          </p>
        </ChainBlock>

        <ChainBlock n={4} title={t("why.change", "Proposed change")} accent>
          {evidence.changes?.length ? (
            <ul className="flex flex-col gap-1">
              {evidence.changes.map((c) => (
                <li key={c.id} className="text-sm">
                  {c.title}{" "}
                  <Badge tone="neutral">{t(`changes.status_${c.status}`, c.status)}</Badge>
                </li>
              ))}
            </ul>
          ) : (
            <Empty>{t("why.no_change", "No change proposed yet.")}</Empty>
          )}
        </ChainBlock>
      </ol>
    </Card>
  );
}

function ChainBlock({
  n,
  title,
  accent,
  children,
}: {
  n: number;
  title: string;
  accent?: boolean;
  children: React.ReactNode;
}) {
  return (
    <li
      className={`rounded-xl border p-4 ${
        accent ? "border-brand/30 bg-brand-light/50" : "border-line bg-paper"
      }`}
    >
      <p className="label mb-2">
        {n}. {title}
      </p>
      {children}
    </li>
  );
}

function QuoteLine({ quote }: { quote: Quote }) {
  const source = quote.employer ?? quote.mentor ?? quote.company ?? "";
  const when = quote.date_posted ?? quote.date ?? "";
  return (
    <li className="rounded-lg border border-line bg-white p-3">
      {/* the quote stays in the language it was written in, never translated */}
      <p className="text-sm italic text-ink" lang={quote.language}>
        “{quote.quote}”
      </p>
      <p className="mt-1 text-xs text-ink-soft">
        {source}
        {when ? ` · ${when}` : ""}
        {quote.source_url ? (
          <>
            {" · "}
            <a className="underline" href={quote.source_url} target="_blank" rel="noreferrer">
              {quote.source_url}
            </a>
          </>
        ) : null}
      </p>
    </li>
  );
}

/* ------------------------------ step 7 -------------------------------- */

function StepApprove({ syllabusId, dashboard, reloadDashboard }: ScreenProps) {
  const { t, lang } = useI18n();
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);

  const accepted = useAsync<{ items: Proposal[] }>(
    () =>
      syllabusId
        ? api.get<{ items: Proposal[] }>(
            `/syllabi/${syllabusId}/changes?status=accepted&lang=${lang}`,
          )
        : Promise.resolve({ items: [] }),
    [syllabusId, lang],
  );

  const approve = async () => {
    if (!syllabusId) return;
    setBusy(true);
    setError(null);
    try {
      const v = await api.post<{ version: { number: number } }>(
        `/syllabi/${syllabusId}/approve`,
        { reason, author: "methodist" },
      );
      setResult(String(v.version?.number ?? ""));
      reloadDashboard();
      accepted.reload();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };

  const now = dashboard?.scores?.match;
  const next = dashboard?.scores?.projected_match;

  return (
    <div className="flex flex-col gap-4">
      <div className="grid gap-4 md:grid-cols-2">
        <Card title={t("workflow.match_now", "Match now")}>
          {now && (
            <ScoreBar
              value={Math.round(now.score * 10) / 10}
              label={t("scores.match", "Match")}
              caption={`${now.covered} / ${now.total}`}
            />
          )}
        </Card>
        <Card title={t("workflow.match_after", "Match after the accepted changes")}>
          {next && (
            <ScoreBar
              value={Math.round(next.score * 10) / 10}
              label={t("scores.projected_match", "After the changes")}
              caption={`${next.covered} / ${next.total}`}
            />
          )}
        </Card>
      </div>

      <Async state={accepted}>
        {(data) => (
          <Card
            title={t("workflow.to_apply", "Accepted changes to apply")}
            action={<Badge tone="neutral">{data.items.length}</Badge>}
          >
            {data.items.length === 0 ? (
              <Empty>{t("workflow.nothing_accepted", "Nothing accepted yet — go back to step 6.")}</Empty>
            ) : (
              <ul className="divide-y divide-line">
                {data.items.map((p) => (
                  <li key={p.id} className="py-3">
                    <p className="text-sm text-ink">{p.title}</p>
                    <p className="mt-0.5 text-xs text-ink-soft">
                      {p.edited
                        ? t("changes.edited", "Edited by the methodist")
                        : t("changes.ai_original", "As proposed")}
                    </p>
                  </li>
                ))}
              </ul>
            )}

            <label className="mt-4 block">
              <span className="label">{t("workflow.version_reason", "Reason for this version")}</span>
              <input
                className="input"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder={t("workflow.version_reason_hint", "Why the programme is changing")}
              />
            </label>

            {error ? <ErrorBox error={error} /> : null}
            {result ? (
              <p className="mt-3 rounded-lg border border-brand/30 bg-brand-light/60 p-3 text-sm text-brand-dark">
                ✓ {t("workflow.approved", "Approved — version")} {result}
              </p>
            ) : null}

            <button
              type="button"
              className="btn btn-primary mt-3"
              disabled={busy || data.items.length === 0}
              onClick={approve}
            >
              {busy ? t("common.saving", "Saving…") : t("common.approve_all", "Approve accepted changes")}
            </button>
          </Card>
        )}
      </Async>
    </div>
  );
}

/* ------------------------------ step 8 -------------------------------- */

function StepExport({ syllabusId, dashboard }: ScreenProps) {
  const { t, lang } = useI18n();
  if (!syllabusId) return <Empty>{t("workflow.no_syllabus")}</Empty>;
  const url = (file: string, extra = "") =>
    api.downloadUrl(`/syllabi/${syllabusId}/export/${file}?lang=${lang}${extra}`);

  return (
    <div className="flex flex-col gap-4">
      <Card title={t("workflow.documents", "Documents")}>
        <div className="flex flex-col gap-3">
          <ExportRow
            title={t("workflow.updated_syllabus", "Updated syllabus")}
            detail={dashboard?.syllabus?.title ?? ""}
            docx={url("docx")}
            pdf={url("pdf")}
          />
          <ExportRow
            title={t("workflow.justification", "Justification document")}
            detail={t(
              "workflow.justification_hint",
              "Each change with the verified quotes behind it and who approved it.",
            )}
            docx={url("justification.docx", "&status=all")}
            pdf={url("justification.pdf", "&status=all")}
          />
        </div>
      </Card>

      <Card title={t("workflow.practice_tasks", "Practice tasks")}>
        <p className="text-sm text-ink-soft">
          {t(
            "workflow.practice_hint",
            "New tasks, never a copy of the employer's test. Generated on the employer tests screen, where the company's permission is recorded.",
          )}
        </p>
      </Card>
    </div>
  );
}

function ExportRow({
  title,
  detail,
  docx,
  pdf,
}: {
  title: string;
  detail: string;
  docx: string;
  pdf: string;
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-paper p-4">
      <div>
        <p className="text-sm font-semibold text-ink">{title}</p>
        <p className="mt-0.5 text-xs text-ink-soft">{detail}</p>
      </div>
      <div className="flex gap-2">
        <a className="btn btn-primary" href={docx}>
          DOCX
        </a>
        <a className="btn" href={pdf}>
          PDF
        </a>
      </div>
    </div>
  );
}
