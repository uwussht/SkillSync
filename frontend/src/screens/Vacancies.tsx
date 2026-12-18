/** Backend-backed published vacancy browsing and vacancy evidence in the workflow. */
import { useState } from "react";

import { api, type Vacancy, type VacancyOccupation } from "../api";
import type { ScreenProps } from "../App";
import { useI18n } from "../i18n";
import { Async, Badge, ErrorBox, SampleTag, useAsync } from "../ui";

interface Listing {
  items: Vacancy[];
  summary: {
    total: number;
    counted: number;
    duplicates: number;
    irrelevant: number;
    unique_employers: number;
    samples: number;
  };
  occupations: VacancyOccupation[];
}

interface EmbeddedEmployerTest {
  id: string;
  assetPath: string;
  titleKey: string;
  employerAliases: string[];
}

const EMBEDDED_EMPLOYER_TESTS: EmbeddedEmployerTest[] = [
  {
    id: "tengizchevroil-kipia",
    assetPath: "/tests/tengizchevroil-kipia.pdf",
    titleKey: "tests.tengiz_kipia_title",
    employerAliases: ["тенгизшевройл", "tengizchevroil"],
  },
  {
    id: "embamunaygas-asu-tp",
    assetPath: "/tests/embamunaygas-asu-tp.pdf",
    titleKey: "tests.embamunaygas_asu_tp_title",
    employerAliases: ["эмбамунайгаз", "embamunaygas"],
  },
  {
    id: "atyrau-refinery-automation",
    assetPath: "/tests/atyrau-refinery-automation.pdf",
    titleKey: "tests.atyrau_refinery_automation_title",
    employerAliases: ["атыраускийнпз", "атыраускийнефтеперерабатывающий", "atyraurefinery"],
  },
];

function normalizeEmployer(value: string): string {
  return value
    .toLocaleLowerCase()
    .replace(/ё/g, "е")
    .replace(/[^a-z0-9\u0400-\u04ff]/g, "");
}

function testsForEmployer(employer: string): EmbeddedEmployerTest[] {
  const normalizedEmployer = normalizeEmployer(employer);
  return EMBEDDED_EMPLOYER_TESTS.filter((test) =>
    test.employerAliases.some((alias) =>
      normalizedEmployer.includes(normalizeEmployer(alias)),
    ),
  );
}

