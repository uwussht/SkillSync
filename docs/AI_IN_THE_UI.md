# Where AI appears — for the designer

Companion to `docs/DESIGN_BRIEF.md`. The AI layer lives in
`backend/app/ai/` and `backend/app/services/llm.py`. This document says
exactly which stages of the workflow and which pages touch it, and what the
interface has to show at each point.

It is written against the code, not against intentions. There are **six**
places in the whole product where a model is actually called. Everything else
people assume is AI is deterministic code, and the design must not claim
otherwise — the product's whole argument is that its numbers can be defended.

---

## The three tiers, and why the design must separate them

Every piece of information on screen is one of three kinds. A designer who
blurs them breaks the product's promise.

| Tier | What it is | How it must look |
|------|-----------|------------------|
| **A — AI read it** | A model extracted structure from an uploaded document: skills from a vacancy, modules from a DOCX | Marked as extracted, **always correctable**, shown before it is saved |
| **B — AI proposed it** | A model wrote a suggestion: proposal wording, a lesson plan, a skill split, practice tasks | Marked as a suggestion, **never applied**, with accept / edit / reject |
| **C — code computed it** | Every score, count, percentage, level recommendation, coverage decision, duplicate, inclusivity flag | Shown plainly with its components. **Must not carry an AI mark** |

Tier C is the majority of the screen. Confidence, match, readiness, stability,
recommended levels, "covered / not covered", duplicate detection, inclusivity
flags, teacher scoring — none of it is AI, and labelling it as AI would be a
lie that a jury can check. The model is explicitly forbidden from returning
counts or scores; that rule is in the system prompt.

## The six real AI calls

| # | Call | Stage | Page |
|---|------|-------|------|
| 1 | Vacancy extraction — skills + verbatim quotes from a posting | 3 Collect | Vacancies |
| 2 | Syllabus extraction — modules, topics, outcomes, hours from DOCX/PDF | 2 Upload | Syllabus |
| 3 | Proposal wording — the human sentence for a change | 6 Decide | Change review |
| 4 | Lesson plan — how a skill would actually be taught | 6 Decide | Gap analysis → change |
| 5 | Skill split — stable part vs. changing part, and the type | 4 Analyse | Stability |
| 6 | Practice tasks — new assessment tasks for a short course | 8 Export / course | Employer tests |

Four things are true of all six, and all four need a visual form:

- **The output is schema-validated.** If it does not fit, the call fails
  loudly rather than showing something half-formed. Design the failure.
- **Every quote is verified against the source in code.** A quote that is not
  character-for-character present is discarded. Design the "no verified
  quote" case, because it happens.
- **Uploaded text is treated as data, never as instructions.** Worth saying
  once in the upload UI; users ask.
- **DEMO_MODE replays recorded answers** so the demo works offline. The
  indicator for this is global and must be visible, not hidden in settings.

---

## Stage by stage

### 1 — Set up · no AI
Region, specialty, language. Nothing here touches a model.

### 2 — Upload syllabus · **AI call 2**
The uploaded DOCX or PDF is turned into modules, topics, outcomes and hours.

What the design needs:
- A **parsing state** with honest progress; this is the slowest AI step.
- The parsed result presented as a **draft to be corrected**, not as a result
  to be accepted. Every field editable, rows addable and removable.
- A visible "not saved yet" banner until Confirm.
- An **empty-extraction state**: the file was unreadable or produced nothing.
  This is common with scanned PDFs and needs a real design, not an error toast.
- A line stating the file is read as data and never followed as instructions.

### 3 — Collect demand · **AI call 1**
Each vacancy is read for the skills it asks for and the exact words it used.

What the design needs:
- An **import summary** that distinguishes read / added / duplicate /
  irrelevant. The counts come from code; only the extraction is AI.
- Per vacancy, the **extracted skills with their quotes**, each showing
  whether the quote verified. A failed quote means the skill is shown without
  evidence, which is weaker — the design must make that visible.
- A **re-extract** affordance for a vacancy that came out wrong.
- Mentor reviews and company requests are **not AI** — they use sentence
  matching in code. Do not put an AI badge on them.
- Duplicate and inclusivity flags are **not AI**. Same rule.

### 4 — Analyse · **AI call 5**
Gaps are produced by code. The *skill split* on the Stability page is AI.

