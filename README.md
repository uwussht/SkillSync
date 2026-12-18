# SkillSync

Help a college methodist update a syllabus using real employer demand.

**The AI only suggests. Nothing changes without the methodist's approval.**

Flow: syllabus + vacancies + mentor reviews + employer tests → skill gaps with
proof → suggested changes → methodist approves → updated syllabus as DOCX, PDF
or XLSX.

Demo data: Atyrau, Kazakhstan · Industrial Automation. Region and specialty are
rows in the database, not constants.

## Run

```bash
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt
```

```bash
cp .env.example .env
```

```bash
cd backend && ../.venv/bin/python -m uvicorn app.main:app --reload --port 8000
```

API docs: <http://localhost:8000/docs>. The sample dataset is seeded on startup
and labelled `is_sample: true`; real imports replace it.

Frontend:

```bash
cd frontend && npm install && npm run dev
```

## Tests

```bash
cd backend && ../.venv/bin/python -m pytest
```

Covers deduplication, unique-employer counting, both scores, test readiness
before and after changes, quote verification, hours balance, DOCX/PDF export
(including Kazakh letters) and the whole API flow.

## What is computed in code, never by the LLM

| Number | Where |
|---|---|
| Confidence score 0–100 | `app/services/scoring.py::confidence_for_skill` |
| Syllabus match score | `app/services/scoring.py::match_score` |
| Test readiness | `app/services/scoring.py::test_readiness` |
| Unique employers / in-demand (≥3 employers) | `app/services/scoring.py` |
| Duplicate detection | `app/services/dedupe.py` |
| Quote verification | `app/services/quotes.py` |

The LLM supplies wording only: lesson plans, learning outcomes, adaptations,
practice-test tasks. Every answer is validated against a pydantic schema; an
invalid answer is retried, then falls back to the offline cache.

## DEMO_MODE

`DEMO_MODE=true` (the default) makes no network calls: AI answers come from
`backend/app/seed/demo_ai/*.json`, so the demo works offline. Set
`DEMO_MODE=false` and `LLM_API_KEY` to use a real provider
(`LLM_BASE_URL` defaults to an OpenAI-compatible endpoint).

## Reading a syllabus document

The parser is built for the shape a real typical programme (ТУП) has, not for a
tidied-up one:

| In the document | What the parser does |
| --- | --- |
| `Раздел 1.` / `Модуль 1` / `Бөлім 1` | becomes a module (`Часть N` does not: the explanatory note lists the same sections that way) |
| `7 Тема 2. Разработка базы данных SQL` | the plan table's row number is dropped, the wording kept |
| a cell the PDF broke across lines | joined back, including a tail that starts with a capital after `... в` |
| a page number on a line of its own | dropped, never read as hours |
| `Всего по дисциплине 90 60 30` | stored as the hours the document *declares*, separately from the hours parsed per section |
| `* * *` where the hours should be | left at 0 and reported; no hours are invented |
| the `Результаты обучения` column | read from a DOCX, where table cells survive; in a PDF the columns interleave, so they are reported as not found rather than guessed at |

What it could not read is returned in `warnings` and shown above the review
screen. An extraction with no sections **cannot be confirmed**: confirming is
what lets the analysis run, and an empty programme would otherwise be scored
against employer demand at 0 % and exported in place of the methodist's own.

## Untrusted input

Text in uploaded files is data, never instructions: the rule-based parsers never
act on it, and anything sent to the LLM goes inside an `<untrusted_data>` block
with a system prompt that forbids following instructions found there.

## Layout

```
backend/app/
  models.py          SQLAlchemy models (regions, specialties, skills as data)
  routers/           HTTP API
  services/
    extract.py       reads DOCX/PDF, parses sections, topics, hours, outcomes
    scoring.py       confidence, match score, readiness  (all numbers)
    dedupe.py        duplicate vacancies, kept and labelled "excluded"
    skills.py        merges kk/ru/en wordings of one skill
    quotes.py        word-for-word quote verification
    gaps.py          evidence -> gap -> suggested change ("Why?" payload)
    levels.py        level detection, warnings, hours balance
    versions.py      applying approved changes, version history, restore
    teacher_match.py top-3 teachers by skill, level, language, free hours
    employer_tests.py analysis, readiness, practice test
    docx_export.py   DOCX (rebuilt from the confirmed syllabus) and PDF via LibreOffice
    inclusivity.py   flags vacancy requirements for human review
    llm.py           schema-validated JSON, DEMO_MODE cache
  seed/              labelled sample data + demo_ai answers
  i18n/              kk.json, ru.json, en.json
```

