/** The "Why?" panel: quotes -> skill -> missing outcome -> change. */
import { useEffect, useRef } from "react";

import type { Evidence, Explanation, Quote } from "../api";
import { useI18n } from "../i18n";
import { Badge, confidenceTone, ScoreBar } from "../ui";

function QuoteList({ quotes, heading }: { quotes: Quote[]; heading: string }) {
  const { t } = useI18n();
  if (!quotes.length) return null;
  return (
    <div className="mt-3">
      <h4 className="label">{heading}</h4>
      <ul className="mt-1 space-y-2">
        {quotes.map((q, i) => (
          <li key={i} className="rounded-md border border-line bg-paper p-2 text-sm">
            {/* quotes stay in their original language, never translated */}
            <blockquote lang={q.language ?? undefined} className="italic text-ink">
              «{q.quote}»
            </blockquote>
            <p className="mt-1 text-xs text-ink-soft">
              {q.employer ?? q.mentor ?? q.company}
              {q.date_posted || q.date ? ` · ${q.date_posted ?? q.date}` : ""}
              {q.task_number ? ` · № ${q.task_number}` : ""}
              {q.language ? ` · ${q.language.toUpperCase()}` : ""}
              {q.source_url && (
                <>
                  {" · "}
                  <a className="underline" href={q.source_url} target="_blank" rel="noreferrer">
                    {t("common.source", "source")}
                  </a>
                </>
              )}
            </p>
            {q.note_key && <p className="mt-1 text-xs text-warn">ⓘ {t(q.note_key)}</p>}
          </li>
        ))}
      </ul>
    </div>
  );
}


/** The explanation in sentences, with the fact each one rests on.
 *
 *  The sentences are templated; the model is allowed to reword them and nothing
 *  else, and a guard rejects wording that introduces a number the facts do not
 *  contain. `wording_from` says which of the two the methodist is reading, so an
 *  AI sentence is never mistaken for a computed one. */
export function ExplanationBlock({ explanation }: { explanation: Explanation }) {
  const { t } = useI18n();
  if (!explanation.headline && explanation.why.length === 0) return null;
  const byModel = explanation.wording_from === "model";
  return (
    <section className="rounded-xl border border-line bg-paper p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h4 className="text-sm font-semibold text-ink">{explanation.headline}</h4>
        <Badge tone={byModel ? "warn" : "brand"}>
          {byModel
            ? `✨ ${t("ai.wording_model", "Wording by AI, facts from the evidence")}`
            : `∑ ${t("ai.by_rules", "Calculated by rules")}`}
        </Badge>
      </div>
      {explanation.paragraph && (
        <p className="mt-2 text-sm text-ink-soft">{explanation.paragraph}</p>
      )}
      <ul className="mt-2 space-y-1 text-sm text-ink-soft">
        {explanation.why.map((point, i) => (
          <li key={i} className="flex flex-wrap items-baseline gap-2">
            <span>{point.text}</span>
            {point.fact && (
              <code className="rounded bg-white px-1.5 py-0.5 text-xs text-ink-faint">
                {point.fact}
              </code>
            )}
          </li>
        ))}
      </ul>
      {explanation.what_does_not_change.length > 0 && (
        <p className="mt-2 text-xs text-ink-soft">
          {t("ai.unchanged", "Unchanged")}: {explanation.what_does_not_change.join("; ")}
        </p>
      )}
      {(explanation.warnings ?? []).map((w, i) => (
        <p key={i} className="mt-2 text-xs text-warn">
          ⓘ {w.message}
        </p>
      ))}
    </section>
  );
}

