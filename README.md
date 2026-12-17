# SkillSync

Help a college methodist update a syllabus using real employer demand.

**The AI only suggests. Nothing changes without the methodist's approval.**

Flow: syllabus + vacancies + mentor reviews + employer tests → skill gaps with
proof → suggested changes → methodist approves → updated syllabus as DOCX/PDF.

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
    scoring.py       confidence, match score, readiness  (all numbers)
    dedupe.py        duplicate vacancies, kept and labelled "excluded"
    skills.py        merges kk/ru/en wordings of one skill
    quotes.py        word-for-word quote verification
    gaps.py          evidence -> gap -> suggested change ("Why?" payload)
    levels.py        level detection, warnings, hours balance
    versions.py      applying approved changes, version history, restore
    teacher_match.py top-3 teachers by skill, level, language, free hours
    employer_tests.py analysis, readiness, practice test
    docx_export.py   DOCX (original formatting kept) and PDF via LibreOffice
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
