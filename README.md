# SkillSync

Helps a college methodist update a syllabus using real employer demand.
AI only suggests — nothing changes without the methodist's approval.

Demo scope: **Atyrau, Kazakhstan**, specialty **Industrial Automation**.
Region and specialty are data (`data/demo/`), not constants.

## Run the AI layer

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
.venv/bin/python -m app.ai.cli demo                   # DEMO_MODE readiness
```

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

On demo day set `DEMO_MODE=1`: recorded answers are replayed with no network.
Without a key **and** without recordings, extraction falls back to the skill
dictionary and every result carries an `llm_unavailable` warning — weaker, but
never invented, and never presented as the AI's work.

## Layout

| Path | Owner | What |
|---|---|---|
| `backend/app/ai/` | P2 (AI) | extraction, merging, verification, scoring, suggestions |
| `backend/app/` (rest) | P1 | models, API, deployment |
| `frontend/` | P3, P4 | screens, i18n, accessibility |
| `data/demo/` | P5 | sample data, documents, exports |
| `docs/AI_PLAN.md` | P2 | the AI layer's plan and its API for the team |

Sample data is labelled `"sample data"` and real imports replace it.