/** Evidence-review view used inside the analysis workflow. */
export function VacancyEvidenceScreen({
  reloadDashboard,
  occupationCode,
  onOccupationCodeChange,
  region,
  showOccupationFilter = true,
}: ScreenProps & {
  occupationCode?: string;
  onOccupationCodeChange?: (code: string) => void;
  region?: string;
  showOccupationFilter?: boolean;
}) {
  const { t, lang } = useI18n();
  const [error, setError] = useState<unknown>(null);
  const [filter, setFilter] = useState<"all" | "counted" | "excluded" | "flagged">("all");
  const [localOccupationCode, setLocalOccupationCode] = useState("");
  const selectedOccupation = occupationCode ?? localOccupationCode;

  const listing = useAsync<Listing>(() => {
    const params = new URLSearchParams({ lang });
    if (selectedOccupation) params.set("occupation_code", selectedOccupation);
    if (region) params.set("region", region);
    return api.get<Listing>(`/vacancies?${params}`);
  }, [lang, selectedOccupation, region]);

  const setOccupation = (code: string) => {
    if (onOccupationCodeChange) onOccupationCodeChange(code);
    else setLocalOccupationCode(code);
  };

  const setRelevance = (v: Vacancy, relevant: boolean) =>
    api
      .post(`/vacancies/${v.id}/relevance`, {
        relevant,
        reason: t(relevant ? "vacancies.marked_relevant" : "vacancies.marked_irrelevant"),
      })
      .then(() => {
        listing.reload();
        reloadDashboard();
      })
      .catch(setError);

  return (
    <div className="space-y-4">
      {error != null && <ErrorBox error={error} onRetry={() => setError(null)} />}

      <Async state={listing} onRetry={listing.reload}>
        {(data) => {
          const items = data.items.filter((v) =>
            filter === "counted"
              ? !v.excluded_from_counts
              : filter === "excluded"
                ? v.excluded_from_counts
                : filter === "flagged"
                  ? v.inclusivity_flags.length > 0
                  : true,
          );
          const exportParams = new URLSearchParams();
          if (selectedOccupation) exportParams.set("occupation_code", selectedOccupation);
          if (region) exportParams.set("region", region);
          const exportUrl = api.downloadUrl(
            `/vacancies/export.csv${exportParams.size ? `?${exportParams}` : ""}`,
          );
          return (
            <>
              <dl className="grid gap-3 sm:grid-cols-3 lg:grid-cols-5">
                {(
                  [
                    [t("vacancies.total", "Total"), data.summary.total],
                    [t("vacancies.counted", "Counted"), data.summary.counted],
                    [t("vacancies.duplicate", "Duplicates"), data.summary.duplicates],
                    [t("vacancies.irrelevant", "Irrelevant"), data.summary.irrelevant],
                    [t("vacancies.unique_employers"), data.summary.unique_employers],
                  ] as const
                ).map(([label, value]) => (
                  <div key={label} className="rounded-md border border-line bg-white p-3">
                    <dt className="label">{label}</dt>
                    <dd className="text-xl font-semibold tabular-nums">{value}</dd>
                  </div>
                ))}
              </dl>

              <div className="flex flex-wrap items-end justify-between gap-3">
                <div className="flex flex-wrap items-end gap-3">
                  {showOccupationFilter && (
                    <label className="block min-w-56 text-sm">
                      <span className="label">{t("vacancies.occupation", "Occupation")}</span>
                      <select
                        className="input mt-1"
                        value={selectedOccupation}
                        onChange={(event) => setOccupation(event.target.value)}
                      >
                        <option value="">{t("vacancies.all_occupations", "All occupations")}</option>
                        {data.occupations.map((occupation) => (
                          <option key={`${occupation.code}:${occupation.name}`} value={occupation.code}>
                            {occupation.name}
                          </option>
                        ))}
                      </select>
                    </label>
                  )}
                  <div className="flex flex-wrap gap-1" role="group" aria-label="filter">
                    {(["all", "counted", "excluded", "flagged"] as const).map((f) => (
                      <button
                        key={f}
                        type="button"
                        className={`btn ${filter === f ? "btn-primary" : ""}`}
                        aria-pressed={filter === f}
                        onClick={() => setFilter(f)}
                      >
                        {t(`vacancies.${f}`, f)}
                      </button>
                    ))}
                  </div>
                </div>
                <a className="btn" href={exportUrl}>
                  {t("vacancies.export_evidence", "Export vacancy evidence (CSV)")}
                </a>
              </div>

              <ul className="space-y-3">
                {items.map((v) => (
                  <li key={v.id}>
                    <article className="card p-4">
                      <header className="flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <h3 className="text-sm font-semibold text-ink">{v.title}</h3>
                          {v.occupation_name && (
                            <p className="text-xs font-medium text-brand-dark">
                              {v.occupation_name}{v.occupation_code ? ` · ${v.occupation_code}` : ""}
                            </p>
                          )}
                          <p className="text-xs text-ink-soft">
                            {v.employer} · {v.region} · {v.date_posted} · {v.experience}
                            {v.required_level ? ` · ${t(`levels.${v.required_level}`, v.required_level)}` : ""}
                          </p>
                        </div>
                        <div className="flex flex-wrap items-center gap-1">
                          {v.is_sample && <SampleTag />}
                          <Badge tone={v.relevant ? "good" : "bad"} icon={v.relevant ? "✓" : "✕"}>
                            {v.relevant ? t("vacancies.relevant") : t("vacancies.irrelevant")}
                          </Badge>
                          {v.duplicate_of_id && (
                            <Badge tone="warn" icon="◆">
                              {t("vacancies.duplicate")} → #{v.duplicate_of_id}
                            </Badge>
                          )}
                          {v.relevance_override && <Badge tone="brand">методист</Badge>}
                        </div>
                      </header>

                      {v.relevance_reason && (
                        <p className="mt-2 text-xs text-ink-soft">
                          <strong>{t("common.reason")}:</strong> {v.relevance_reason}
                        </p>
                      )}
                      {v.duplicate_reason && (
                        <p className="mt-1 text-xs text-warn">◆ {v.duplicate_reason}</p>
                      )}

                      <ul className="mt-2 flex flex-wrap gap-1">
                        {v.skills.map((s, i) => (
                          <li key={i}>
                            <Badge tone={s.quote_verified ? "brand" : "neutral"}>
                              {s.skill?.name ?? s.raw_name}
                              {s.level ? ` · ${s.level}` : ""}
                              {s.quote_verified ? " ✓" : " (нет цитаты)"}
                            </Badge>
                          </li>
                        ))}
                      </ul>

                      {v.skills.some((s) => s.quote) && (
                        <details className="mt-2 text-sm">
                          <summary className="cursor-pointer text-brand-dark">
                            {t("vacancies.source_quote")}
                          </summary>
                          <ul className="mt-1 space-y-1">
                            {v.skills
                              .filter((s) => s.quote)
                              .map((s, i) => (
                                <li key={i} className="rounded border border-line bg-paper p-2 text-xs">
                                  <blockquote lang={s.quote_language ?? undefined} className="italic">
                                    «{s.quote}»
                                  </blockquote>
                                </li>
                              ))}
                          </ul>
                        </details>
                      )}

                      {v.inclusivity_flags.length > 0 && (
                        <div className="mt-2 rounded border border-warn bg-warn-light p-2 text-xs text-warn">
                          ⚠ {t("vacancies.inclusivity_flag")}
                          <ul className="ml-4 list-disc">
                            {v.inclusivity_flags.map((f, i) => (
                              <li key={i}>
                                <strong>{f.code}</strong>: «{f.fragment}»
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}

                      <div className="mt-3 flex gap-2">
                        <button
                          type="button"
                          className="btn btn-good"
                          disabled={v.relevant}
                          onClick={() => setRelevance(v, true)}
                        >
                          ✓ {t("vacancies.relevant")}
                        </button>
                        <button
                          type="button"
                          className="btn btn-bad"
                          disabled={!v.relevant}
                          onClick={() => setRelevance(v, false)}
                        >
                          ✕ {t("vacancies.irrelevant")}
                        </button>
                        {v.source_url && (
                          <a className="btn" href={v.source_url} target="_blank" rel="noreferrer">
                            ↗ источник
                          </a>
                        )}
                      </div>
                    </article>
                  </li>
                ))}
              </ul>
            </>
          );
        }}
      </Async>
    </div>
  );
}

/** Published-vacancy view used by the Vacancies navigation destination. */
export default function VacanciesScreen(_: ScreenProps) {
  const { t, lang } = useI18n();
  const [search, setSearch] = useState("");
  const [region, setRegion] = useState("");
  const [experience, setExperience] = useState("");
  const [testAvailability, setTestAvailability] = useState<"all" | "with-tests" | "without-tests">("all");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [activeTestId, setActiveTestId] = useState<string | null>(null);

  const listing = useAsync<Listing>(
    () => api.get<Listing>(`/vacancies?lang=${lang}`),
    [lang],
  );

  return (
    <div className="space-y-5">
      <section>
        <h1 className="text-xl font-semibold text-ink">
          {t("vacancies.page_title", "Vacancies")}
        </h1>
        <p className="mt-1 text-sm text-ink-soft">
          {t(
            "vacancies.page_intro",
            "Browse employer vacancies and open a role to see its details and required skills.",
          )}
        </p>
        <div className="mt-4 grid gap-2 rounded-2xl border border-line bg-white p-3 shadow-sm md:grid-cols-[minmax(12rem,1fr)_minmax(10rem,0.65fr)_minmax(10rem,0.65fr)_minmax(11rem,0.75fr)]">
          <input
            type="search"
            className="input min-w-0"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder={t("vacancies.search_roles", "Search title, company, or skill")}
            aria-label={t("vacancies.search_roles", "Search title, company, or skill")}
          />
          <Async state={listing} onRetry={listing.reload}>
            {(data) => {
              const regions = [...new Set(data.items.map((vacancy) => vacancy.region).filter(
                (value): value is string => Boolean(value),
              ))].sort((a, b) => a.localeCompare(b, lang));
              const experiences = [...new Set(data.items.map((vacancy) => vacancy.experience).filter(
                (value): value is string => Boolean(value),
              ))].sort((a, b) => a.localeCompare(b, lang));
              const query = search.trim().toLocaleLowerCase(lang);
              const filtered = data.items.filter((vacancy) => {
                if (region && vacancy.region !== region) return false;
                if (experience && vacancy.experience !== experience) return false;
                const hasTests = testsForEmployer(vacancy.employer).length > 0;
                if (testAvailability === "with-tests" && !hasTests) return false;
                if (testAvailability === "without-tests" && hasTests) return false;
                if (!query) return true;
                const searchable = [
                  vacancy.title,
                  vacancy.employer,
                  vacancy.region,
                  vacancy.occupation_name,
                  vacancy.raw_text,
                  ...vacancy.skills.map((skill) => skill.skill?.name ?? skill.raw_name),
                ]
                  .filter(Boolean)
                  .join(" ")
                  .toLocaleLowerCase(lang);
                return searchable.includes(query);
              });
              const selected =
                filtered.find((vacancy) => vacancy.id === selectedId) ?? filtered[0] ?? null;
              const selectedTests = selected ? testsForEmployer(selected.employer) : [];
              const activeTest = selectedTests.find((test) => test.id === activeTestId) ?? null;

              return (
                <>
                  <select
                    className="input min-w-0"
                    value={region}
                    onChange={(event) => setRegion(event.target.value)}
                    aria-label={t("vacancies.location", "Location")}
                  >
                    <option value="">{t("vacancies.all_locations", "All locations")}</option>
                    {regions.map((value) => (
                      <option key={value} value={value}>{value}</option>
                    ))}
                  </select>
                  <select
                    className="input min-w-0"
                    value={experience}
                    onChange={(event) => setExperience(event.target.value)}
                    aria-label={t("vacancies.experience", "Experience")}
                  >
                    <option value="">{t("vacancies.all_experience", "All experience levels")}</option>
                    {experiences.map((value) => (
                      <option key={value} value={value}>{value}</option>
                    ))}
                  </select>
                  <select
                    className="input min-w-0"
                    value={testAvailability}
                    onChange={(event) => {
                      const value = event.target.value;
                      if (value === "all" || value === "with-tests" || value === "without-tests") {
                        setTestAvailability(value);
                      }
                    }}
                    aria-label={t("vacancies.test_availability", "Employer tests")}
                  >
                    <option value="all">
                      {t("vacancies.all_employers", "All companies")}
                    </option>
                    <option value="with-tests">
                      {t("vacancies.employers_with_tests", "Companies with tests")}
                    </option>
                    <option value="without-tests">
                      {t("vacancies.employers_without_tests", "Companies without tests")}
                    </option>
                  </select>

                  <div className={`grid items-start gap-5 md:col-span-4 ${selected ? "xl:grid-cols-[minmax(0,1fr)_26rem]" : ""}`}>
                    <section>
                      <p className="mb-3 text-sm text-ink-soft">
                        {t("vacancies.showing", "Showing")} {filtered.length}{" "}
                        {t("vacancies.vacancies_count", "vacancies")}
                      </p>
                      {filtered.length ? (
                        <ul className="grid gap-3">
                          {filtered.map((vacancy) => {
                            const skills = [...new Set(vacancy.skills.map(
                              (skill) => skill.skill?.name ?? skill.raw_name,
                            ).filter(Boolean))];
                            const employerTests = testsForEmployer(vacancy.employer);
                            const active = selected?.id === vacancy.id;
                            return (
                              <li key={vacancy.id}>
                                <button
                                  type="button"
                                  onClick={() => {
                                    setSelectedId(vacancy.id);
                                    setActiveTestId(null);
                                  }}
                                  aria-pressed={active}
                                  className={`w-full rounded-2xl border p-4 text-left transition-colors ${
                                    active
                                      ? "border-brand bg-white ring-1 ring-brand/10"
                                      : "border-line bg-white hover:border-brand/60"
                                  }`}
                                >
                                  <div className="flex items-start justify-between gap-3">
                                    <div className="min-w-0">
                                      <p className="text-xs font-medium text-ink-soft">
                                        {[vacancy.employer, vacancy.region].filter(Boolean).join(" · ")}
                                      </p>
                                      <h2 className="mt-1 text-base font-semibold text-ink">
                                        {vacancy.title}
                                      </h2>
                                    </div>
                                    {vacancy.experience && (
                                      <div className="flex shrink-0 flex-col items-end gap-1">
                                        <span className="rounded-full border border-line bg-paper px-2.5 py-1 text-[11px] font-semibold text-ink-soft">
                                          {vacancy.experience}
                                        </span>
                                        {employerTests.length > 0 && (
                                          <span className="rounded-full bg-brand-light px-2.5 py-1 text-[11px] font-semibold text-brand-dark">
                                            {t("vacancies.linked_tests", "Linked tests: {count}").replace(
                                              "{count}",
                                              String(employerTests.length),
                                            )}
                                          </span>
                                        )}
                                      </div>
                                    )}
                                  </div>
                                  {!vacancy.experience && employerTests.length > 0 && (
                                    <span className="mt-2 inline-flex rounded-full bg-brand-light px-2.5 py-1 text-[11px] font-semibold text-brand-dark">
                                      {t("vacancies.linked_tests", "Linked tests: {count}").replace(
                                        "{count}",
                                        String(employerTests.length),
                                      )}
                                    </span>
                                  )}
                                  {vacancy.raw_text && (
                                    <p className="mt-3 line-clamp-2 text-xs text-ink-soft">
                                      {vacancy.raw_text}
                                    </p>
                                  )}
                                  {skills.length > 0 && (
                                    <ul className="mt-3 flex flex-wrap gap-1.5">
                                      {skills.slice(0, 5).map((skill) => (
                                        <li
                                          key={skill}
                                          className="rounded-full bg-brand-light px-2 py-1 text-[11px] font-semibold text-brand-dark"
                                        >
                                          {skill}
                                        </li>
                                      ))}
                                    </ul>
                                  )}
                                </button>
                              </li>
                            );
                          })}
                        </ul>
                      ) : (
                        <p className="rounded-2xl border border-line bg-white p-8 text-center text-sm text-ink-soft">
                          {t("vacancies.no_results", "No vacancies match these filters.")}
                        </p>
                      )}
                    </section>

                    {selected && (
                      <aside className="rounded-2xl border border-line bg-white p-5 shadow-sm xl:sticky xl:top-5">
                        <p className="text-xs font-semibold uppercase tracking-wide text-brand-dark">
                          {selected.employer}
                        </p>
                        <h2 className="mt-1 text-xl font-semibold text-ink">{selected.title}</h2>

                        <dl className="mt-5 grid grid-cols-2 gap-3">
                          <div className="rounded-xl border border-line bg-paper p-3">
                            <dt className="text-xs text-ink-soft">
                              {t("vacancies.location", "Location")}
                            </dt>
                            <dd className="mt-1 text-sm font-medium text-ink">
                              {selected.region || "—"}
                            </dd>
                          </div>
                          <div className="rounded-xl border border-line bg-paper p-3">
                            <dt className="text-xs text-ink-soft">
                              {t("vacancies.experience", "Experience")}
                            </dt>
                            <dd className="mt-1 text-sm font-medium text-ink">
                              {selected.experience || "—"}
                            </dd>
                          </div>
                        </dl>

                        <section className="mt-5">
                          <h3 className="text-sm font-semibold text-ink">
                            {t("vacancies.description", "Job description")}
                          </h3>
                          <p className="mt-2 whitespace-pre-line text-sm leading-6 text-ink-soft">
                            {selected.raw_text || t(
                              "vacancies.description_unavailable",
                              "No description was provided for this vacancy.",
                            )}
                          </p>
                        </section>

                        {selected.skills.length > 0 && (
                          <section className="mt-5 border-t border-line pt-4">
                            <h3 className="text-sm font-semibold text-ink">
                              {t("vacancies.required_skills", "Required skills")}
                            </h3>
                            <ul className="mt-3 flex flex-wrap gap-2">
                              {selected.skills.map((skill, index) => (
                                <li
                                  key={`${skill.raw_name}-${index}`}
                                  className="rounded-lg border border-line bg-white px-3 py-1.5 text-xs font-medium text-ink"
                                >
                                  {skill.skill?.name ?? skill.raw_name}
                                </li>
                              ))}
                            </ul>
                          </section>
                        )}

                        <section className="mt-5 border-t border-line pt-4">
                          <h3 className="text-sm font-semibold text-ink">
                            {t("tests.linked_tests", "Employer tests")}
                          </h3>
                          {selectedTests.length > 0 ? (
                            <div className="mt-3 space-y-2">
                              {selectedTests.map((test) => (
                                <button
                                  key={test.id}
                                  type="button"
                                  className={`w-full rounded-xl border px-3 py-2.5 text-left text-sm font-medium transition-colors ${
                                    activeTestId === test.id
                                      ? "border-brand bg-brand-light text-brand-dark"
                                      : "border-line bg-white text-ink hover:border-brand/60"
                                  }`}
                                  aria-expanded={activeTestId === test.id}
                                  onClick={() =>
                                    setActiveTestId((current) =>
                                      current === test.id ? null : test.id,
                                    )
                                  }
                                >
                                  {t(test.titleKey)}
                                </button>
                              ))}
                              {activeTest && (
                                <iframe
                                  key={activeTest.id}
                                  title={t(activeTest.titleKey)}
                                  src={activeTest.assetPath}
                                  loading="lazy"
                                  className="mt-3 h-[34rem] w-full rounded-xl border border-line bg-paper"
                                />
                              )}
                            </div>
                          ) : (
                            <p className="mt-2 text-sm text-ink-soft">
                              {t("tests.no_linked_tests", "No tests are linked to this company.")}
                            </p>
                          )}
                        </section>

                        {selected.source_url && (
                          <a
                            className="btn mt-5"
                            href={selected.source_url}
                            target="_blank"
                            rel="noreferrer"
                          >
                            ↗ {t("vacancies.open_source", "Open original vacancy")}
                          </a>
                        )}
                      </aside>
                    )}
                  </div>
                </>
              );
            }}
          </Async>
        </div>
      </section>
    </div>
  );
}