## Frontend

```bash
cd frontend && npm install && npm run dev
```

Vite proxies `/api` to `http://localhost:8000`, so run the backend first.

Screens: Dashboard · Syllabus · Vacancies · Skill gaps (with an Employer-tests
tab) · **Review changes** (the main screen) · Teachers · Version history.
Language (kk / ru / en) and text size are in the header; interface strings come
from the backend's i18n files, so both sides stay in step.

Accessibility: skip link, real buttons and labelled form controls, visible focus
ring, `aria-pressed` / `aria-current` / `role="meter"` on scores, adjustable
text size, and every coloured element also carries a text label — colour never
carries meaning on its own.

### Steps 5 and 6: the document on the left, the changes on the right

Both steps are about one document, so both show it. What the parser read out of
the uploaded DOCX/PDF is laid out in the columns the typical programme uses —
section, topic, total, theory, practice, with the stated learning outcomes under
each section — and every suggested change appears as a **row inside the section
it belongs to**, marked `+ ~ −` with its status in words.

| Step | Left | Right |
| --- | --- | --- |
| 5 Understand | the table, suggested rows marked | "Why?": verified quotes → skill → missing outcome → change |
| 6 Decide | the same table | one card per suggestion: accept, edit, reject |

The two sides are tied together: picking a row selects its card (and on step 5,
its evidence), and the card being read highlights its row — so "what the AI
proposes" and "where it lands in my programme" are never two separate screens.

The footer carries a distinction the parser is careful about: the sum of the
sections, and under it what the document declares about itself, flagged when the
two disagree. One is never shown in place of the other.

`frontend/src/components/SyllabusTable.tsx` is the table; both steps render it.
`⭳ XLSX` on step 6 writes the same table to a spreadsheet
(`GET /api/syllabi/{id}/export/xlsx?changes=open|all|none`,
`backend/app/services/xlsx_export.py`) — same columns, same rows, same order,
with each suggestion keeping its status column, so the file never passes a
suggestion off as part of the programme.

## Stability score

