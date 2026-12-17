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

## Running with Docker

Two images: `api` (FastAPI + LibreOffice + DejaVu fonts, for DOCX/PDF export)
and `web` (the built frontend served by nginx, which also proxies `/api/` to
the API container).

```bash
cp .env.docker.example .env.docker
docker compose --env-file .env.docker up --build
```

Then open <http://localhost:8080>. The API is reachable through the same
origin at <http://localhost:8080/api/health>, so no CORS setup is needed.

The database and exported files live in the named volume `skillsync-data`
(`/data` inside the container), so they survive `docker compose down`. To start
from a clean slate: `docker compose down -v`.

Useful variables in `.env.docker`:

| Variable | Default | Meaning |
| --- | --- | --- |
| `WEB_PORT` | `8080` | Host port for the interface |
| `DEMO_MODE` | `true` | `true` makes no network calls; AI answers come from the saved demo cache |
| `LLM_API_KEY` | empty | Set it and `DEMO_MODE=false` to call a real provider |
| `LLM_BASE_URL` / `LLM_MODEL` | `https://llm.alem.ai/v1`, `gpt-4o-mini` | Provider endpoint and model |
| `DEFAULT_REGION` / `DEFAULT_SPECIALTY` | `Atyrau`, `Industrial Automation` | Demo defaults — data, not hardcoded |
| `SEED_ON_STARTUP` | `true` | Load the labelled sample data on first start |

## Deploying from GitLab

`.gitlab-ci.yml` has three stages:

1. **test** — `backend:tests` runs the pytest suite (with LibreOffice and the
   fonts installed, so the export tests run too); `frontend:build` runs
   `npm ci && npm run build` and keeps `dist/` as an artifact.
2. **build** — builds both images with docker-in-docker and pushes them to the
   project's GitLab Container Registry as
   `$CI_REGISTRY_IMAGE/api` and `$CI_REGISTRY_IMAGE/web`, tagged with the
   commit SHA (and `latest` on the default branch and tags).
3. **deploy** — `deploy:server` is **manual**. It connects over SSH to your
   server and runs `docker compose -f docker-compose.prod.yml pull && up -d`
   there; `docker-compose.prod.yml` pulls the registry images instead of
   building.

CI/CD variables to set in **Settings → CI/CD → Variables**:

| Variable | Type | Example / note |
| --- | --- | --- |
| `SSH_PRIVATE_KEY` | file or variable, protected | Key allowed to log in on the server |
| `DEPLOY_HOST` | variable | `deploy@203.0.113.10` |
| `DEPLOY_PATH` | variable | `/srv/skillsync` — must contain `docker-compose.prod.yml` and `.env.docker` |
| `LLM_API_KEY` | variable, protected + masked | Only if you turn `DEMO_MODE` off |

`CI_REGISTRY*` variables are provided by GitLab itself. On the server, copy
`docker-compose.prod.yml` and your `.env.docker` into `DEPLOY_PATH` once, and
make sure the deploy user can run `docker`.

Pointing this repository at GitLab:

```bash
git remote add gitlab git@gitlab.com:<your-group>/skillsync.git
```

```bash
git push -u gitlab claude/peaceful-tesla-tjtmox
```

Pushing to GitLab has to be done from your own machine or from GitHub — this
session has no GitLab credentials.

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

### What the demo does without a key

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

## Putting it online for free

`render.yaml` deploys the API and the interface to Render's free plan, with no
card. The steps, and the three things the free plan costs you, are in
[docs/DEPLOY_RENDER.md](docs/DEPLOY_RENDER.md).
