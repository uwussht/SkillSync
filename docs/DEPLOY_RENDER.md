# Putting SkillSync online for free, on Render

Render runs the app on their computer and gives it a web address, so judges
can open it on their own devices. Both services below are on Render's free
plan: no card.

## What you do

1. Sign in at **render.com** with GitHub.
2. **New → Blueprint**, and choose `uwussht/SkillSync`.
3. Render reads `render.yaml` at the root and offers two services:
   - **skillsync-api** — the FastAPI backend, built from `backend/Dockerfile`
   - **skillsync-web** — the interface, built with `npm run build`
4. **Apply**. The first build takes roughly 10–15 minutes, because the API
   image installs LibreOffice.
5. Open the address of **skillsync-web**.

Nothing else to fill in. The two services find each other: the interface is
told the API's address, and the API is told to accept the interface's origin.

Every push to `main` rebuilds both.

## What the free plan costs you

Three things, all worth knowing before you present:

**It sleeps.** After 15 minutes with no traffic the API shuts down. The next
visitor waits about a minute on a blank screen. *Open the link yourself a
minute before you present*, and it stays awake while you use it.

**It forgets.** The free plan has no kept disk, so a syllabus you upload is
gone after a restart. `SEED_ON_STARTUP=true` puts the sample dataset back, so
the demo always works — but it is a demo, not storage.

**PDF export may fail.** The free plan gives 512 MB of memory and LibreOffice
is heavy. DOCX export is pure Python and always works. If a PDF fails, the API
says so rather than hanging.

None of the three apply when you run it on your own laptop with
`docker compose up`, which stays the better choice if you present from your
own screen.

## If you move off the free plan

A paid instance with a disk mounted at `/data` fixes sleeping, forgetting and
the memory limit at once — the image already keeps the database and uploads
under `/data` and declares it a volume. Nothing in the code changes.

## Running it elsewhere

`render.yaml` is the only Render-specific file. The container takes its port
from `$PORT` and falls back to 8000, so it also runs unchanged under
`docker compose`, on a plain VM, or on any host that sets `$PORT`.