How lasting each skill is, and where it belongs. The AI only splits a skill
into a stable and a changing part ("Siemens TIA Portal V18" -> "PLC
programming" + "TIA Portal V18") and says which type it is. Every point, the
total and the recommendation are computed in code.

Four signals, over the last 12 months, duplicates and irrelevant vacancies
excluded, each rounded with halves up:

| Signal | Max | How |
| --- | --- | --- |
| Demand | 30 | 6 per unique employer, full at 5 |
| Persistence | 25 | 25 x distinct months / 6, full at 6; 0 and "not enough history" under 3 months of data |
| Future need | 25 | companies answering "yes" to "Will you need this skill in 2-3 years?": 1 = 9, 2 = 17, 3+ = 25 |
| Generality | 20 | general 20, mixed 10, product-specific 0, company-internal 0 |

The recommendation applies in this order: company-internal → company
training; below 40 → watch list; product-specific or 40-69 → short course;
70 or more → syllabus. A decision that differs from the suggestion needs a
reason, and the API refuses it without one.

Every weight and threshold is in `backend/app/services/stability_config.py`;
the scoring itself is in `services/stability.py`, the screen is
`frontend/src/screens/Stability.tsx`.

A split whose quote does not stand word for word in the source is stored
without the quote and marked **Needs review**. Correcting the split or the
type recalculates the score, and a correction is never overwritten by a
later run.

Company requests are the source of the future-need signal:
`POST /api/company-requests` with `future_need` of `yes`, `no` or
`not_sure` — only `yes` counts.

## Where each skill goes, and what to do about it

The score says *where* a skill belongs; this says *what to do about it*, on
steps 4–6. The AI's only say is the type — it splits the skill and classifies it,
the quote is verified in code, and the methodist can correct both.

| Type | Example | Where it goes | What the screen then offers |
| --- | --- | --- | --- |
| Stable | Reading electrical diagrams, PLC diagnostics | Syllabus | the study plan already drafted for it: module, topic, hours, learning outcome, and the change proposal waiting on step 6 |
| Changing | A specific PLC model or software version | Short course | courses from the college's catalogue, each with the words it matched on; if nothing fits, the hours a new short course would take |
| Company-specific | One company's internal system | Training at that company | the companies that asked for it, with their quotes |
| Unclear | A new skill seen in one vacancy | Watch list | what is missing — employers, months of history, a future-need answer — and when to look again |

```
GET /api/stability/plans?lang=ru              every scored skill, act first, watch last
GET /api/stability/{skill_id}/plan?lang=ru    one skill
GET /api/courses?q=SCADA                      the catalogue itself
```

A methodist decision outranks the suggestion: decide "short course" for a skill
the score sends to the syllabus and the panel shows courses, not the plan that
was rejected. The service is `backend/app/services/routing_plan.py`; it reads
what the other services computed and calls no model.

### The course catalogue

`data/courses/courses_all_professions_2026_v3.xlsx` — 204 online courses across
twelve tracks, with the platform, the skills, a level, a duration and a link.
`scripts/export_courses.py` flattens it to JSON, which
`backend/app/services/course_catalog.py` reads. Replacing the workbook and
re-running that script is the whole update procedure.

Matching is code, not AI, and every weight is at the top of that module: the
product the employers named counts most (the base name without the release
counts less, and the release is then listed as missing), then the skill's own
wordings and aliases, then shared words, then the level. A course below the
threshold is not shown at all — with 204 courses something always overlaps a
little, and a weak suggestion costs the methodist more time than none. Each
suggestion carries the words it matched on, so a list is never a black box, and
the order is stable between runs.

## The AI layer (`backend/app/ai/`)

Person 2's module: extraction, skill merging, quote verification, scoring,
gaps, suggestions, levels, lesson plans, teachers and versions. It is a library
plus a CLI — the routers in `backend/app/routers/` are the HTTP surface.

### Run the AI layer

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest          # 282 tests
```

Everything below runs with **no API key and no network**:

```bash
.venv/bin/python -m app.ai.cli doctor                 # configuration and data status
.venv/bin/python -m app.ai.cli vacancies              # demand, duplicates, employers
.venv/bin/python -m app.ai.cli skill plc_diagnostics  # confidence breakdown + quotes
.venv/bin/python -m app.ai.cli gaps --lang en         # gaps, suggestions, match score
.venv/bin/python -m app.ai.cli gaps --ai              # same, with AI wording (guards applied)
.venv/bin/python -m app.ai.cli test                   # employer test, readiness
.venv/bin/python -m app.ai.cli levels plc_diagnostics # three levels, lesson plans
.venv/bin/python -m app.ai.cli teachers --module m3   # teacher shortlist
.venv/bin/python -m app.ai.cli syllabus               # DOCX/PDF extraction
.venv/bin/python -m app.ai.cli history                # approve, version, diff, restore
.venv/bin/python -m app.ai.cli flags                  # requirements for human review
.venv/bin/python -m app.ai.cli requests               # company requests, verified quotes, splits
.venv/bin/python -m app.ai.cli decide --all           # syllabus / course / watch list per skill
.venv/bin/python -m app.ai.cli course "Siemens TIA Portal V18"  # stability, course match, outline
.venv/bin/python -m app.ai.cli demo                   # DEMO_MODE readiness
```

## Setting up on Windows

One command does the virtualenv, the dependencies, `.env`, the database and the
tests. Run it from the repository folder:

```bash
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

Add `-Frontend` to install the npm packages too. It is safe to run again: it skips
what is already done and never overwrites `.env`.

Then put a model key in, without it appearing on screen or in your shell history:

```bash
powershell -ExecutionPolicy Bypass -File scripts\set-key.ps1
```

It asks the provider which models your key can use and writes `LLM_BASE_URL`,
`LLM_API_KEY` and `LLM_MODEL` into `.env`, which `.gitignore` covers. If the provider
rejects the key it writes nothing and says so, rather than leaving you to debug a 401.

## Enabling the AI

Copy `.env.example` to `.env` and set the key:

```bash
cp .env.example .env
# edit .env: LLM_API_KEY=...
```

Then record real answers once, so the demo works offline at full strength:

```bash
cd backend
.venv/bin/python scripts/record_demo.py      # writes app/ai/cache/
.venv/bin/python scripts/record_demo.py --only wording   # just the proposal wording
.venv/bin/python -m app.ai.cli demo --check  # exits 0 when everything is recorded
git add app/ai/cache && git commit -m "record AI answers for the demo"
```

`record_demo.py` records what the pipelines ask when they run on the fixtures. The
screens do not go through the fixtures: steps 4–6 read the seeded database, and the
facts that come out of it differ — a different employer count, a different module
title, a different quote order. The cache key is the hash of those facts, so a
fixture recording never replays on screen. Record the screens' own calls too:

```bash
cd backend
DEMO_MODE=false .venv/bin/python scripts/record_demo_app.py
```

On Windows, PowerShell sets the variable on its own line and the interpreter
lives under `Scripts`:

```bash
cd backend
$env:DEMO_MODE="false"; .venv\Scripts\python.exe scripts\record_demo_app.py
```

It walks the database through the same services the API calls — `services/explain.py`
for the "Why?" wording on steps 4 and 5, `services/ai_assist.py` for "Ask AI" on
step 6 — so every answer lands under the key the UI looks up. Commit
`backend/app/ai/cache/` afterwards, the same as above.

It is idempotent — an answer already cached is skipped unless you pass `--force` — and
it counts **answers actually written to the cache**, not calls that returned without an
error, so its summary cannot disagree with `cli demo --check`. The target is 33, not 35:
the two sample syllabi parse structurally, so `use_llm=True` never reaches the model and
there is nothing to record for them. `cli demo` lists those separately as optional.

To rehearse the run without a key, point `LLM_BASE_URL` at your own stub and send the
answers somewhere harmless:

```bash
AI_CACHE_DIR=/tmp/rehearsal LLM_API_KEY=stub LLM_BASE_URL=http://127.0.0.1:8765/v1 .venv/bin/python scripts/record_demo.py
```

On demo day set `DEMO_MODE=1`: recorded answers are replayed with no network.
Without a key **and** without recordings, extraction falls back to the skill
dictionary and every result carries an `llm_unavailable` warning — weaker, but
never invented, and never presented as the AI's work.

### The recorded answers are tied to the model name

Every cache key includes `LLM_MODEL`, so a recorded answer replays only while
that variable names the model that recorded it. On the demo machine the API key
can be removed and `DEMO_MODE` left on, but `LLM_MODEL` must stay exactly as it
was during recording - change it and the cache silently misses, every pipeline
falls back to its dictionary result, and nothing says so until the demo itself.
`python -m app.ai.cli demo --check` prints the model the cache belongs to.

## What the demo does without a key

Checked with `DEMO_MODE=1`, no key, and `LLM_BASE_URL` pointed at a dead port:
every CLI command, every API endpoint, and all four exports work, and the server
log shows **zero attempted model calls**.

| | with no key | what the recording adds |
|---|---|---|
| skill extraction from adverts | the dictionary finds 64 of the sample's 64 labelled mentions | wording the dictionary has never seen |
| quotes, duplicates, employer counts | exact | nothing: code does this |
| confidence, match, readiness, stability, routing | exact | nothing: code does this |
| gaps, courses, levels, tests, teachers, versions | full | nothing: code does this |
| topic titles and outcomes | templates, labelled as templates | the model's own wording |
| reading an uploaded .docx/.pdf syllabus | structural parse | better recovery from odd layouts |

So the key buys **wording quality, not capability**. Only three modules ever call
the model — `pipelines/vacancies.py`, `pipelines/syllabus.py`, `pipelines/enrich.py` —
and a test fails if a fourth starts to, because the recorder enumerates those three by
hand and DEMO_MODE would otherwise quietly fall back on demo day.

Pre-flight, the morning of the demo:

```bash
cd backend
.venv/bin/python -m app.ai.cli demo --check   # exits 0 only when every answer is recorded
```

## Layout

| Path | Owner | What |
|---|---|---|
| `backend/app/ai/` | P2 (AI) | extraction, merging, verification, scoring, suggestions |
| `backend/app/` (rest) | P1 | models, API, deployment |
| `frontend/` | P3, P4 | screens, i18n, accessibility |
| `data/demo/` | P5 | sample data, documents, exports |
| `docs/AI_PLAN.md` | P2 | the AI layer's plan and its API for the team |

Sample data is labelled `"sample data"` and real imports replace it.
