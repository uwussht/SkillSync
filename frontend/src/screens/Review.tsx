/** Step 6 - Decide. The main demo screen.
 *
 * Left: the programme as the document lays it out - the spreadsheet-style table
 * of what the parser read, with every suggested addition as a row inside the
 * section it belongs to.
 * Right: the suggestions themselves, one card each, to accept, edit or reject.
 *
 * The two sides are tied together: picking a row selects its card, and a card
 * that is open highlights its row, so "what the AI proposes" and "where it
 * lands in my programme" are never two separate screens.
 */
import { useCallback, useEffect, useRef, useState } from "react";

import {
  api,
  type AskResult,
  type EmployerTest,
  type MatchScore,
  type Proposal,
  type Syllabus,
  type SystemStatus,
} from "../api";
import type { ScreenProps } from "../App";
import { useI18n } from "../i18n";
import SyllabusTable from "../components/SyllabusTable";
import { Async, Badge, Card, ErrorBox, ScoreBar, useAsync } from "../ui";
import WhyPanel from "./Why";

interface ChangesResponse {
  items: Proposal[];
  match_score: MatchScore;
  projected_match_score: MatchScore;
  counts: { pending: number; accepted: number; rejected: number };
}

const DIFF_STYLES: Record<string, string> = {
  added: "border-good bg-good-light text-good",
  removed: "border-bad bg-bad-light text-bad",
  changed: "border-warn bg-warn-light text-warn",
  unchanged: "border-line bg-paper text-ink-soft",
};

const DIFF_ICONS: Record<string, string> = {
  added: "+",
  removed: "−",
  changed: "~",
  unchanged: "=",
};

function DiffRows({ rows }: { rows: Proposal["diff"] }) {
  return (
    <ul className="space-y-1">
      {rows.map((row, i) => (
        <li
          key={i}
          className={`flex items-start gap-2 rounded border px-2 py-1 text-sm ${DIFF_STYLES[row.kind]}`}
        >
          <span aria-hidden="true" className="font-mono font-bold">
            {DIFF_ICONS[row.kind]}
          </span>
          {/* text label next to the colour, never colour alone */}
          <span className="shrink-0 text-xs font-semibold uppercase">{row.label}</span>
          <span className="text-ink">{row.text}</span>
        </li>
      ))}
    </ul>
  );
}

function Warnings({ proposal }: { proposal: Proposal }) {
  const { t } = useI18n();
  const warnings = proposal.payload.warnings ?? [];
  const balance = proposal.payload.hours_balance;
  if (!warnings.length && !balance?.needs_balancing) return null;
  return (
    <div className="mt-3 space-y-2">
      {warnings.map((w, i) => (
        <p key={i} className="rounded border border-warn bg-warn-light p-2 text-xs text-warn">
          ⚠ <strong>{w.code}</strong> — {JSON.stringify(w.detail)}
        </p>
      ))}
      {balance?.needs_balancing && (
        <div className="rounded border border-line bg-paper p-2 text-xs text-ink-soft">
          <p>
            <strong>{balance.module_title}</strong>: {balance.current_hours} →{" "}
            {balance.projected_hours} ч (+{balance.added_hours})
          </p>
          {balance.candidates.length > 0 && (
            <>
              <p className="mt-1">{t("plan.can_reduce", "Could be shortened")}:</p>
              <ul className="ml-4 list-disc">
                {balance.candidates.map((c) => (
                  <li key={c.topic_id}>
                    {c.title}: −{c.can_reduce_by} ч (из {c.current_hours})
                  </li>
                ))}
              </ul>
            </>
          )}
          {(balance.locked_topics_excluded?.length ?? 0) > 0 && (
            <p className="mt-1">
              🔒 {t("plan.locked_excluded", "Locked topics are not proposed")}:{" "}
              {balance.locked_topics_excluded!.map((l) => l.title).join("; ")}
            </p>
          )}
        </div>
      )}
    </div>
  );
}

/** What the model may and may not do to a proposal. It never decides and never
 *  invents evidence; at most it rewords an explanation whose facts already come
 *  from the quote chain. The chat opens below the proposal and says plainly
 *  what is available, so nothing here can be mistaken for a decision. */
