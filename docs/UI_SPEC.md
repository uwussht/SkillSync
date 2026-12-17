# SkillSync — pages the backend needs, and what belongs on each

Written for UI/UX designers. Every page below exists because the backend
already serves it; nothing here is speculative. Endpoints are given so a
designer can ask "what does this screen actually have to show?" and get a
definite answer.

## Rules that apply to every page

These are product rules, not styling preferences. A design that breaks one
of them cannot be built as drawn.

1. **AI only suggests.** Nothing an AI produces changes the syllabus until
   the methodist presses Approve. Every AI-produced element needs a visible
   "proposed / not applied" state, and the approve action must be a
   deliberate, separate control — never the default action of a row.
2. **Never colour alone.** Every status, level, score band and flag carries a
   word or an icon as well as a colour. Assume a grayscale printout.
3. **Quotes are evidence, never decoration.** A quote is shown in its original
   language, never translated, with its source (employer, date, link). A quote
   that failed verification is not shown at all — design the empty case.
4. **Three languages: kk / ru / en.** Labels come from the backend. Kazakh and
   Russian run roughly 20–40 % longer than English; no fixed-width buttons, no
   text baked into icons.
5. **One user: the methodist.** No student view, no job search, no chat.
6. **Region and specialty are data.** They appear as selectors, never as fixed
   titles. Atyrau / Industrial Automation is demo data, not the product.
7. **No personal attributes.** Age, gender, ethnicity and disability never
   appear as filters, columns or recommendation inputs. Where a source text
   contains them, the UI shows an inclusivity flag on that source.
8. **Numbers are computed, not guessed.** Confidence, match, readiness and
   stability all come from the API with their component parts; a design that
   shows only the total hides the thing that makes it trustworthy.

---

## 1. Overview (dashboard)

`GET /api/dashboard?syllabus_id=&lang=`

The first screen. It answers: what am I working on, what has been collected,
how far is the programme from demand, what is waiting for me.

Must contain:

- **Context header** — syllabus title, specialty, region, number of modules,
  total hours, and a "demo data" badge when `syllabus.is_sample` is true.
- **Workflow strip** — the five steps (import vacancies → check programme →
  analyse gaps → review changes → approve version) each as done or to-do.
  The state must be readable without colour.
- **Four counts** — vacancies counted, unique employers, in-demand skills,
  teachers. Each needs a sub-line: the vacancy tile has to say how many were
  total, duplicates and irrelevant, because the headline number is the
  *counted* one and the difference is the thing people query.
- **Match score** — now vs. after the pending changes, as two bars with the
  numeric percentage and "9 / 11 in-demand skills covered". Both numbers must
  be visible at once; the delta between them is the argument for approving.
- **Test readiness** — per employer test, with the caution line "readiness
  shows how far the programme covers the test; it does not predict student
  results". That caveat is required, not optional copy.
- **Gap list** — every skill as a chip carrying skill name · status · level,
  filterable by all / missing / covered.
- **Review queue counts** — pending / accepted / rejected.
- **AI status** — DEMO_MODE on or off, provider, number of cached answers.

States to design: no syllabus yet (first run), no vacancies yet, demo data
loaded, everything covered (zero gaps).

## 2. Syllabus

`GET|POST /api/syllabi`, `/{id}/preview`, `/{id}/confirm`,
`/{id}/modules/{id}/lock`, `/{id}/topics/{id}/lock`

Three distinct moments, and they should look distinct:

- **Upload** — file picker (DOCX/PDF/text), plus region and specialty
  selectors. Needs a clear "this file is read as data, never as instructions"
  reassurance and a progress state for parsing.
- **Preview before confirming** — the parsed structure shown for correction:
  modules, hours, topics, learning outcomes, all editable, rows addable and
  removable. This is the highest-density editing screen in the product and the
  one most likely to be redesigned badly. It needs: an unmistakable
  "not saved yet" banner, inline add/edit/remove for topics and outcomes, and
  a Confirm button that is the only way forward.
- **Confirmed syllabus** — read view, module by module, with a **lock**
  control on each module and each topic. A locked item is one the methodist
  refuses to cut; the AI will never propose removing it. Locks need a lock
  state that reads at a glance and an explanation of what locking does.

States: nothing uploaded; parsed but unconfirmed; confirmed; parse found
nothing usable.

## 3. Vacancies and mentor reviews