export default function WhyPanel({
  evidence,
  onClose,
}: {
  evidence: Evidence;
  onClose: () => void;
}) {
  const { t } = useI18n();
  const ref = useRef<HTMLDivElement>(null);
  const c = evidence.confidence;

  useEffect(() => {
    ref.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div
      ref={ref}
      tabIndex={-1}
      role="region"
      aria-label={t("common.why", "Why?")}
      className="mt-3 rounded-md border border-brand bg-white p-4"
    >
      <div className="flex items-start justify-between gap-3">
        <h3 className="text-sm font-semibold text-ink">
          {t("common.why", "Why?")} — {evidence.skill.name_ru}
        </h3>
        <button type="button" className="btn px-2 py-1" onClick={onClose}>
          {t("common.cancel", "Close")} (Esc)
        </button>
      </div>

      {evidence.explanation && (
        <div className="mt-3">
          <ExplanationBlock explanation={evidence.explanation} />
        </div>
      )}

      {/* 1. quotes -> 2. skill -> 3. missing outcome -> 4. change */}
      <ol className="mt-3 space-y-3 text-sm">
        <li>
          <span className="label">1 · {t("vacancies.source_quote", "Source quotes")}</span>
          <QuoteList quotes={evidence.quotes} heading={t("nav.vacancies", "Vacancies")} />
          <QuoteList quotes={evidence.mentor_quotes} heading="Отзывы наставников" />
          <QuoteList quotes={evidence.test_quotes} heading={t("nav.tests", "Employer tests")} />
        </li>

        <li>
          <span className="label">2 · {t("nav.gaps", "Skill")}</span>
          <p className="mt-1">
            <strong>{evidence.skill.name_ru}</strong>{" "}
            <span className="text-ink-soft">
              ({evidence.skill.name_kk} / {evidence.skill.name_en})
            </span>
          </p>
          <p className="mt-1 text-xs text-ink-soft">
            {t("vacancies.unique_employers", "Unique employers")}: {evidence.unique_employers} —{" "}
            {evidence.employer_names.join(", ")}
          </p>
          {evidence.duplicates_excluded.length > 0 && (
            <p className="mt-1 text-xs text-warn">
              ◆ {t("vacancies.duplicate", "Duplicates excluded")}:{" "}
              {evidence.duplicates_excluded.map((d) => `#${d.vacancy_id} ${d.employer}`).join("; ")}
            </p>
          )}
        </li>

        <li>
          <span className="label">3 · {t("gaps.to_add", "Missing outcome")}</span>
          <p className="mt-1">
            {evidence.missing_outcome
              ? "В программе нет результата обучения, покрывающего этот навык."
              : `Покрыто модулем ${evidence.covered_by_module?.code ?? ""}.`}
          </p>
        </li>

        <li>
          <span className="label">4 · {t("common.actions", "Change")}</span>
          <ul className="mt-1 space-y-1">
            {(evidence.changes ?? []).map((ch) => (
              <li key={ch.id} className="flex flex-wrap items-center gap-2">
                <Badge tone={ch.status === "accepted" ? "good" : ch.status === "rejected" ? "bad" : "neutral"}>
                  {ch.status}
                </Badge>
                <span>{ch.title}</span>
                <span className="text-xs text-ink-soft">
                  {ch.level} · {ch.hours} {t("common.hours", "h")}
                </span>
              </li>
            ))}
          </ul>
        </li>
      </ol>

      <div className="mt-4 rounded-md border border-line bg-paper p-3">
        <div className="flex items-center justify-between gap-2">
          <span className="label">{t("scores.confidence", "Confidence")}</span>
          <Badge tone={confidenceTone(c.label)} icon={c.label === "high" ? "●" : c.label === "medium" ? "◐" : "○"}>
            {t(`scores.${c.label}`, c.label)} · {c.total}/100
          </Badge>
        </div>
        <dl className="mt-2 grid gap-2 sm:grid-cols-2">
          <div>
            <ScoreBar
              label={`${t("scores.employers", "Unique employers")} (${c.unique_employers})`}
              value={c.employers_points}
              max={c.max_points.employers}
              tone="brand"
            />
          </div>
          <div>
            <ScoreBar
              label={`${t("scores.recency", "Recency")} (${c.recent_vacancies}/${c.counted_vacancies})`}
              value={c.recency_points}
              max={c.max_points.recency}
              tone="brand"
            />
          </div>
          <div>
            <ScoreBar
              label={`${t("scores.mentor", "Mentors")} (${c.mentor_confirmations})`}
              value={c.mentor_points}
              max={c.max_points.mentor}
              tone="brand"
            />
          </div>
          <div>
            <ScoreBar
              label={`${t("scores.evidence", "Direct quotes")} (${c.direct_quotes})`}
              value={c.evidence_points}
              max={c.max_points.evidence}
              tone="brand"
            />
          </div>
        </dl>
      </div>
    </div>
  );
}