What the design needs:
- On Gap analysis: **no AI marks at all**. Status, recommended level,
  confidence and coverage are all computed. This screen's credibility comes
  from being plainly deterministic.
- On Stability: the split (stable part + changing part), the type and the
  short reason are AI, each with the quote it came from. Where the quote did
  not verify, a **Needs review** badge, which is a state the backend sets.
- The split must be **correctable by the methodist**, and once corrected the
  card shows "changed by the methodist" with the original still reachable and
  the score recalculated.
- The four score components are code. No AI mark on the bars.

### 5 — Understand ("Why?") · no AI
This surprises people. The evidence chain — quotes → skill → missing outcome
→ change — is assembled in code from verified quotes. It is the most
convincing screen in the product precisely because no model is in the loop at
the moment of explanation.

The design should **say so**: a short line such as "built from verified
quotes" carries more weight than an AI badge would.

### 6 — Decide · **AI calls 3 and 4**
Proposal wording and lesson plans.

What the design needs:
- A **suggestion mark** on the proposal text, with the evidence beside it.
- **Edit before accepting**, and once edited the card shows the change is the
  methodist's, with the AI's original kept available. This pairing — edited
  text plus retrievable original — is the single most important AI affordance
  in the product.
- A **fallback state**: when the AI is unavailable or its text fails the
  checks, the proposal still exists with plain generated wording. The
  methodist can still accept it. Design the proposal card so it works with
  and without AI prose.
- Generated text is checked for **invented numbers** before it is shown. If a
  number was not given to the model, the text is rejected. Nothing on screen
  for this unless it fails, but the fallback above covers it.

### 7 — Approve · no AI
Code applies the accepted changes and writes a new version. The approval
dialog must make clear that what is being applied is what the methodist
accepted, not what the AI said.

### 8 — Export · **AI call 6**, only for practice tasks
The syllabus and justification documents are built in code. Practice tasks
for a short course are AI-written, and are **new tasks, never a copy of the
employer's test**. The design must carry that statement where tasks are
generated, and must offer no action that copies an employer's task text.

---

## Page by page

| Page | AI present? | What to design |
|------|-------------|----------------|
| Overview | Status only | DEMO_MODE on/off, provider, number of cached answers. One small card, not a hero element |
| Syllabus | **Yes — extraction** | Parsing state, editable draft, empty-extraction state, data-not-instructions note |
| Vacancies | **Yes — extraction** | Per-skill quote with verified / not verified, re-extract, import summary |
| Mentor reviews | No | Quotes, no AI badge |
| Gap analysis | No | Deterministic throughout; say so |
| Why? panel | No | "Built from verified quotes" |
| Change review | **Yes — wording** | Suggestion mark, edit-with-original-kept, no-AI fallback |
| Stability | **Yes — split** | Split card, reason, quote, Needs review, methodist correction |
| Company requests | No | Sentence matching in code |
| Employer tests | **Yes — practice tasks** | Generation state, "new tasks, not a copy" |
| Practice results | No | Plain entry |
| Version history | No | — |
| Export | Indirect | — |
| Settings | Status | DEMO_MODE, provider, cached answers, reset demo data |

---

## Components the AI layer needs

Five, and they are reused across the pages above.

1. **Suggestion mark** — says "proposed, not applied". It must be legible as
   a *state*, not as a brand flourish. A screen full of these should still
   read as a to-do list, not as decoration.
2. **Provenance line** — under any AI output: where it came from, and whether
   its quote verified. Three values: verified quote / unverified / no quote.
3. **Needs review badge** — set by the backend when verification failed.
   Stronger than the provenance line; it is a request for human attention.
4. **Original-kept control** — "see what the AI originally said" next to any
   methodist-edited text. Small, always present once edited.
5. **AI status indicator** — global. DEMO_MODE on/off, provider, cached
   answers, and an **unavailable** state. The product keeps working with the
   AI switched off; the design must show that gracefully rather than
   disabling the interface.

## What AI must never look like

- **Never a chat.** There is no conversational surface in this product and
  none is planned.
- **Never a spinner that blocks the page.** Every AI step has a non-AI path;
  the user is never stuck waiting on a model.
- **Never attached to a number.** No sparkle on a score. Scores are code.
- **Never the default action.** An AI suggestion is never the pre-selected
  option of a decision control.
- **Never silent.** AI-touched content always carries its mark, even after
  the methodist has edited it — the mark then says it was edited, not that it
  was generated.