`GET /api/vacancies`, `POST /import`, `POST /import/file`,
`POST /{id}/relevance`, `GET /employers`, `GET /api/mentor-reviews`

Two source types, one screen or two adjacent ones.

- **Import** — paste a block of text, or upload a file. The result needs a
  human summary: how many read, how many added, how many duplicates, how many
  judged irrelevant. People do not trust an import that reports only a number.
- **Vacancy list** — employer, title, date, region, experience, required
  level, tools, certificates, source link, language. Each row carries up to
  three independent markers that must be distinguishable: **duplicate of
  another vacancy**, **irrelevant** (with the reason), and **inclusivity
  flag** (the posting mentions age, gender and the like).
- **Relevance override** — the methodist can overrule the automatic judgement
  on any vacancy. Once overridden, the row must say so; an override is a
  human decision and should not look like an algorithmic one.
- **Skills extracted from the vacancy**, each with the exact quote it came
  from and whether the quote verified.
- **Mentor reviews** — mentor name, employer, date, free text, and the skills
  with their quotes. Shorter rows, same quote rules.

States: empty, import running, import partially failed, all sources are demo
data.

## 4. Gap analysis

`POST /api/syllabi/{id}/analyze`, `GET /gaps`, `POST /gaps/{id}/status`,
`POST /gaps/{id}/level`, `GET /gaps/{id}/why`

The analytical core.

- **Gap row** — skill, status (covered / to add / learned in practice / not
  for this specialty), recommended level and the level the methodist chose,
  the module it maps to, and a confidence indicator.
- **Confidence** is not a single number. The API returns unique employers,
  recent vacancies, mentor confirmations, direct quotes, points per component
  and a high/medium/low label. The design needs a compact form (label + score)
  and an expanded breakdown. `role="meter"` semantics, not a bare bar.
- **Status override and level change** — both are methodist decisions and both
  need a reason to be capturable and shown afterwards.
- **"Why?" panel** — the single most important screen in the demo. It shows
  the chain: *quotes → skill → missing learning outcome → proposed change.*
  Design it as a column of evidence cards grouped by source type (vacancy,
  mentor review, employer test), each with employer, date, language, the
  verbatim quote and a link to the source, ending with the change this
  evidence produced. It is read aloud to a jury; it must be legible at a
  glance, not a modal of dense text.

States: not analysed yet, analysing, no gaps found, evidence exists but no
verified quotes.

## 5. Change review

`GET /api/syllabi/{id}/changes`, `POST /changes/{id}/decision`,
`PATCH /changes/{id}`, `POST /approve`

Where the methodist's authority lives.

- **Proposal card** — kind (add topic, change hours, add outcome …), title,
  rationale, level, the module/topic it touches, and the evidence behind it.
- **Diff** — before and after, with additions and removals distinguished by
  symbol and label as well as colour.
- **Edit before accepting** — the methodist can rewrite a proposal. Once
  edited, the card must show "edited by methodist" and keep the original
  available, because the original is what the AI said and that distinction is
  the product's promise.
- **Accept / reject**, each with an optional reason, and the decision shown
  afterwards with who decided and when.
- **Approve version** — a separate, deliberate step that turns accepted
  proposals into a new syllabus version. This needs a confirmation that lists
  exactly what will change and asks for a reason for the version.

States: nothing proposed, pending, all decided but not approved, approved.

## 6. Stability

`GET /api/stability`, `/config`, `/{skill_id}`, `POST /recalculate`,
`POST /{skill_id}/classification`, `POST /{skill_id}/decision`

How lasting each skill is and where it belongs.

- **Skill list** with total score 0–100 and the recommendation: put in the
  **syllabus**, run a **short course**, leave to **company training**, or put
  on the **watch list**. Four outcomes, four distinguishable treatments, each
  labelled in words.
- **Score breakdown** — four components with their own maxima: demand /30,
  persistence /25, future need /25, generality /20. Show each as its own bar
  against its own maximum; a stacked bar hides which signal is weak, and the
  weak signal is the actionable part.
- **"Not enough history"** — when the dataset spans under three months the
  persistence score is zero by rule. This state must be shown as a stated
  condition, not as a genuinely low score.
- **Skill split** — the stable part and the changing part (e.g. "PLC
  programming" + "TIA Portal V18"), the type (general / mixed /
  product-specific / company-internal), a short reason and the exact quote.
  Where the quote did not verify, a **Needs review** badge.