function AskChat({
  askUrl,
  onClose,
  onEditText,
  onUseWording,
}: {
  askUrl: string;
  onClose: () => void;
  onEditText: () => void;
  onUseWording: (wording: { topic_title: string; rationale: string }) => void;
}) {
  const { t } = useI18n();
  const status = useAsync<SystemStatus>(() => api.get<SystemStatus>("/status"), []);
  const ai = status.data?.ai;
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [thread, setThread] = useState<
    { from: "ai" | "you"; text: string; wording?: AskResult["wording"] }[]
  >([]);

  /* The model is asked for wording and nothing else. Whatever comes back, the
     proposal on screen is untouched until the methodist applies it. */
  const ask = async (text: string) => {
    const question = text.trim();
    if (!question || busy) return;
    setDraft("");
    setThread((prev) => [...prev, { from: "you", text: question }]);
    setBusy(true);
    try {
      const res = await api.post<AskResult>(askUrl, { question });
      const lines: string[] = [];
      if (res.explanation?.headline) lines.push(res.explanation.headline);
      if (res.explanation?.paragraph) lines.push(res.explanation.paragraph);
      for (const w of res.warnings) lines.push(w.message);
      if (!lines.length) {
        lines.push(t("ai.chat_offline", "No new wording was produced."));
      }
      setThread((prev) => [
        ...prev,
        { from: "ai", text: lines.join("\n\n"), wording: res.wording },
      ]);
    } catch (e) {
      setThread((prev) => [
        ...prev,
        { from: "ai", text: `${t("common.error", "Error")}: ${String(e)}` },
      ]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="mt-4 rounded-xl border border-line bg-paper">
      <header className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
        <h4 className="text-sm font-semibold text-ink">✨ {t("ai.ask", "Ask AI")}</h4>
        <button type="button" className="btn !px-3 !py-1.5" onClick={onClose}>
          {t("common.close", "Close")}
        </button>
      </header>

      <div className="space-y-3 p-4">
        <div className="rounded-lg border border-line bg-white p-3 text-sm text-ink-soft">
          {t(
            "ai.chat_intro",
            "I can reword this explanation. The facts, the quotes and every score stay as they are, and the decision stays yours.",
          )}
          {ai && (
            <p className="mt-2 text-xs font-medium text-ink">
              {ai.api_key_configured
                ? t("ai.ask_ready", "A model is available for this step.")
                : t("ai.ask_unavailable", "No model key is set, so wording comes from the recorded answers.")}
            </p>
          )}
        </div>

        {thread.map((m, i) => (
          <div
            key={i}
            className={`max-w-[85%] rounded-lg border p-3 text-sm ${
              m.from === "you"
                ? "ml-auto border-brand/30 bg-brand-light text-ink"
                : "border-line bg-white text-ink-soft"
            }`}
          >
            <p className="label mb-1">
              {m.from === "you" ? t("ai.you", "You") : t("ai.ask", "Ask AI")}
            </p>
            <p className="whitespace-pre-line">{m.text}</p>
            {m.wording && (
              <div className="mt-2 rounded-lg border border-line bg-paper p-2">
                <p className="text-sm font-semibold text-ink">{m.wording.topic_title}</p>
                <p className="mt-1 text-xs">{m.wording.rationale}</p>
                <button
                  type="button"
                  className="btn mt-2 !px-3 !py-1.5 !text-xs"
                  onClick={() => m.wording && onUseWording(m.wording)}
                >
                  {t("ai.use_wording", "Use this wording")}
                </button>
              </div>
            )}
          </div>
        ))}

        <div className="flex flex-wrap gap-2">
          {(["prompt_simpler", "prompt_shorter", "prompt_evidence"] as const).map((k) => (
            <button
              key={k}
              type="button"
              className="btn !px-3 !py-1.5 !text-xs"
              onClick={() => ask(t(`ai.${k}`, k))}
            >
              {t(`ai.${k}`, k)}
            </button>
          ))}
        </div>

        <form
          className="flex flex-wrap gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            ask(draft);
          }}
        >
          <label className="sr-only" htmlFor="ask-ai-input">
            {t("ai.chat_placeholder", "Say what to reword")}
          </label>
          <input
            id="ask-ai-input"
            className="input flex-1"
            value={draft}
            placeholder={t("ai.chat_placeholder", "Say what to reword…")}
            onChange={(e) => setDraft(e.target.value)}
          />
          <button type="submit" className="btn btn-primary" disabled={!draft.trim() || busy}>
            {t("ai.send", "Send")}
          </button>
          <button type="button" className="btn" onClick={onEditText}>
            ✎ {t("ai.edit_myself", "Edit text")}
          </button>
        </form>

        <p className="text-xs text-ink-soft">
          {t(
            "ai.ask_scope",
            "The model may reword this explanation. The facts, the quotes and every score stay as they are, and the decision stays yours.",
          )}
        </p>
      </div>
    </section>
  );
}

