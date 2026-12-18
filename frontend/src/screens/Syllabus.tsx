/** Screen 2 - Syllabus: upload, preview, correct the extraction, lock topics. */
import { useRef, useState } from "react";

import { api, type Module, type Syllabus } from "../api";
import type { ScreenProps } from "../App";
import { useI18n } from "../i18n";
import { Async, Badge, Card, ErrorBox, SampleTag, useAsync } from "../ui";

interface SpecialtyCandidate {
  specialty_id: number;
  code: string;
  name: string;
  score: number;
  name_hits: string[];
  skill_hits: string[];
}

/** How the specialty was arrived at when the methodist named none. */
interface SpecialtyMatch {
  chosen: SpecialtyCandidate | null;
  confident: boolean;
  min_score: number;
  alternatives: SpecialtyCandidate[];
}

interface UploadResponse {
  syllabus: Syllabus;
  warnings: string[];
  needs_confirmation: boolean;
  note: string;
  specialty_match: SpecialtyMatch | null;
}

interface CatalogRow {
  id: number;
  code: string;
  name_en: string;
  name_ru: string;
  name_kk: string;
}

/** Keys for outcome rows the methodist adds before the syllabus is saved. */
let oiCounter = 0;
function oiSeed(): number {
  oiCounter += 1;
  return oiCounter;
}

/** Region and specialty are data rows, so their names follow the interface language. */
function rowName(row: CatalogRow, lang: string): string {
  if (lang === "kk") return row.name_kk;
  if (lang === "en") return row.name_en;
  return row.name_ru;
}

