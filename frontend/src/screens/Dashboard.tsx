/** Screen 1 - Dashboard. */
import type { ScreenProps } from "../App";
import { useI18n } from "../i18n";
import { Badge, Card, Empty, Loading, SampleTag, ScoreBar } from "../ui";

const GAP_TONES = {
  covered: "good",
  to_add: "warn",
  learned_in_practice: "brand",
  not_for_specialty: "neutral",
} as const;

const GAP_ICONS = {
  covered: "✓",
  to_add: "+",
  learned_in_practice: "◐",
  not_for_specialty: "–",
} as const;

function Stat({ label, value, note }: { label: string; value: number | string; note?: string }) {
  return (
    <div className="rounded-md border border-line bg-white p-3">
      <dt className="label">{label}</dt>
      <dd className="mt-1 text-2xl font-semibold tabular-nums text-ink">{value}</dd>
      {note && <p className="mt-1 text-xs text-ink-soft">{note}</p>}
    </div>
  );
}

export default function DashboardScreen({ dashboard }: ScreenProps) {
  const { t } = useI18n();
  if (!dashboard) return <Loading />;
  const d = dashboard;

  return (
    <div className="space-y-4">
      <Card
        title={d.syllabus?.title ?? t("common.empty")}
        action={d.syllabus?.is_sample ? <SampleTag /> : undefined}
      >
        {d.syllabus ? (
          <p className="text-sm text-ink-soft">
            {d.syllabus.specialty} · {d.syllabus.region} · {d.syllabus.modules}{" "}
            {t("nav.syllabus", "modules")} · {d.syllabus.total_hours} {t("common.hours")}
          </p>
        ) : (
          <Empty />
        )}
      </Card>

      <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat
          label={t("nav.vacancies")}
          value={d.vacancies.counted}
          note={`${d.vacancies.total} всего · ${d.vacancies.duplicates} дубликатов · ${d.vacancies.irrelevant} нерелевантных`}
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
          note={`${d.mentor_reviews} отзывов наставников`}
        />
      </dl>

      {d.scores && (
        <div className="grid gap-4 md:grid-cols-2">
          <Card title={t("scores.match")}>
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
                tone={d.scores.projected_match.score > d.scores.match.score ? "good" : "neutral"}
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

      <Card title={t("nav.gaps")}>
        {d.gaps.length === 0 ? (
          <Empty>{t("common.empty")} — {t("nav.review")}: ↻</Empty>
        ) : (
          <ul className="flex flex-wrap gap-2">
            {d.gaps.map((g) => (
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
              <div key={k} className="rounded border border-line bg-paper p-2">
                <dt className="label">{k}</dt>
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
            <li>provider: {d.ai.provider}</li>
            <li>cached answers: {d.ai.cached_tasks.length}</li>
            <li>
              {t("vacancies.inclusivity_flag")}: {d.vacancies.inclusivity_flags}
            </li>
          </ul>
        </Card>
      </div>
    </div>
  );
}
