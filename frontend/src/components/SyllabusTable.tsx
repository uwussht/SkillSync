/** The programme as the template lays it out: one spreadsheet-style table.
 *
 * Steps 5 and 6 are about one document, so they show the document - not a
 * paraphrase of it. What the parser read out of the uploaded DOCX/PDF
 * (sections, topics, hours, learning outcomes) is laid out in the columns the
 * typical programme itself uses, and the AI's suggested additions appear as new
 * rows *in the section they belong to*, marked with their status.
 *
 * Three things this table is careful about:
 *
 * * **It sits in half a screen, beside the suggestions.** So it keeps the
 *   columns the template puts numbers in - total, theory, practice - and
 *   nothing else: learning outcomes get a full-width row under their section,
 *   where the template prints them anyway, instead of a column that squeezes
 *   every other one into a horizontal scrollbar.
 * * **The hours the document declares are not the hours it adds up to.** The
 *   parser keeps both apart on purpose, so the footer shows the sum of the
 *   sections and, underneath, what the document says about itself - flagged
 *   when the two disagree rather than quietly showing one of them.
 * * **Colour never carries the meaning.** Every suggested row also carries the
 *   word for its status and a sign (+ ~ −), so the table reads the same in
 *   greyscale and to a screen reader.
 */
import { Fragment } from "react";

import type { Proposal, Syllabus } from "../api";
import { useI18n } from "../i18n";

export interface SyllabusTableProps {
  syllabus: Syllabus;
  /** Suggested changes, shown as rows inside the section they belong to. */
  proposals?: Proposal[];
  /** Which suggestion the panel beside the table is showing. */
  selectedId?: number | null;
  onSelect?: (proposalId: number) => void;
  /** Hide rejected suggestions (step 5 shows only what is still open). */
  hideRejected?: boolean;
}

const STATUS_STYLE: Record<Proposal["status"], string> = {
  pending: "bg-warn-light text-warn",
  accepted: "bg-good-light text-good",
  rejected: "bg-paper text-ink-faint",
};

const STATUS_SIGN: Record<Proposal["status"], string> = {
  pending: "~",
  accepted: "+",
  rejected: "−",
};

const CELL = "border border-line px-2 py-1 align-top";
const NUM = `${CELL} text-right tabular-nums whitespace-nowrap`;
const COLUMNS = 5;

function sumHours(syllabus: Syllabus) {
  const theory = syllabus.modules.reduce((n, m) => n + (m.theory_hours || 0), 0);
  const practice = syllabus.modules.reduce((n, m) => n + (m.practice_hours || 0), 0);
  return { theory, practice, total: theory + practice };
}

