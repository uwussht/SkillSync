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