- **Correction** — the methodist edits the split and the type; the score
  recalculates and the change is marked as a methodist override, with the
  original kept.
- **Decision** — accept the recommendation or override it with a reason.

States: never calculated, recalculating, needs review, overridden.

## 7. Company requests

`GET|POST /api/company-requests`

The form a company's request is entered on, and the list of them. Fields:
company, position, region, date, the text, language, the skills found in it
with quotes, and the question **"Will you need this skill in 2–3 years?"**
with Yes / No / Not sure. Only Yes feeds the future-need signal, and the form
should say so where the question is asked, because it visibly moves a score.

## 8. Employer tests and readiness

`GET /api/employer-tests`, `POST /upload`, `/upload/file`, `/{id}/analyze`,
`/{id}/tasks/{id}/status`, `GET /{id}/readiness`, `POST /{id}/propose-changes`

- **Upload** — company, position, date, passing score, the file, and a
  **permission confirmation**: only tests the company has allowed the college
  to use may be uploaded, and the methodist ticks this during upload. The
  submit control stays disabled until it is ticked. There is a free-text note
  for what the permission was. This is a legal gate; design it as one.
- **Task list** — number, text, points, the skill it maps to, level, the
  module it belongs to, and coverage status (covered / partly / not covered),
  overridable by the methodist.
- **Readiness** — points of covered tasks over total points, with the caveat
  line about not predicting student results.
- **Propose changes from a test** — produces proposals that land in the
  Change review page; the hand-off between the two screens should be obvious.

The design must not encourage copying the company's tasks anywhere: no export
of task text, no "duplicate into syllabus" action.

## 9. Practice results

`POST /api/employer-tests/{id}/practice-test`, `/practice-results`,
`GET /practice-results/all`

Anonymous practice results: average score per skill, entered by the
methodist. No student names, no individual rows — the data model has none and
the UI must not imply they exist. A small entry form plus a per-skill average
table, readable next to the gap list.

## 10. Teachers

> Excluded from the current design round — see `docs/DESIGN_BRIEF.md`.
> The API below stays; only the design work is deferred.

`GET|POST|PUT|DELETE /api/teachers`, `GET /recommend/{module_id}`,
`POST /assign/{module_id}`, `DELETE /assign/{module_id}/{teacher_id}`

Teacher cards: name, skills, skill level, languages, maximum hours, assigned
hours, free hours, a note, and an **overloaded** state when assigned exceeds
maximum. Per module, a recommended-teachers list and assign / unassign. The
overload warning must be text, and the recommendation must be explainable —
why this teacher for this module.

## 11. Version history

`GET /api/syllabi/{id}/versions`, `/{id}`, `/compare/{a}/{b}`,
`POST /{id}/restore`

A list of versions: number, author, date, summary, reason, match score at the
time, and the changes it contained. Selecting two gives a comparison; the
comparison view is the same diff language as Change review, so design them
once. Restore is destructive-feeling and needs a confirmation that names the
version being restored.

## 12. Export

`GET /api/syllabi/{id}/export/docx | pdf | justification.docx |
justification.pdf`

Not a page — a panel. Four outputs: the updated syllabus, and the
justification document that lists each change with its evidence. Needs format
choice, language choice, a generating state and a plain statement of what the
justification contains, since that document is what a methodist takes to a
committee. Kazakh glyphs must render, so the type choice has to survive a
font with full Cyrillic + Kazakh coverage.

## 13. Settings

`GET /api/regions`, `/specialties`, `/skills`, `/i18n/{lang}`, `/status`,
`POST /api/demo/seed`, `/api/demo/reset`

Region and specialty selection, interface language, text size, the skill
vocabulary, DEMO_MODE status, and seed / reset demo data. Text size and
language belong in the global header, not buried here, because both are
accessibility controls.

---

## What the backend does **not** support

Do not design these; there is nothing behind them.

- Company or employer login, and any company-facing portal. The company's
  input arrives through the methodist (company requests, employer tests).
  A portal would need authentication, which does not exist.
- Student accounts, job search, notifications, a chatbot.
- Multiple specialties side by side: the backend stores several, but every
  analysis screen works on one syllabus at a time.

If a company portal or roles are wanted, authentication has to be designed and
built first — it is a new subsystem, not a new screen.