export default function SyllabusTable({
  syllabus,
  proposals = [],
  selectedId = null,
  onSelect,
  hideRejected = false,
}: SyllabusTableProps) {
  const { t } = useI18n();
  const shown = proposals.filter((p) => !(hideRejected && p.status === "rejected"));
  const byModule = new Map<number | null, Proposal[]>();
  shown.forEach((p) => {
    const list = byModule.get(p.module_id) ?? [];
    list.push(p);
    byModule.set(p.module_id, list);
  });
  const sums = sumHours(syllabus);
  const declared = syllabus.declared_total_hours || 0;
  const mismatch = declared > 0 && syllabus.hours_match_declared === false;
  const orphans = shown.filter(
    (p) => p.module_id === null || !syllabus.modules.some((m) => m.id === p.module_id),
  );

  if (syllabus.modules.length === 0) {
    return (
      <p className="rounded-xl border border-dashed border-line p-6 text-center text-sm text-ink-soft">
        {t("table.empty", "The programme has no sections.")}
      </p>
    );
  }

  const proposalRow = (p: Proposal) => {
    const selected = selectedId === p.id;
    const title = p.payload.topic_title || p.title;
    const body = (
      <>
        <span className="font-medium underline decoration-dotted underline-offset-2">
          {title}
        </span>
        {p.payload.learning_outcome && (
          <span className="mt-0.5 block text-xs">{p.payload.learning_outcome}</span>
        )}
      </>
    );
    return (
      <tr key={`p-${p.id}`} className={STATUS_STYLE[p.status]}>
        <th scope="row" className={`${CELL} text-center font-normal`}>
          <span aria-hidden="true">{STATUS_SIGN[p.status]}</span>
          <span className="sr-only">{t(`changes.status_${p.status}`, p.status)}</span>
        </th>
        <td
          className={`${CELL} ${
            selected ? "outline outline-2 -outline-offset-2 outline-brand" : ""
          }`}
        >
          <p className="label mb-0.5">
            {t(`changes.status_${p.status}`, p.status)}
            {p.edited ? ` · ${t("changes.edited", "edited")}` : ""}
          </p>
          {onSelect ? (
            <button
              type="button"
              className="text-left"
              aria-pressed={selected}
              onClick={() => onSelect(p.id)}
            >
              {body}
            </button>
          ) : (
            body
          )}
        </td>
        <td className={NUM}>{p.payload.hours || 0}</td>
        <td className={NUM}>{p.payload.theory_hours || 0}</td>
        <td className={NUM}>{p.payload.practice_hours || 0}</td>
      </tr>
    );
  };

  return (
    <div className="overflow-x-auto rounded-xl border border-line bg-white">
      <table className="w-full border-collapse text-sm">
        <caption className="sr-only">
          {t(
            "table.caption",
            "The programme as the document lays it out, with the suggested additions",
          )}
        </caption>
        <thead className="sticky top-0 z-10 bg-paper text-ink">
          <tr>
            <th scope="col" className={`${CELL} w-10 text-center`}>
              №
            </th>
            <th scope="col" className={`${CELL} text-left`}>
              {t("table.name", "Section / topic")}
            </th>
            <th scope="col" className={`${CELL} w-14 text-right`}>
              {t("table.total", "Total")}
            </th>
            <th scope="col" className={`${CELL} w-14 text-right`}>
              {t("common.theory", "Theory")}
            </th>
            <th scope="col" className={`${CELL} w-14 text-right`}>
              {t("common.practice", "Practice")}
            </th>
          </tr>
        </thead>

        <tbody>
          {syllabus.modules.map((m, mi) => (
            <Fragment key={m.id}>
              <tr className="bg-brand-light/60 font-semibold text-ink">
                <th scope="row" className={`${CELL} text-center`}>
                  {m.code || mi + 1}
                </th>
                <td className={CELL}>
                  {m.title}
                  {m.locked && <span title={t("common.locked")}> 🔒</span>}
                </td>
                <td className={NUM}>{m.total_hours}</td>
                <td className={NUM}>{m.theory_hours}</td>
                <td className={NUM}>{m.practice_hours}</td>
              </tr>

              {m.outcomes.length > 0 && (
                <tr className="bg-brand-light/25">
                  <td className={CELL} />
                  <td className={CELL} colSpan={COLUMNS - 1}>
                    <p className="label mb-1">{t("syllabus.outcome", "Learning outcome")}</p>
                    <ul className="list-disc space-y-0.5 pl-4">
                      {m.outcomes.map((o) => (
                        <li key={o.id}>
                          {o.text}
                          {o.level ? ` (${o.level})` : ""}
                        </li>
                      ))}
                    </ul>
                  </td>
                </tr>
              )}

              {m.topics.map((topic, ti) => (
                <tr key={topic.id} className={ti % 2 ? "bg-paper/60" : ""}>
                  <th scope="row" className={`${CELL} text-center font-normal text-ink-faint`}>
                    {mi + 1}.{ti + 1}
                  </th>
                  <td className={CELL}>
                    {topic.title}
                    {topic.locked && <span title={t("common.locked")}> 🔒</span>}
                  </td>
                  <td className={NUM}>{topic.hours || 0}</td>
                  <td className={`${NUM} text-ink-faint`}>—</td>
                  <td className={`${NUM} text-ink-faint`}>—</td>
                </tr>
              ))}

              {(byModule.get(m.id) ?? []).map(proposalRow)}
            </Fragment>
          ))}

          {orphans.length > 0 && (
            <Fragment>
              <tr className="bg-paper font-semibold text-ink-soft">
                <th scope="row" className={`${CELL} text-center`}>
                  +
                </th>
                <td className={CELL} colSpan={COLUMNS - 1}>
                  {t("table.no_module", "Suggested outside any section")}
                </td>
              </tr>
              {orphans.map(proposalRow)}
            </Fragment>
          )}
        </tbody>

        <tfoot>
          <tr className="bg-paper font-semibold">
            <td className={CELL} />
            <td className={CELL}>{t("table.totals", "Sum of the sections")}</td>
            <td className={NUM}>{sums.total}</td>
            <td className={NUM}>{sums.theory}</td>
            <td className={NUM}>{sums.practice}</td>
          </tr>
          {declared > 0 && (
            <tr className={mismatch ? "bg-warn-light text-warn" : "text-ink-soft"}>
              <td className={CELL} />
              <td className={CELL}>
                {t("table.declared", "Declared by the document")}
                {mismatch && ` — ⚠ ${t("syllabus.hours_mismatch", "does not match")}`}
              </td>
              <td className={NUM}>{declared}</td>
              <td className={NUM}>{syllabus.declared_theory_hours || 0}</td>
              <td className={NUM}>{syllabus.declared_practice_hours || 0}</td>
            </tr>
          )}
        </tfoot>
      </table>
    </div>
  );
}
