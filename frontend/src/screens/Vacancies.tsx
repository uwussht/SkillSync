/** Screen 3 - Vacancies and mentor reviews. */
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

/** The listing of vacancies and mentor reviews. */
export default function VacanciesScreen({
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
