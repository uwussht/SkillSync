/** Screen 1 - Dashboard, in the layout of the design archive's
 * methodologist dashboard: a context header, stat tiles, the two scores with
 * their projected change, the workflow strip and the skill list with filters.
 * Every number comes from the API; nothing here is computed in the browser.
 */
import { useState } from "react";

import type { GapStatus } from "../api";
import type { ScreenProps } from "../App";
import { useI18n } from "../i18n";
import { Badge, Card, Empty, Loading, SampleTag, ScoreBar, type Tone } from "../ui";

const GAP_TONES: Record<GapStatus, Tone> = {
  covered: "good",
  to_add: "warn",
  learned_in_practice: "brand",
  not_for_specialty: "neutral",
};

const GAP_ICONS: Record<GapStatus, string> = {
  covered: "✓",
  to_add: "+",
  learned_in_practice: "◐",
  not_for_specialty: "–",
};

/** Gaps still to close - the filter the design puts above the skill list. */
const MISSING: GapStatus[] = ["to_add"];

function Stat({ label, value, note }: { label: string; value: number | string; note?: string }) {
  return (
    <div className="rounded-2xl border border-line bg-white p-5 shadow-sm">
      <dt className="text-sm text-ink-soft">{label}</dt>
      <dd className="mt-1 text-3xl font-bold tabular-nums text-ink">{value}</dd>
      {note && <p className="mt-1 text-xs text-ink-soft">{note}</p>}
    </div>
  );
}

function Delta({ from, to }: { from: number; to: number }) {
  const diff = Math.round((to - from) * 10) / 10;
  if (diff === 0) return null;
  const up = diff > 0;
  return (
    <span className={`text-sm font-semibold tabular-nums ${up ? "text-good" : "text-bad"}`}>
      {up ? "▲" : "▼"} {up ? "+" : ""}
      {diff}
    </span>
  );
}