export default function SyllabusScreen({
  syllabusId,
  reloadDashboard,
  initialScope = { regionId: "", specialtyId: "" },
}: ScreenProps & { initialScope?: { regionId: string; specialtyId: string } }) {
  const { t, lang } = useI18n();
  const fileRef = useRef<HTMLInputElement>(null);
  const [regionId, setRegionId] = useState(initialScope.regionId);
  const [specialtyId, setSpecialtyId] = useState(initialScope.specialtyId);
  const [draft, setDraft] = useState<Syllabus | null>(null);
  // What the parser could not read out of the upload. Shown above the review,
  // because an extraction that found nothing used to look like a normal one.
  const [warnings, setWarnings] = useState<string[]>([]);
  const [specialtyMatch, setSpecialtyMatch] = useState<SpecialtyMatch | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const syllabus = useAsync<Syllabus | null>(
    () => (syllabusId ? api.get<Syllabus>(`/syllabi/${syllabusId}`) : Promise.resolve(null)),
    [syllabusId],
  );
  const regions = useAsync<CatalogRow[]>(() => api.get<CatalogRow[]>("/regions"), []);
  const specialties = useAsync<CatalogRow[]>(() => api.get<CatalogRow[]>("/specialties"), []);
  const preview = useAsync<{ text: string } | null>(
    () => (syllabusId ? api.get(`/syllabi/${syllabusId}/preview`) : Promise.resolve(null)),
    [syllabusId],
  );

  const upload = async () => {
    const file = fileRef.current?.files?.[0];
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("language", lang);
      // Left empty, the backend falls back to the configured default region
      // and specialty - neither is hardcoded anywhere.
      if (regionId) form.append("region_id", regionId);
      if (specialtyId) form.append("specialty_id", specialtyId);
      const body = await api.upload<UploadResponse>("/syllabi/upload", form);
      setDraft(body.syllabus);
      setWarnings(body.warnings ?? []);
      setSpecialtyMatch(body.specialty_match ?? null);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };

  const confirm = async () => {
    if (!draft) return;
    setBusy(true);
    setError(null);
    try {
      await api.post(`/syllabi/${draft.id}/confirm`, {
        title: draft.title,
        language: lang,
        specialty_id: draft.specialty?.id,
        modules: draft.modules.map((m) => ({
          code: m.code,
          title: m.title,
          theory_hours: m.theory_hours,
          practice_hours: m.practice_hours,
          locked: m.locked,
          topics: m.topics.map((x) => ({ title: x.title, hours: x.hours, locked: x.locked })),
          outcomes: m.outcomes.map((o) => ({ text: o.text, level: o.level, locked: o.locked })),
        })),
      });
      setDraft(null);
      setWarnings([]);
      setSpecialtyMatch(null);
      reloadDashboard();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };

  const patchModule = (index: number, patch: Partial<Module>) =>
    setDraft((d) =>
      d
        ? { ...d, modules: d.modules.map((m, i) => (i === index ? { ...m, ...patch } : m)) }
        : d,
    );

  const toggleLock = (topicId: number, locked: boolean) =>
    api
      .post(`/syllabi/${syllabusId}/topics/${topicId}/lock`, { locked })
      .then(() => syllabus.reload())
      .catch(setError);

  return (
    <div className="space-y-4">
      {error != null && <ErrorBox error={error} onRetry={() => setError(null)} />}

      <Card title={t("nav.syllabus")}>
        <div className="flex flex-wrap items-end gap-3">
          <label className="text-sm">
            <span className="label">{t("common.file")} — DOCX / PDF</span>
            <input
              ref={fileRef}
              type="file"
              accept=".docx,.pdf,.txt"
              className="input mt-1"
              aria-describedby="upload-hint"
            />
          </label>
          <label className="text-sm">
            <span className="label">{t("common.region")}</span>
            <select
              className="input mt-1"
              value={regionId}
              onChange={(e) => setRegionId(e.target.value)}
            >
              <option value="">{t("common.default", "—")}</option>
              {(regions.data ?? []).map((r) => (
                <option key={r.id} value={r.id}>
                  {rowName(r, lang)}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm">
            <span className="label">{t("common.specialty")}</span>
            <select
              className="input mt-1"
              value={specialtyId}
              onChange={(e) => setSpecialtyId(e.target.value)}
            >
              <option value="">{t("common.default", "—")}</option>
              {(specialties.data ?? []).map((sp) => (
                <option key={sp.id} value={sp.id}>
                  {rowName(sp, lang)}
                </option>
              ))}
            </select>
          </label>
          <button type="button" className="btn btn-primary" onClick={upload} disabled={busy}>
            ⭱ {busy ? t("common.loading") : t("common.upload")}
          </button>
        </div>
        <p id="upload-hint" className="mt-2 text-xs text-ink-soft">
          ⓘ {t("common.upload_hint")}
        </p>
      </Card>

      {draft && (
        <Card
          title={`${t("common.edit", "Correct the extraction")} — ${draft.source_filename ?? ""}`}
          action={<Badge tone="warn">⚠ {t("syllabus.needs_confirmation")}</Badge>}
        >
          <div className="space-y-3">
            {specialtyMatch?.chosen != null && (
              <div className="rounded-md border border-line p-3 text-sm" role="status">
                <p>
                  <span className="label">{t("syllabus.specialty_match")}:</span>{" "}
                  <strong>{specialtyMatch.chosen.name}</strong>{" "}
                  <span className="text-ink-soft">
                    ({t("syllabus.specialty_score")} {specialtyMatch.chosen.score}/100)
                  </span>
                </p>
                <p className="mt-1 text-xs text-ink-soft">
                  {t("syllabus.specialty_why")}:{" "}
                  {[...specialtyMatch.chosen.name_hits, ...specialtyMatch.chosen.skill_hits]
                    .slice(0, 6)
                    .join(", ")}
                </p>
                {specialtyMatch.alternatives.length > 0 && (
                  <p className="mt-1 text-xs text-ink-soft">
                    {t("syllabus.specialty_alternatives")}:{" "}
                    {specialtyMatch.alternatives
                      .map((a) => `${a.name} (${a.score})`)
                      .join(" · ")}
                  </p>
                )}
                <label className="mt-2 block text-sm">
                  <span className="label">{t("common.specialty")}</span>
                  <select
                    className="input mt-1"
                    value={draft.specialty?.id ?? ""}
                    onChange={(e) =>
                      setDraft((d) =>
                        d
                          ? {
                              ...d,
                              specialty:
                                (specialties.data ?? []).find(
                                  (sp) => String(sp.id) === e.target.value,
                                ) ?? d.specialty,
                            }
                          : d,
                      )
                    }
                  >
                    {(specialties.data ?? []).map((sp) => (
                      <option key={sp.id} value={sp.id}>
                        {rowName(sp, lang)}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
            )}
            {warnings.length > 0 && (
              <div
                className="rounded-md border border-warn bg-warn-light p-3 text-sm"
                role="status"
              >
                <p className="font-semibold">⚠ {t("syllabus.extraction_warnings")}</p>
                <ul className="mt-1 list-disc space-y-1 pl-5">
                  {warnings.map((code) => (
                    <li key={code}>{t(`syllabus.${code}`, code)}</li>
                  ))}
                </ul>
                {draft.declared_total_hours > 0 && (
                  <p className="mt-2">
                    {t("syllabus.declared_hours")}: {draft.declared_total_hours}{" "}
                    {t("common.hours")} · {t("syllabus.parsed_hours")}: {draft.total_hours}{" "}
                    {t("common.hours")}
                  </p>
                )}
              </div>
            )}
            {draft.modules.length === 0 && (
              <p className="text-sm text-ink-soft">{t("syllabus.no_modules_found")}</p>
            )}
            {draft.modules.map((m, i) => (
              <fieldset key={i} className="rounded-md border border-line p-3">
                <legend className="label px-1">{m.code ?? `#${i + 1}`}</legend>
                <label className="mb-3 flex items-center gap-2 text-sm font-medium">
                  <input
                    type="checkbox"
                    checked={m.locked}
                    onChange={(e) => patchModule(i, { locked: e.target.checked })}
                  />
                  {m.locked ? "Защищённый модуль — нельзя изменять" : "Редактируемый модуль — можно предлагать изменения"}
                </label>
                <label className="block text-sm">
                  <span className="label">{t("syllabus.module")}</span>
                  <input
                    className="input mt-1"
                    value={m.title}
                    disabled={m.locked}
                    onChange={(e) => patchModule(i, { title: e.target.value })}
                  />
                </label>
                <div className="mt-2 flex gap-2">
                  <label className="text-sm">
                    <span className="label">{t("common.theory")}</span>
                    <input
                      type="number"
                      min={0}
                      className="input mt-1"
                      value={m.theory_hours}
                      disabled={m.locked}
                      onChange={(e) => patchModule(i, { theory_hours: Number(e.target.value) })}
                    />
                  </label>
                  <label className="text-sm">
                    <span className="label">{t("common.practice")}</span>
                    <input
                      type="number"
                      min={0}
                      className="input mt-1"
                      value={m.practice_hours}
                      disabled={m.locked}
                      onChange={(e) => patchModule(i, { practice_hours: Number(e.target.value) })}
                    />
                  </label>
                </div>
                <p className="label mt-3">{t("syllabus.topic")}</p>
                <ul className="mt-1 space-y-1 text-sm">
                  {m.topics.map((topic, ti) => (
                    <li key={ti} className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        checked={topic.locked}
                        aria-label={topic.locked ? "Разблокировать тему" : "Защитить тему"}
                        onChange={(e) =>
                          patchModule(i, {
                            topics: m.topics.map((x, k) =>
                              k === ti ? { ...x, locked: e.target.checked } : x,
                            ),
                          })
                        }
                      />
                      <input
                        className="input"
                        value={topic.title}
                        disabled={topic.locked}
                        aria-label={`${t("syllabus.topic")} ${ti + 1}`}
                        onChange={(e) =>
                          patchModule(i, {
                            topics: m.topics.map((x, k) =>
                              k === ti ? { ...x, title: e.target.value } : x,
                            ),
                          })
                        }
                      />
                      <input
                        type="number"
                        min={0}
                        className="input w-24"
                        value={topic.hours}
                        disabled={topic.locked}
                        aria-label={t("common.hours")}
                        onChange={(e) =>
                          patchModule(i, {
                            topics: m.topics.map((x, k) =>
                              k === ti ? { ...x, hours: Number(e.target.value) } : x,
                            ),
                          })
                        }
                      />
                    </li>
                  ))}
                </ul>

                <p className="label mt-3">{t("syllabus.outcome")}</p>
                <ul className="mt-1 space-y-1 text-sm">
                  {m.outcomes.map((outcome, oi) => (
                    <li key={oi} className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        checked={outcome.locked}
                        aria-label={outcome.locked ? "Разблокировать результат" : "Защитить результат"}
                        onChange={(e) =>
                          patchModule(i, {
                            outcomes: m.outcomes.map((x, k) =>
                              k === oi ? { ...x, locked: e.target.checked } : x,
                            ),
                          })
                        }
                      />
                      <input
                        className="input"
                        value={outcome.text}
                        disabled={outcome.locked}
                        aria-label={`${t("syllabus.outcome")} ${oi + 1}`}
                        onChange={(e) =>
                          patchModule(i, {
                            outcomes: m.outcomes.map((x, k) =>
                              k === oi ? { ...x, text: e.target.value } : x,
                            ),
                          })
                        }
                      />
                      <button
                        type="button"
                        className="btn"
                        aria-label={`${t("common.reject")} — ${t("syllabus.outcome")} ${oi + 1}`}
                        onClick={() =>
                          patchModule(i, { outcomes: m.outcomes.filter((_, k) => k !== oi) })
                        }
                      >
                        ✕
                      </button>
                    </li>
                  ))}
                </ul>
                {m.outcomes.length === 0 && (
                  <p className="mt-2 text-xs text-ink-soft">⚠ {t("syllabus.no_outcomes")}</p>
                )}
                <button
                  type="button"
                  className="btn mt-2"
                  onClick={() =>
                    patchModule(i, {
                      outcomes: [
                        ...m.outcomes,
                        { id: -Date.now() - oiSeed(), text: "", level: null, locked: false },
                      ],
                    })
                  }
                >
                  + {t("syllabus.add_outcome")}
                </button>
              </fieldset>
            ))}
            <div className="flex gap-2">
              <button
                type="button"
                className="btn btn-primary"
                onClick={confirm}
                disabled={busy || draft.modules.length === 0}
                title={draft.modules.length === 0 ? t("syllabus.no_modules_found") : undefined}
              >
                ✓ {t("common.save")}
              </button>
              <button
                type="button"
                className="btn"
                onClick={() => {
                  setDraft(null);
                  setWarnings([]);
                  setSpecialtyMatch(null);
                }}
              >
                {t("common.cancel")}
              </button>
            </div>
          </div>
        </Card>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title={t("nav.syllabus")}>
          <Async state={syllabus} onRetry={syllabus.reload}>
            {(s) =>
              s ? (
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-sm font-semibold">{s.title}</h3>
                    {s.is_sample && <SampleTag />}
                    <Badge tone={s.extraction_confirmed ? "good" : "warn"}>
                      {s.extraction_confirmed
                        ? `✓ ${t("syllabus.confirmed")}`
                        : `⚠ ${t("syllabus.needs_confirmation")}`}
                    </Badge>
                  </div>
                  {s.modules.map((m) => (
                    <div key={m.id} className="rounded-md border border-line p-3">
                      <h4 className="text-sm font-semibold">
                        {m.code} {m.title}
                      </h4>
                      <p className="text-xs text-ink-soft">
                        {m.total_hours} {t("common.hours")}
                      </p>
                      <ul className="mt-2 space-y-1 text-sm">
                        {m.topics.map((topic) => (
                          <li key={topic.id} className="flex items-center justify-between gap-2">
                            <span>{topic.title}</span>
                            <span className="flex items-center gap-2">
                              <span className="tabular-nums text-ink-faint">{topic.hours} ч</span>
                              <button
                                type="button"
                                className="btn px-2 py-0.5 text-xs"
                                aria-pressed={topic.locked}
                                onClick={() => toggleLock(topic.id, !topic.locked)}
                              >
                                {topic.locked ? `🔒 ${t("common.locked")}` : `🔓 ${t("common.unlock")}`}
                              </button>
                            </span>
                          </li>
                        ))}
                      </ul>
                      <ul className="mt-2 list-disc pl-5 text-xs text-ink-soft">
                        {m.outcomes.map((o) => (
                          <li key={o.id}>
                            {o.text} {o.level && <em>({t(`levels.${o.level}`, o.level)})</em>}
                          </li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
              ) : (
                <p>—</p>
              )
            }
          </Async>
        </Card>

        <Card title={t("syllabus.preview")}>
          <Async state={preview} onRetry={preview.reload}>
            {(p) => (
              <pre className="max-h-[32rem] overflow-auto whitespace-pre-wrap rounded bg-paper p-3 text-xs text-ink-soft">
                {p?.text ?? "—"}
              </pre>
            )}
          </Async>
        </Card>
      </div>
    </div>
  );
}
