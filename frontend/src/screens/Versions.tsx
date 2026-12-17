/** Screen 7 - Version history: who, when, what, why; compare and restore. */
import { useState } from "react";

import { api, type DiffRow, type Version } from "../api";
import type { ScreenProps } from "../App";
import { useI18n } from "../i18n";
import { Async, Badge, Card, ErrorBox, useAsync } from "../ui";

const DIFF_STYLES: Record<string, string> = {
  added: "border-good bg-good-light text-good",
  removed: "border-bad bg-bad-light text-bad",
  changed: "border-warn bg-warn-light text-warn",
  unchanged: "border-line bg-paper text-ink-soft",
};

export default function VersionsScreen({ syllabusId, reloadDashboard }: ScreenProps) {
  const { t, lang } = useI18n();
  const [pair, setPair] = useState<[number | null, number | null]>([null, null]);
  const [diff, setDiff] = useState<DiffRow[] | null>(null);
  const [error, setError] = useState<unknown>(null);

  const versions = useAsync<Version[]>(
    () => (syllabusId ? api.get<Version[]>(`/syllabi/${syllabusId}/versions`) : Promise.resolve([])),
    [syllabusId],
  );

  const compare = () => {
    if (!pair[0] || !pair[1]) return;
    api
      .get<{ diff: DiffRow[] }>(`/syllabi/${syllabusId}/versions/compare/${pair[0]}/${pair[1]}?lang=${lang}`)
      .then((r) => setDiff(r.diff))
      .catch(setError);
  };

  const restore = (id: number) =>
    api
      .post(`/syllabi/${syllabusId}/versions/${id}/restore`, { author: "methodist" })
      .then(() => {
        versions.reload();
        reloadDashboard();
        setDiff(null);
      })
      .catch(setError);

  if (!syllabusId) return <ErrorBox error="Нет учебной программы." />;

  return (
    <div className="space-y-4">
      {error != null && <ErrorBox error={error} onRetry={() => setError(null)} />}

      <Async state={versions} onRetry={versions.reload} isEmpty={(d) => d.length === 0}>
        {(data) => (
          <>
            <Card title={t("versions.compare")}>
              <div className="flex flex-wrap items-end gap-2">
                {[0, 1].map((slot) => (
                  <label key={slot} className="text-sm">
                    <span className="label">{slot === 0 ? "A" : "B"}</span>
                    <select
                      className="input mt-1"
                      value={pair[slot] ?? ""}
                      onChange={(e) =>
                        setPair((p) => {
                          const next = [...p] as [number | null, number | null];
                          next[slot] = Number(e.target.value) || null;
                          return next;
                        })
                      }
                    >
                      <option value="">—</option>
                      {data.map((v) => (
                        <option key={v.id} value={v.id}>
                          v{v.number} · {new Date(v.created_at).toLocaleString()}
                        </option>
                      ))}
                    </select>
                  </label>
                ))}
                <button type="button" className="btn btn-primary" onClick={compare} disabled={!pair[0] || !pair[1]}>
                  {t("versions.compare")}
                </button>
              </div>

              {diff && (
                <ul className="mt-3 space-y-1">
                  {diff.map((row, i) => (
                    <li key={i} className={`flex gap-2 rounded border px-2 py-1 text-sm ${DIFF_STYLES[row.kind]}`}>
                      <span className="shrink-0 text-xs font-semibold uppercase">{row.label}</span>
                      <span className="text-ink">{row.text}</span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            <ol className="space-y-3">
              {data.map((v) => (
                <li key={v.id}>
                  <article className="card p-4">
                    <header className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <h3 className="text-sm font-semibold">
                          v{v.number} — {v.summary || "—"}
                        </h3>
                        <p className="text-xs text-ink-soft">
                          {t("versions.author")}: {v.author} · {t("versions.when")}:{" "}
                          {new Date(v.created_at).toLocaleString()}
                        </p>
                      </div>
                      {v.match_score != null && <Badge tone="brand">{t("scores.match")}: {v.match_score}%</Badge>}
                    </header>
                    <p className="mt-2 text-sm text-ink-soft">
                      <strong>{t("versions.why")}:</strong> {v.reason}
                    </p>
                    {v.changes.length > 0 && (
                      <ul className="mt-2 list-disc pl-5 text-xs text-ink-soft">
                        {v.changes.map((c, i) => (
                          <li key={i}>
                            {c.title}
                            {c.level ? ` · ${c.level}` : ""}
                          </li>
                        ))}
                      </ul>
                    )}
                    <button type="button" className="btn mt-3" onClick={() => restore(v.id)}>
                      ↺ {t("versions.restore")}
                    </button>
                  </article>
                </li>
              ))}
            </ol>
          </>
        )}
      </Async>
    </div>
  );
}