function ProposalCard({
  index,
  proposal,
  askUrl,
  onOpen,
  onDecision,
  onEdit,
}: {
  index: number;
  proposal: Proposal;
  askUrl: string;
  /** Tell the table which suggestion the methodist is looking at. */
  onOpen?: () => void;
  onDecision: (status: "accepted" | "rejected" | "pending") => void;
  onEdit: (payload: Record<string, unknown>) => void;
}) {
  const { t } = useI18n();
  const [showWhy, setShowWhy] = useState(false);
  const [editing, setEditing] = useState(false);
  const [showAsk, setShowAsk] = useState(false);
  const [title, setTitle] = useState(proposal.payload.topic_title);
  const [theory, setTheory] = useState(proposal.payload.theory_hours);
  const [practice, setPractice] = useState(proposal.payload.practice_hours);
  const [outcome, setOutcome] = useState(proposal.payload.learning_outcome);

  const tone =
    proposal.status === "accepted" ? "good" : proposal.status === "rejected" ? "bad" : "neutral";
  const applied = proposal.applied_version_id !== null;
  const ev = proposal.evidence;
  const quoteCount =
    (ev?.quotes.length ?? 0) + (ev?.mentor_quotes.length ?? 0) + (ev?.test_quotes.length ?? 0);

  return (
    <article
      onFocusCapture={onOpen}
      onMouseEnter={onOpen}
      className={`card p-4 ${
        proposal.status === "accepted"
          ? "border-good"
          : proposal.status === "rejected"
            ? "border-bad"
            : ""
      }`}
    >
      <header className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="text-sm font-semibold text-ink">
            <span className="tabular-nums">{index}.</span> {proposal.title}
          </h3>
          <p className="mt-0.5 text-xs text-ink-soft">
            {proposal.payload.module_code ?? "—"} · {proposal.level} ·{" "}
            {proposal.payload.hours} {t("common.hours", "h")} (
            {t("common.theory", "theory")} {proposal.payload.theory_hours},{" "}
            {t("common.practice", "practice")} {proposal.payload.practice_hours})
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-1">
            {applied && (
              <Badge tone="brand" icon="✓">
                {t("changes.applied", "Applied")} v{proposal.applied_version_id}
              </Badge>
            )}
            {proposal.edited && <Badge tone="warn" icon="✎">{t("changes.edited", "Edited")}</Badge>}
            <Badge tone="brand">
              {t(`changes.origin_${proposal.origin}`, proposal.origin)}
            </Badge>
            {proposal.status === "pending" && !applied && (
              <Badge tone="neutral">{t("ai.not_applied", "Suggestion — not applied")}</Badge>
            )}
            {quoteCount > 0 ? (
              <Badge tone="good" icon="❝">
                {t("ai.verified_quote", "Verified quote")} ({quoteCount})
              </Badge>
            ) : (
              <Badge tone="warn" icon="!">
                {t("ai.no_quote", "No verified quote")}
              </Badge>
            )}
          </div>
        </div>
        {proposal.status === "pending" ? (
          <span className="shrink-0 text-xs font-medium text-ink-faint">
            {t("ai.no_decision", "No decision yet")}
          </span>
        ) : (
          <Badge tone={tone}>{t(`changes.${proposal.status}`, proposal.status)}</Badge>
        )}
      </header>

      <p className="mt-2 text-sm text-ink-soft">{proposal.rationale}</p>

      {/* One column: the card sits in the right-hand rail beside the table, so
          splitting it again would leave two unreadable 200px columns. */}
      <div className="mt-4 flex flex-col gap-4">
        <div className="flex flex-col gap-3">
        <div>
          <h4 className="label mb-1">
            {t("changes.diff", "Changes")}
            {applied && ` · ${t("changes.applied", "Applied")}`}
          </h4>
          <DiffRows rows={proposal.diff} />
        </div>

        <Warnings proposal={proposal} />

        {proposal.payload.lesson_plan?.length > 0 && (
          <details className="mt-3 text-sm">
            <summary className="cursor-pointer font-medium text-brand-dark">
              {t("plan.lesson_plan", "Lesson plan")} · {t("inclusivity.adaptations", "Adaptations")}
            </summary>
            <p className="mt-2">
              <span className="label">{t("plan.outcome", "Learning outcome")}</span>
              <br />
              {proposal.payload.learning_outcome}
            </p>
            <ol className="mt-2 list-decimal space-y-1 pl-5 text-ink-soft">
              {proposal.payload.lesson_plan.map((step, i) => (
                <li key={i}>{step}</li>
              ))}
            </ol>
            <p className="mt-2">
              <span className="label">{t("plan.assessment", "Assessment task")}</span>
              <br />
              {proposal.payload.assessment_task}
            </p>
            {proposal.payload.rubric?.length > 0 && (
              <table className="mt-2 w-full border-collapse text-xs">
                <caption className="sr-only">{t("plan.rubric", "Grading rubric")}</caption>
                <thead>
                  <tr>
                    <th scope="col" className="border border-line bg-paper p-1 text-left">
                      {t("plan.criterion", "Criterion")}
                    </th>
                    {Object.keys(proposal.payload.rubric[0].levels).map((k) => (
                      <th key={k} scope="col" className="border border-line bg-paper p-1 text-left">
                        {k}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {proposal.payload.rubric.map((r) => (
                    <tr key={r.criterion}>
                      <th scope="row" className="border border-line p-1 text-left font-normal">
                        {r.criterion}
                      </th>
                      {Object.values(r.levels).map((v, i) => (
                        <td key={i} className="border border-line p-1">
                          {v}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            <ul className="mt-2 space-y-1">
              {proposal.payload.adaptations?.map((a) => (
                <li key={a.need} className="rounded border border-line bg-paper p-2 text-xs">
                  <strong>{t(`inclusivity.${a.need}`, a.need)}:</strong> {a.adaptation}
                  {a.same_outcome && (
                    <span className="ml-1 text-good">✓ {t("inclusivity.same_outcome")}</span>
                  )}
                </li>
              ))}
            </ul>
          </details>
        )}
        </div>

        <aside className="rounded-lg border border-line bg-paper p-3.5">
          <div className="flex items-center justify-between gap-2">
            <h4 className="label">{t("ai.evidence", "Evidence")}</h4>
            {quoteCount > 0 ? (
              <Badge tone="good">{t("ai.verified_quote", "Verified quote")}</Badge>
            ) : (
              <Badge tone="warn">{t("ai.no_quote", "No verified quote")}</Badge>
            )}
          </div>
          {quoteCount > 0 ? (
            <ul className="mt-2 space-y-2">
              {[...(ev?.quotes ?? []), ...(ev?.mentor_quotes ?? []), ...(ev?.test_quotes ?? [])]
                .slice(0, 3)
                .map((q, i) => (
                  <li key={i} className="rounded-lg border border-line bg-white p-2 text-xs">
                    <p className="italic text-ink-soft">“{q.quote}”</p>
                    <p className="mt-1 font-medium text-ink">
                      — {q.employer ?? q.company ?? q.mentor ?? t("common.source", "Source")}
                    </p>
                  </li>
                ))}
            </ul>
          ) : (
            <p className="mt-2 text-xs text-ink-soft">{t("ai.no_quote", "No verified quote")}</p>
          )}
        </aside>
      </div>

      {editing && (
        <form
          className="mt-3 space-y-2 rounded-md border border-brand bg-brand-light/40 p-3"
          onSubmit={(e) => {
            e.preventDefault();
            onEdit({
              topic_title: title,
              theory_hours: Number(theory),
              practice_hours: Number(practice),
              learning_outcome: outcome,
            });
            setEditing(false);
          }}
        >
          <label className="block text-sm">
            <span className="label">{t("nav.syllabus", "Topic title")}</span>
            <input className="input mt-1" value={title} onChange={(e) => setTitle(e.target.value)} />
          </label>
          <div className="flex gap-2">
            <label className="block text-sm">
              <span className="label">{t("common.theory", "theory")}</span>
              <input
                type="number"
                min={0}
                className="input mt-1"
                value={theory}
                onChange={(e) => setTheory(Number(e.target.value))}
              />
            </label>
            <label className="block text-sm">
              <span className="label">{t("common.practice", "practice")}</span>
              <input
                type="number"
                min={0}
                className="input mt-1"
                value={practice}
                onChange={(e) => setPractice(Number(e.target.value))}
              />
            </label>
          </div>
          <label className="block text-sm">
            <span className="label">{t("plan.outcome", "Learning outcome")}</span>
            <textarea
              className="input mt-1"
              rows={3}
              value={outcome}
              onChange={(e) => setOutcome(e.target.value)}
            />
          </label>
          <div className="flex gap-2">
            <button type="submit" className="btn btn-primary">
              {t("common.save", "Save")}
            </button>
            <button type="button" className="btn" onClick={() => setEditing(false)}>
              {t("common.cancel", "Cancel")}
            </button>
          </div>
        </form>
      )}

      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-line pt-4">
        <div className="flex flex-wrap gap-2">
        <button
          type="button"
          className="btn hover:border-brand hover:bg-brand hover:text-white"
          onClick={() => onDecision("accepted")}
          disabled={applied || proposal.status === "accepted"}
        >
          ✓ {t("common.accept", "Accept")}
        </button>
        <button
          type="button"
          className="btn"
          onClick={() => setEditing((v) => !v)}
          disabled={applied}
        >
          ✎ {t("common.edit", "Edit")}
        </button>
        <button
          type="button"
          className="btn"
          onClick={() => onDecision("rejected")}
          disabled={applied || proposal.status === "rejected"}
        >
          ✕ {t("common.reject", "Reject")}
        </button>
        {proposal.status !== "pending" && !applied && (
          <button type="button" className="btn" onClick={() => onDecision("pending")}>
            ↺
          </button>
        )}
        </div>
        <div className="flex flex-wrap gap-2">
        <button
          type="button"
          className="btn border-brand/30 bg-brand-light text-brand-dark hover:bg-brand-light/70"
          aria-expanded={showAsk}
          onClick={() => setShowAsk((v) => !v)}
        >
          ✨ {t("ai.ask", "Ask AI")}
        </button>
        <button
          type="button"
          className="btn"
          aria-expanded={showWhy}
          onClick={() => setShowWhy((v) => !v)}
        >
          ? {t("common.why", "Why?")}
        </button>
        </div>
      </div>

      {showAsk && (
        <AskChat
          askUrl={askUrl}
          onUseWording={(w) => {
            setTitle(w.topic_title || title);
            setEditing(true);
            setShowAsk(false);
          }}
          onClose={() => setShowAsk(false)}
          onEditText={() => {
            setEditing(true);
            setShowAsk(false);
          }}
        />
      )}

      {showWhy && <WhyPanel evidence={proposal.evidence} onClose={() => setShowWhy(false)} />}
    </article>
  );
}

export default function ReviewScreen({ syllabusId, reloadDashboard }: ScreenProps) {
  const { t, lang } = useI18n();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [approved, setApproved] = useState<string | null>(null);
  /* Which suggestion the table row and the card agree on. */
  const [selected, setSelected] = useState<number | null>(null);
  const cards = useRef<Map<number, HTMLElement>>(new Map());

  useEffect(() => {
    if (selected === null) return;
    const card = cards.current.get(selected);
    if (!card) return;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    card.scrollIntoView({ block: "nearest", behavior: still ? "auto" : "smooth" });
  }, [selected]);

  const changes = useAsync<ChangesResponse>(
    () =>
      syllabusId
        ? api.get<ChangesResponse>(`/syllabi/${syllabusId}/changes?lang=${lang}`)
        : Promise.resolve({
            items: [],
            match_score: { score: 0, covered: 0, total: 0, covered_skills: [], missing_skills: [], excluded_skills: [] },
            projected_match_score: { score: 0, covered: 0, total: 0, covered_skills: [], missing_skills: [], excluded_skills: [] },
            counts: { pending: 0, accepted: 0, rejected: 0 },
          }),
    [syllabusId, lang],
  );
  const syllabus = useAsync<Syllabus | null>(
    () => (syllabusId ? api.get<Syllabus>(`/syllabi/${syllabusId}`) : Promise.resolve(null)),
    [syllabusId],
  );
  const tests = useAsync<EmployerTest[]>(() => api.get<EmployerTest[]>(`/employer-tests?lang=${lang}`), [lang]);

  const refresh = useCallback(() => {
    changes.reload();
    syllabus.reload();
    tests.reload();
    reloadDashboard();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reloadDashboard]);

  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
      refresh();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };

  const runAnalysis = () => act(() => api.post(`/syllabi/${syllabusId}/analyze?lang=${lang}`));

  const approve = () =>
    act(async () => {
      const res = await api.post<{ version: { number: number } }>(
        `/syllabi/${syllabusId}/approve`,
        { author: "methodist", reason: "Утверждено на основе спроса работодателей" },
      );
      setApproved(`v${res.version.number}`);
    });

  if (!syllabusId) return <ErrorBox error="Нет учебной программы. Загрузите её на экране «Учебная программа»." />;

  return (
    <div className="space-y-4">
      {error != null && <ErrorBox error={error} />}
      {approved && (
        <div role="status" className="rounded-md border border-good bg-good-light p-3 text-sm text-good">
          ✓ {t("changes.approved", "Changes approved")} — {approved}
        </div>
      )}

      <Async state={changes} onRetry={changes.reload}>
        {(data) => (
          <>
            <div className="grid gap-4 md:grid-cols-3">
              <Card title={t("scores.match", "Syllabus match")}>
                <ScoreBar
                  label={t("scores.current", "Current")}
                  value={data.match_score.score}
                  tone="brand"
                  caption={`${data.match_score.covered} / ${data.match_score.total} ${t("scores.covered_of")} · ${t("gaps.in_demand_note")}`}
                />
                <div className="mt-3">
                  <ScoreBar
                    label={t("scores.projected", "Projected")}
                    value={data.projected_match_score.score}
                    tone={data.projected_match_score.score > data.match_score.score ? "good" : "neutral"}
                    caption={
                      data.projected_match_score.score > data.match_score.score
                        ? `+${(data.projected_match_score.score - data.match_score.score).toFixed(1)} п.п.`
                        : undefined
                    }
                  />
                </div>
              </Card>

              <Card title={t("scores.readiness", "Test readiness")}>
                <Async state={tests} onRetry={tests.reload} isEmpty={(ts) => ts.length === 0}>
                  {(ts) => (
                    <div className="space-y-3">
                      {ts.slice(0, 2).map((test) => (
                        <ScoreBar
                          key={test.id}
                          label={test.company}
                          value={test.readiness?.score ?? 0}
                          tone="brand"
                          caption={`${test.readiness?.covered ?? 0} ✓ / ${test.readiness?.partly ?? 0} ◐ / ${test.readiness?.not_covered ?? 0} ○`}
                        />
                      ))}
                      <p className="text-xs text-ink-soft">ⓘ {t("tests.readiness_disclaimer")}</p>
                    </div>
                  )}
                </Async>
              </Card>

              <Card title={t("common.actions", "Actions")}>
                <dl className="mb-3 grid grid-cols-3 gap-2 text-center text-sm">
                  {(["pending", "accepted", "rejected"] as const).map((k) => (
                    <div key={k} className="rounded border border-line bg-paper p-2">
                      <dt className="label">{t(`changes.${k}`, k)}</dt>
                      <dd className="text-lg font-semibold tabular-nums">{data.counts[k]}</dd>
                    </div>
                  ))}
                </dl>
                <div className="space-y-2">
                  <button type="button" className="btn w-full" onClick={runAnalysis} disabled={busy}>
                    ↻ {t("changes.rerun", "Re-run analysis")}
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary w-full"
                    onClick={approve}
                    disabled={busy || data.counts.accepted === 0}
                  >
                    ✓ {t("common.approve_all", "Approve accepted changes")}
                  </button>
                  <div className="flex gap-2">
                    <a
                      className="btn flex-1 justify-center"
                      href={api.downloadUrl(`/syllabi/${syllabusId}/export/docx?lang=${lang}`)}
                    >
                      ⭳ DOCX
                    </a>
                    <a
                      className="btn flex-1 justify-center"
                      href={api.downloadUrl(`/syllabi/${syllabusId}/export/pdf?lang=${lang}`)}
                    >
                      ⭳ PDF
                    </a>
                    {/* The table on the left, as a file: same columns, same rows,
                        suggestions kept separate by their status column. */}
                    <a
                      className="btn flex-1 justify-center"
                      href={api.downloadUrl(
                        `/syllabi/${syllabusId}/export/xlsx?lang=${lang}&changes=open`,
                      )}
                    >
                      ⭳ XLSX
                    </a>
                  </div>
                  <a
                    className="btn w-full justify-center"
                    href={api.downloadUrl(
                      `/syllabi/${syllabusId}/export/justification.docx?lang=${lang}&status=all`,
                    )}
                  >
                    ⭳ {t("common.reason", "Justification")} DOCX
                  </a>
                </div>
              </Card>
            </div>

            <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
              <Card title={t("table.title", "The programme, as the document lays it out")}>
                <Async state={syllabus} onRetry={syllabus.reload}>
                  {(s) =>
                    s ? (
                      <>
                        <p className="mb-2 text-xs text-ink-soft">
                          {s.source_filename
                            ? `${t("table.parsed_from", "Read from")} ${s.source_filename}`
                            : t("table.parsed", "Read from the uploaded document")}
                        </p>
                        <SyllabusTable
                          syllabus={s}
                          proposals={data.items}
                          selectedId={selected}
                          onSelect={setSelected}
                        />
                      </>
                    ) : (
                      <p>—</p>
                    )
                  }
                </Async>
              </Card>

              <div className="space-y-5">
                <h2 className="text-sm font-semibold text-ink">
                  {t("nav.review", "Review changes")} ({data.items.length})
                </h2>
                {data.items.length === 0 && (
                  <p className="rounded-md border border-dashed border-line p-6 text-center text-sm text-ink-soft">
                    {t("common.empty")} — {t("nav.gaps")}: ↻
                  </p>
                )}
                {data.items.map((p, i) => (
                  <div
                    key={p.id}
                    ref={(node) => {
                      if (node) cards.current.set(p.id, node);
                      else cards.current.delete(p.id);
                    }}
                    className={selected === p.id ? "rounded-card ring-2 ring-brand" : ""}
                  >
                    <ProposalCard
                      index={i + 1}
                      proposal={p}
                      askUrl={`/syllabi/${syllabusId}/changes/${p.id}/ask?lang=${lang}`}
                      onOpen={() => setSelected(p.id)}
                      onDecision={(status) =>
                        act(() =>
                          api.post(`/syllabi/${syllabusId}/changes/${p.id}/decision?lang=${lang}`, {
                            status,
                          }),
                        )
                      }
                      onEdit={(payload) =>
                        act(() =>
                          api.patch(`/syllabi/${syllabusId}/changes/${p.id}?lang=${lang}`, payload),
                        )
                      }
                    />
                  </div>
                ))}
              </div>
            </div>
          </>
        )}
      </Async>
    </div>
  );
}
