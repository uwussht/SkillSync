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
import { useEffect, useEffectEvent, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";

import {
  api,
  type Dashboard,
  type Syllabus,
  type Evidence,
  type Forecast,
  type Gap,
  type Proposal,
  type Quote,
  type VacancyOccupation,
} from "../api";
import { useI18n } from "../i18n";
import type { ScreenProps } from "../App";
import SyllabusTable from "../components/SyllabusTable";
import { Async, Badge, Card, Empty, ErrorBox, Loading, ScoreBar, useAsync } from "../ui";
import GapsScreen from "./Gaps";
import ReviewScreen from "./Review";
import { ExplanationBlock } from "./Why";
import StabilityScreen from "./Stability";
import SyllabusScreen from "./Syllabus";
import VacanciesScreen from "./Vacancies";

interface VacancyReading {
  read: number;
  skills_found: number;
  quotes_verified: number;
  quotes_dropped: number;
  by_dictionary: number;
  by_model: number;
  region: string | null;
}

export const STEP_COUNT = 8;

/* which steps lean on what: rules in code, verbatim quotes, or the model */
const STEP_SOURCE: Record<number, "rules" | "quotes" | "ai" | "mixed"> = {
  4: "mixed",
  5: "quotes",
  6: "ai",
};

interface CatalogRow {
  id: number;
  code: string;
  name_ru: string;
  name_en: string;
  name_kk: string;
}

const SCOPE_KEY = "skillsync.scope";
const OCCUPATION_KEY = "skillsync.occupation";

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

function readOccupationCode(): string {
  try {
    return window.localStorage.getItem(OCCUPATION_KEY) ?? "";
  } catch {
    return "";
  }
}

function writeOccupationCode(code: string) {
  try {
    window.localStorage.setItem(OCCUPATION_KEY, code);
  } catch {
    /* occupation filtering remains a convenience if storage is blocked */
  }
}

/** Which steps the collected data says are finished. Computed, never stored. */
/* Which steps the methodist has walked through. A tick is a claim about what the
   person did, so it cannot be read off the seeded data alone: the demo database
   arrives with vacancies and gaps already in it, and inferring from those put a
   tick on steps nobody had opened. A step is ticked when its work is there AND
   the methodist has moved on from it with "Next". */
const VISITED_KEY = "skillsync.visited";

export function readVisited(): number[] {
  try {
    const raw = window.localStorage.getItem(VISITED_KEY);
    if (raw) return (JSON.parse(raw) as number[]).filter((n) => Number.isInteger(n));
  } catch {
    /* a blocked or corrupt localStorage just means nothing has been walked yet */
  }
  return [];
}

export function markVisited(step: number) {
  const seen = new Set(readVisited());
  seen.add(step);
  try {
    window.localStorage.setItem(VISITED_KEY, JSON.stringify([...seen]));
  } catch {
    /* nothing to do: the ticks simply will not persist */
  }
  window.dispatchEvent(new Event("skillsync-visited"));
}

/** Whether each step's own work exists, which is necessary for a tick but not enough. */
export function stepHasWork(d: Dashboard | undefined): boolean[] {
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

export function doneSteps(d: Dashboard | undefined, visited: number[] = []): boolean[] {
  const walked = new Set(visited);
  return stepHasWork(d).map((ready, i) => ready && walked.has(i + 1));
}

export default function WorkflowScreen(props: ScreenProps & { step: number }) {
  const { t } = useI18n();
  const { step, dashboard } = props;
  const meta = (key: string, fallback: string) => t(`workflow.${key}`, fallback);

  const [visited, setVisited] = useState<number[]>(readVisited);
  useEffect(() => {
    const sync = () => setVisited(readVisited());
    window.addEventListener("skillsync-visited", sync);
    return () => window.removeEventListener("skillsync-visited", sync);
  }, []);
  const done = doneSteps(dashboard, visited);
  const source = STEP_SOURCE[step];

  return (
    <div className="-mx-4 flex flex-col lg:-my-6 lg:min-h-[78vh] lg:flex-row">
      <WorkflowSidebar step={step} done={done} />

      <div className="flex min-w-0 flex-1 flex-col">
        <CourseStrip step={step} dashboard={dashboard} />

        <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col gap-8 p-6 lg:p-10">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h1 className="text-2xl font-bold text-ink">
                {meta(`step${step}_title`, "")}
              </h1>
              <p className="mt-1 text-sm text-ink-soft">{meta(`step${step}_hint`, "")}</p>
            </div>
            {source === "rules" && (
              <Pill tone="brand">∑ {t("ai.by_rules", "Calculated by rules")}</Pill>
            )}
            {source === "quotes" && (
              <Pill tone="good">❝ {t("ai.from_quotes", "Built from verified quotes")}</Pill>
            )}
            {source === "ai" && (
              <Pill tone="warn">✨ {t("ai.assisted", "AI-assisted — you decide")}</Pill>
            )}
            {source === "mixed" && (
              <Pill tone="brand">∑ {t("workflow.rules_and_ai", "Evidence and scores use rules · lesson plans are AI-assisted")}</Pill>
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
        </main>

        <StepFooter step={step} />
      </div>
    </div>
  );
}

/* ------------------------------- pieces -------------------------------- */

/** The rounded label the design uses throughout. */
function Pill({
  tone = "neutral",
  children,
}: {
  tone?: "neutral" | "brand" | "good" | "warn";
  children: ReactNode;
}) {
  const tones = {
    neutral: "border-line bg-paper text-ink-soft",
    brand: "border-brand/30 bg-brand-light text-brand-dark",
    good: "border-good/30 bg-good-light text-good",
    warn: "border-warn/30 bg-warn-light text-warn",
  };
  return (
    <span
      className={`inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-3 py-1 text-xs font-semibold ${tones[tone]}`}
    >
      {children}
    </span>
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
    <aside className="shrink-0 border-b border-line bg-white lg:sticky lg:top-0 lg:w-80 lg:self-start lg:border-b-0 lg:border-r">
      <div className="flex flex-col gap-6 p-6">
        <p className="text-sm font-bold leading-none text-ink">
          {t("workflow.title", "Curriculum update flow")}
        </p>

        <nav aria-label={t("workflow.title", "Workflow")}>
          <ol className="flex flex-col gap-2">
            {Array.from({ length: STEP_COUNT }, (_, i) => i + 1).map((n) => {
              const isDone = done[n - 1];
              const current = n === step;
              return (
                <li key={n}>
                  <span
                    aria-current={current ? "step" : undefined}
                    className={`flex w-full items-center gap-3 rounded-xl border px-3 py-2.5 ${
                      current ? "border-brand/30 bg-brand-light" : "border-transparent"
                    }`}
                  >
                    <span
                      className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-bold tabular-nums ${
                        current
                          ? "bg-brand text-white"
                          : isDone
                            ? "bg-good-light text-good"
                            : "border border-line bg-paper text-ink-faint"
                      }`}
                    >
                      {current ? n : isDone ? <IconCheck /> : <IconLock />}
                    </span>
                    <span className="min-w-0">
                      <span className="sr-only">
                        {isDone ? t("dashboard.done", "done") : t("dashboard.todo", "to do")}:
                      </span>
                      <span
                        className={`block truncate text-sm leading-tight ${
                          current ? "font-semibold text-brand-dark" : "font-medium text-ink"
                        }`}
                      >
                        {n}. {t(`workflow.step${n}_title`, "")}
                      </span>
                      <span className="mt-0.5 block truncate text-xs text-ink-soft">
                        {t(`workflow.step${n}_hint`, "")}
                      </span>
                    </span>
                  </span>
                </li>
              );
            })}
          </ol>
        </nav>
      </div>

      <div className="flex items-center gap-3 border-t border-line p-5">
        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-brand/30 bg-brand-light text-xs font-semibold text-brand-dark">
          M
        </span>
        <p className="min-w-0 truncate text-sm font-medium text-ink">
          {t("nav.teachers_role", "College methodist")}
        </p>
      </div>
    </aside>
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
    <header className="sticky top-0 z-20 flex min-h-16 flex-wrap items-center justify-between gap-3 border-b border-line bg-white px-6 py-2.5 lg:px-10">
      <p className="min-w-0 truncate text-sm">
        <span className="font-medium text-ink-soft">{t("workflow.course", "Course")}: </span>
        <span className="font-semibold text-ink">
          {syllabus ? syllabus.title : "—"}
          {syllabus && <span className="tabular-nums"> · v{syllabus.versions}</span>}
        </span>
      </p>

      <div className="flex shrink-0 flex-wrap items-center gap-2">
        {ai && (
          <span className="inline-flex items-center gap-2 rounded-full border border-line bg-paper px-3 py-1 text-xs text-ink-soft">
            <span
              aria-hidden="true"
              className={`h-2 w-2 rounded-full ${ai.demo_mode ? "bg-good" : "bg-ink-faint"}`}
            />
            <span className="font-medium">
              {t("ai.demo_mode", "Demo mode")}:{" "}
              <strong className="text-ink">
                {ai.demo_mode ? t("common.on", "on") : t("common.off", "off")}
              </strong>
            </span>
            <span aria-hidden="true" className="text-line">|</span>
            <span>
              {t("ai.provider", "Provider")}: {ai.provider}
            </span>
            <span aria-hidden="true" className="text-line">|</span>
            <span className="tabular-nums">
              {t("ai.cached", "Recorded answers")}: {ai.cached_tasks.length}
            </span>
            <span className="ml-1 rounded border border-line bg-white px-2 py-0.5 text-[11px] font-semibold text-ink">
              {ai.api_key_configured
                ? t("ai.key_set", "Model available")
                : t("ai.key_missing", "No model key — recorded answers only")}
            </span>
          </span>
        )}
        <Pill tone="brand">
          {t("workflow.step_of", "Step {n} of {total}")
            .replace("{n}", String(step))
            .replace("{total}", String(STEP_COUNT))}{" "}
          · {t(`workflow.step${step}_title`, "")}
        </Pill>
      </div>
    </header>
  );
}

function StepFooter({ step }: { step: number }) {
  const { t } = useI18n();
  return (
    <footer className="sticky bottom-0 z-20 flex items-center justify-between gap-4 border-t border-line bg-white px-6 py-4 lg:px-10">
      {step > 1 ? (
        <a
          className="inline-flex items-center gap-2 rounded-lg border border-line bg-white px-5 py-2.5 text-sm font-medium text-ink transition hover:bg-paper"
          href={`#/workflow-${step - 1}`}
        >
          <span aria-hidden="true">←</span>
          <span>{t("common.back", "Back")}</span>
        </a>
      ) : (
        <span />
      )}
      <span className="text-xs font-medium text-ink-soft tabular-nums">
        {step} / {STEP_COUNT}
      </span>
      {step < STEP_COUNT ? (
        <a
          className="inline-flex items-center gap-2 rounded-lg bg-brand px-5 py-2.5 text-sm font-medium text-white transition hover:bg-brand-dark"
          href={`#/workflow-${step + 1}`}
          onClick={() => markVisited(step)}
        >
          <span>{t("common.next", "Next")}</span>
          <span aria-hidden="true">→</span>
        </a>
      ) : (
        <span />
      )}
    </footer>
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
  const selectedSpecialty = specialties.data?.find((row) => String(row.id) === scope.specialtyId)
    ?? specialties.data?.find((row) => name(row) === dashboard?.syllabus?.specialty);
  const selectedRegion = regions.data?.find((row) => String(row.id) === scope.regionId);
  const forecastRegion = selectedRegion ? name(selectedRegion) : dashboard?.syllabus?.region ?? "";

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
        <section className="mt-4 border-t border-line pt-4">
          <h3 className="mb-2 text-sm font-semibold text-ink">
            {t("forecast.title", "Demand forecast")}
          </h3>
          <ForecastDetails code={selectedSpecialty?.code ?? ""} region={forecastRegion} />
        </section>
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

function ForecastDetails({ code, region }: { code: string; region: string }) {
  const { t } = useI18n();
  const isNkzOccupation = /^\d{4}-\d$/.test(code.replace(/^nkz_/i, ""));
  const forecast = useAsync<Forecast | null>(() => {
    if (!isNkzOccupation) return Promise.resolve(null);
    const params = region ? `?region=${encodeURIComponent(region)}` : "";
    return api.get<Forecast>(`/forecast/${encodeURIComponent(code)}${params}`).catch(() => null);
  }, [code, region, isNkzOccupation]);

  if (!code) {
    return <p className="text-sm text-ink-soft">{t("forecast.choose_occupation", "Choose a forecasted occupation to view demand.")}</p>;
  }
  if (!isNkzOccupation) {
    return <p className="text-sm text-ink-soft">{t("forecast.no_occupation_code", "This specialty has no linked NKZ occupation code, so an occupation forecast cannot be selected automatically.")}</p>;
  }
  if (forecast.loading) return <p className="text-sm text-ink-soft">{t("common.loading", "Loading…")}</p>;
  if (!forecast.data) {
    return <p className="text-sm text-ink-soft">{t("forecast.unavailable", "No forecast is available for this selection.")}</p>;
  }

  const data = forecast.data;
  const number = (value: number | null | undefined) => value?.toLocaleString() ?? "—";
  return (
    <div className="space-y-3">
      <p className="text-xs font-semibold uppercase text-brand-dark">
        {t("forecast.external", "External forecast · not vacancy evidence")}
      </p>
      <p className="text-xs text-ink-soft">
        {data.profession} · {data.years} · {t("forecast.rank", "Top-100 rank")}: {data.top100_rank ?? "—"}
      </p>
      <dl className="grid grid-cols-3 gap-2 text-sm">
        {([
          [t("forecast.base", "Base"), data.demand.base],
          [t("forecast.optimistic", "Optimistic"), data.demand.optimistic],
          [t("forecast.pessimistic", "Pessimistic"), data.demand.pessimistic],
        ] as const).map(([label, value]) => (
          <div key={label} className="rounded border border-line bg-paper p-2">
            <dt className="text-xs text-ink-soft">{label}</dt>
            <dd className="font-semibold tabular-nums">{number(value)}</dd>
          </div>
        ))}
      </dl>
      <p className="text-sm">
        <strong>{region || t("forecast.region", "Selected region")}:</strong>{" "}
        {number(data.regional_demand?.base)}
        {data.regional_demand && (
          <span className="text-xs text-ink-soft">
            {` (${t("forecast.optimistic", "Optimistic")}: ${number(data.regional_demand.optimistic)} · ${t("forecast.pessimistic", "Pessimistic")}: ${number(data.regional_demand.pessimistic)})`}
          </span>
        )}
      </p>
      {data.description && <p className="text-sm text-ink-soft">{data.description}</p>}
      {data.requirements && (
        <p className="text-sm text-ink-soft">
          <strong>{t("forecast.requirements", "Requirements")}:</strong> {data.requirements}
        </p>
      )}
      <p className="text-xs text-ink-soft">{t("forecast.disclaimer", "This external forecast is separate from vacancy counts and match scores.")}</p>
    </div>
  );
}

/* ------------------------------ step 3 -------------------------------- */

function StepCollect(props: ScreenProps) {
  const { t, lang } = useI18n();
  const v = props.dashboard?.vacancies;
  const region = props.dashboard?.syllabus?.region ?? "";
  const specialty = props.dashboard?.syllabus?.specialty ?? "";
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [read, setRead] = useState<VacancyReading | null>(null);
  const [occupationCode, setOccupationCode] = useState(readOccupationCode);
  const chooseOccupation = (code: string) => {
    setOccupationCode(code);
    writeOccupationCode(code);
  };
  const occupations = useAsync<{ occupations: VacancyOccupation[] }>(
    () => api.get(`/vacancies?lang=${lang}`),
    [lang],
  );

  /* The vacancies are already in the project; this reads them. The region is the
     one chosen in step 1, so the reading covers the same scope the later steps
     score - not every advert the database happens to hold. */
  const analyse = async () => {
    setBusy(true);
    setError(null);
    try {
      const params = new URLSearchParams({ lang });
      if (region) params.set("region", region);
      if (occupationCode) params.set("occupation_code", occupationCode);
      const res = await api.post<{ summary: VacancyReading }>(
        `/vacancies/analyze?${params}`,
        {},
      );
      setRead(res.summary);
      props.reloadDashboard();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };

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

      <label className="block max-w-xl text-sm">
        <span className="label">{t("vacancies.occupation", "Occupation")}</span>
        <select
          className="input mt-1"
          value={occupationCode}
          onChange={(event) => chooseOccupation(event.target.value)}
        >
          <option value="">{t("vacancies.all_occupations", "All occupations")}</option>
          {(occupations.data?.occupations ?? []).map((occupation) => (
            <option key={`${occupation.code}:${occupation.name}`} value={occupation.code}>
              {occupation.name}
            </option>
          ))}
        </select>
      </label>

      <Card title={t("forecast.title", "Demand forecast by occupation")}>
        <ForecastDetails code={occupationCode} region={region} />
      </Card>

      <Card title={t("workflow.read_vacancies", "Read the vacancies with AI")}>
        {error != null && <ErrorBox error={error} onRetry={() => setError(null)} />}
        <p className="text-sm text-ink-soft">
          {t(
            "workflow.read_vacancies_hint",
            "The model names the skills in each advert and quotes the line it found them in. A quote that is not word for word in that advert is dropped.",
          )}
        </p>
        <p className="mt-2 text-xs text-ink-soft">
          {t("common.region", "Region")}: <strong className="text-ink">{region || "—"}</strong>
          {" · "}
          {t("common.specialty", "Specialty")}:{" "}
          <strong className="text-ink">{specialty || "—"}</strong>{" "}
          <span>{t("workflow.from_step1", "— as chosen in step 1")}</span>
        </p>
        <button type="button" className="btn btn-primary mt-3" onClick={analyse} disabled={busy}>
          {busy ? t("common.loading", "Working…") : `✨ ${t("workflow.read_vacancies", "Read the vacancies with AI")}`}
        </button>

        {read && (
          <dl role="status" className="mt-3 grid gap-3 sm:grid-cols-3 lg:grid-cols-5">
            {(
              [
                [t("workflow.read", "Read"), read.read],
                [t("workflow.skills_found", "Skills found"), read.skills_found],
                [t("ai.verified_quote", "Verified quotes"), read.quotes_verified],
                [t("workflow.quotes_dropped", "Quotes dropped"), read.quotes_dropped],
                [t("workflow.by_model", "Read by the model"), read.by_model],
              ] as const
            ).map(([label, value]) => (
              <div key={label} className="rounded-lg border border-line bg-paper p-3">
                <dt className="label">{label}</dt>
                <dd className="text-xl font-semibold tabular-nums">{value}</dd>
              </div>
            ))}
          </dl>
        )}
        {read && read.by_dictionary > 0 && (
          <p className="mt-2 text-xs text-warn">
            ⓘ {t("workflow.by_dictionary", "Read with the skill dictionary, not the model")}:{" "}
            {read.by_dictionary}
          </p>
        )}
      </Card>

      <VacanciesScreen
        {...props}
        showImport={false}
        occupationCode={occupationCode}
        onOccupationCodeChange={chooseOccupation}
        region={region}
        showOccupationFilter={false}
      />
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
  const { t, lang } = useI18n();
  const [tab, setTab] = useState<"gaps" | "stability">("gaps");
  const { syllabusId, dashboard, reloadDashboard } = props;
  const reloadDashboardAfterAnalysis = useEffectEvent(() => reloadDashboard());
  const region = dashboard?.syllabus?.region ?? "";
  const [occupationCode] = useState(readOccupationCode);
  const [attempt, setAttempt] = useState(0);
  const [completedKey, setCompletedKey] = useState("");
  const [failure, setFailure] = useState<{ key: string; error: unknown } | null>(null);
  const requests = useRef(new Map<string, Promise<void>>());
  const scopeKey = `${syllabusId ?? ""}|${region}|${occupationCode}|${lang}`;
  const attemptKey = `${scopeKey}|${attempt}`;

  useEffect(() => {
    if (!syllabusId) return;
    let active = true;
    const params = new URLSearchParams({ lang });
    if (region) params.set("region", region);
    if (occupationCode) params.set("occupation_code", occupationCode);
    let request = requests.current.get(attemptKey);
    if (!request) {
      request = api.post(`/syllabi/${syllabusId}/analyze?${params}`, {}).then(() => undefined);
      requests.current.set(attemptKey, request);
    }
    request
      .then(() => {
        if (!active) return;
        setCompletedKey(scopeKey);
        reloadDashboardAfterAnalysis();
      })
      .catch((cause) => active && setFailure({ key: attemptKey, error: cause }));
    return () => { active = false; };
  }, [syllabusId, region, occupationCode, lang, attempt, scopeKey, attemptKey]);

  if (syllabusId && completedKey !== scopeKey) {
    return failure?.key === attemptKey
      ? <ErrorBox error={failure.error} onRetry={() => setAttempt((value) => value + 1)} />
      : <Loading />;
  }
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
      </div>
      {tab === "gaps" ? (
        <GapsScreen {...props} region={region} occupationCode={occupationCode} />
      ) : <StabilityScreen />}
    </div>
  );
}

/* ------------------------------ step 5 -------------------------------- */

/** Understand: the programme on the left, the reason for each change on the right.
 *
 * The same table step 6 decides on, so the methodist reads the evidence against
 * the document itself: a suggested row in the table selects its skill, and the
 * chain beside it answers "why this row" - verified quotes, the skill, the
 * outcome the programme is missing, and the change that follows.
 */
function StepEvidence({ syllabusId, dashboard }: ScreenProps) {
  const { t, lang } = useI18n();
  const region = dashboard?.syllabus?.region ?? "";
  const [occupationCode] = useState(readOccupationCode);
  const params = new URLSearchParams({ lang });
  if (region) params.set("region", region);
  if (occupationCode) params.set("occupation_code", occupationCode);
  const gaps = useAsync<{ items: Gap[] }>(
    () =>
      syllabusId
        ? api.get<{ items: Gap[] }>(`/syllabi/${syllabusId}/gaps?${params}`)
        : Promise.resolve({ items: [] }),
    [syllabusId, lang, region, occupationCode],
  );
  const syllabus = useAsync<Syllabus | null>(
    () => (syllabusId ? api.get<Syllabus>(`/syllabi/${syllabusId}`) : Promise.resolve(null)),
    [syllabusId],
  );
  const changes = useAsync<{ items: Proposal[] }>(
    () =>
      syllabusId
        ? api.get<{ items: Proposal[] }>(`/syllabi/${syllabusId}/changes?lang=${lang}`)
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
        ? api.get<Evidence>(`/syllabi/${syllabusId}/gaps/${chosen}/why?${params}`)
        : Promise.resolve(null),
    [syllabusId, chosen, region, occupationCode, lang],
  );

  const proposals = changes.data?.items ?? [];
  /* The row for the skill being explained, so the table and the chain agree. */
  const selectedProposal =
    proposals.find((p) => p.gap_id === chosen)?.id ?? null;

  if (!syllabusId) return <Empty>{t("workflow.no_syllabus")}</Empty>;
  if (gaps.loading) return <Loading />;
  if (gaps.error) return <ErrorBox error={gaps.error} onRetry={gaps.reload} />;
  if (!open.length) return <Empty>{t("gaps.none", "No gaps to explain.")}</Empty>;

  return (
    <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
      <Card title={t("table.title", "The programme, as the document lays it out")}>
        <p className="mb-2 text-xs text-ink-soft">
          {t("table.suggested_rows", "Suggested rows are marked; pick one to see why.")}
        </p>
        <Async state={syllabus} onRetry={syllabus.reload}>
          {(s) =>
            s ? (
              <SyllabusTable
                syllabus={s}
                proposals={proposals}
                hideRejected
                selectedId={selectedProposal}
                onSelect={(id) => {
                  const gapId = proposals.find((p) => p.id === id)?.gap_id ?? null;
                  if (gapId !== null) setChosen(gapId);
                }}
              />
            ) : (
              <Empty>{t("workflow.no_syllabus")}</Empty>
            )
          }
        </Async>
      </Card>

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
    </div>
  );
}

function EvidenceChain({ evidence }: { evidence: Evidence }) {
  const { t, lang } = useI18n();
  const all = [...evidence.quotes, ...evidence.mentor_quotes, ...evidence.test_quotes];
  return (
    <Card title={t("gaps.why", "Why?")}>
      {evidence.explanation && (
        <div className="mb-4">
          <ExplanationBlock explanation={evidence.explanation} />
        </div>
      )}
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
      <div className="flex shrink-0 gap-2">
        <a className="btn btn-primary" href={docx}>
          <span aria-hidden="true">⬇</span>
          <span>DOCX</span>
        </a>
        <a className="btn" href={pdf}>
          <span aria-hidden="true">⬇</span>
          <span>PDF</span>
        </a>
      </div>
    </div>
  );
}