export default function DashboardScreen({ dashboard }: ScreenProps) {
  const { t } = useI18n();
  const [filter, setFilter] = useState<"all" | "missing" | "covered">("all");
  if (!dashboard) return <Loading />;
  const d = dashboard;

  const gaps = d.gaps.filter((g) => {
    if (filter === "all") return true;
    const isGap = MISSING.includes(g.status);
    return filter === "missing" ? isGap : !isGap;
  });

  const steps = [
    { key: "step_import", href: "#/vacancies", done: d.vacancies.counted > 0 },
    { key: "step_syllabus", href: "#/syllabus", done: d.syllabus !== null },
    { key: "step_gaps", href: "#/gaps", done: d.gaps.length > 0 },
    { key: "step_review", href: "#/review", done: (d.changes.accepted ?? 0) > 0 },
    { key: "step_approve", href: "#/versions", done: (d.changes.applied ?? 0) > 0 },
  ];

  const note = (key: string, values: Record<string, number>) =>
    Object.entries(values).reduce(
      (text, [k, v]) => text.replace(`{${k}}`, String(v)),
      t(`dashboard.${key}`),
    );

  return (
    <div className="space-y-5">
      {/* Context: which syllabus the numbers below are about. */}
      <section className="rounded-2xl border border-line bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-start gap-4">
          <span
            aria-hidden="true"
            className="flex size-12 shrink-0 items-center justify-center rounded-xl bg-brand text-lg font-bold text-white"
          >
            {(d.syllabus?.specialty ?? "S").charAt(0).toUpperCase()}
          </span>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-baseline gap-2">
              <h2 className="text-lg font-bold text-ink">
                {d.syllabus?.title ?? t("common.empty")}
              </h2>
              {d.syllabus?.is_sample && <SampleTag />}
            </div>
            {d.syllabus ? (
              <p className="mt-1 flex flex-wrap items-center gap-x-2 text-sm text-ink-soft">
                <span className="font-medium text-ink">{d.syllabus.specialty}</span>
                <span aria-hidden="true">·</span>
                <span>{d.syllabus.region}</span>
                <span aria-hidden="true">·</span>
                <span className="tabular-nums">
                  {d.syllabus.modules} {t("dashboard.modules_count")} · {d.syllabus.total_hours}{" "}
                  {t("common.hours")}
                </span>
              </p>
            ) : (
              <Empty />
            )}
          </div>
        </div>

        {/* The workflow strip: where the methodist is in the process. */}
        <ol className="mt-4 flex flex-wrap gap-2" aria-label={t("dashboard.workflow")}>
          {steps.map((step) => (
            <li key={step.key}>
              <a
                href={step.href}
                className={`inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-sm font-medium ${
                  step.done
                    ? "border-good bg-good-light text-good"
                    : "border-line bg-white text-ink-soft"
                }`}
              >
                <span aria-hidden="true">{step.done ? "✓" : "○"}</span>
                {t(`dashboard.${step.key}`)}
                <span className="sr-only">
                  {" "}
                  — {t(step.done ? "dashboard.done" : "dashboard.todo")}
                </span>
              </a>
            </li>
          ))}
        </ol>
      </section>

      <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat
          label={t("nav.vacancies")}
          value={d.vacancies.counted}
          note={note("vacancies_note", {
            total: d.vacancies.total,
            duplicates: d.vacancies.duplicates,
            irrelevant: d.vacancies.irrelevant,
          })}
        />
        <Stat label={t("vacancies.unique_employers")} value={d.vacancies.unique_employers} />
        <Stat
          label={t("nav.gaps")}
          value={d.in_demand_skills}
          note={t("gaps.in_demand_note")}
        />
        <Stat
          label={t("teachers.recommend")}
          value={d.teachers}
          note={`${d.mentor_reviews} ${t("dashboard.mentor_note")}`}
        />
      </dl>

      {d.scores && (
        <div className="grid gap-4 md:grid-cols-2">
          <Card
            title={t("scores.match")}
            action={
              <Delta from={d.scores.match.score} to={d.scores.projected_match.score} />
            }
          >
            <ScoreBar
              label={t("scores.current")}
              value={d.scores.match.score}
              tone="brand"
              caption={`${d.scores.match.covered} / ${d.scores.match.total} ${t("scores.covered_of")}`}
            />
            <div className="mt-3">
              <ScoreBar
                label={t("scores.projected")}
                value={d.scores.projected_match.score}
                tone={
                  d.scores.projected_match.score > d.scores.match.score ? "good" : "neutral"
                }
              />
            </div>
          </Card>

          <Card title={t("scores.readiness")}>
            {d.employer_tests.length === 0 ? (
              <Empty />
            ) : (
              <div className="space-y-3">
                {d.employer_tests.map((test) => (
                  <ScoreBar
                    key={test.id}
                    label={`${test.company} (${test.tasks})`}
                    value={test.readiness.score}
                    tone="brand"
                  />
                ))}
                <p className="text-xs text-ink-soft">ⓘ {t("tests.readiness_disclaimer")}</p>
              </div>
            )}
          </Card>
        </div>
      )}

      <Card
        title={t("nav.gaps")}
        action={
          <div className="flex flex-wrap gap-1">
            {(["all", "missing", "covered"] as const).map((f) => (
              <button
                key={f}
                type="button"
                className={`btn ${filter === f ? "btn-primary" : ""}`}
                aria-pressed={filter === f}
                onClick={() => setFilter(f)}
              >
                {t(`dashboard.${f}`)}
              </button>
            ))}
          </div>
        }
      >
        {gaps.length === 0 ? (
          <Empty />
        ) : (
          <ul className="flex flex-wrap gap-2">
            {gaps.map((g) => (
              <li key={g.skill_key}>
                <Badge tone={GAP_TONES[g.status]} icon={GAP_ICONS[g.status]}>
                  {g.skill} · {t(`gaps.${g.status}`)}
                  {g.level ? ` · ${t(`levels.${g.level}`, g.level)}` : ""}
                </Badge>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <div className="grid gap-4 md:grid-cols-2">
        <Card title={t("nav.review")}>
          <dl className="grid grid-cols-3 gap-2 text-center">
            {Object.entries(d.changes).map(([k, v]) => (
              <div key={k} className="rounded-xl border border-line bg-paper p-2">
                <dt className="label">{t(`changes.${k}`, k)}</dt>
                <dd className="text-lg font-semibold tabular-nums">{v}</dd>
              </div>
            ))}
          </dl>
        </Card>
        <Card title="AI">
          <ul className="space-y-1 text-sm text-ink-soft">
            <li>
              DEMO_MODE:{" "}
              <Badge tone={d.ai.demo_mode ? "brand" : "neutral"}>
                {d.ai.demo_mode ? "on (offline)" : "off"}
              </Badge>
            </li>
            <li>{d.ai.provider}</li>
            <li className="tabular-nums">{d.ai.cached_tasks.length} cached answers</li>
          </ul>
        </Card>
      </div>
    </div>
  );
}
