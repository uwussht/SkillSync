<#
.SYNOPSIS
    Set up SkillSync on Windows: virtualenv, dependencies, .env, database, checks.

.DESCRIPTION
    Run it from anywhere; it works out the repository root from its own location.
    Safe to run again - it skips what is already done and never overwrites .env.

        powershell -ExecutionPolicy Bypass -File scripts\setup.ps1

    Add -Frontend to install the npm packages too (needs Node.js).
#>
[CmdletBinding()]
param(
    [switch]$Frontend,
    [switch]$SkipTests
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$venv = Join-Path $backend '.venv'
$py = Join-Path $venv 'Scripts\python.exe'

function Step($text) { Write-Host "`n==> $text" -ForegroundColor Cyan }
function Good($text) { Write-Host "    $text" -ForegroundColor Green }
function Warn($text) { Write-Host "    $text" -ForegroundColor Yellow }

Step 'Checking Python'
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) { $python = Get-Command python3 -ErrorAction SilentlyContinue }
if (-not $python) {
    throw "Python not found. Install Python 3.11 or newer from https://www.python.org/downloads/ (tick 'Add python.exe to PATH'), then run this again."
}
$version = & $python.Source -c "import sys; print('%d.%d' % sys.version_info[:2])"
Good "python $version at $($python.Source)"
$parts = $version.Split('.')
if ([int]$parts[0] -lt 3 -or ([int]$parts[0] -eq 3 -and [int]$parts[1] -lt 11)) {
    throw "Python $version is too old; SkillSync needs 3.11 or newer."
}

Step 'Creating the virtualenv'
if (Test-Path $py) {
    Good '.venv already exists'
} else {
    & $python.Source -m venv $venv
    Good "created $venv"
}

Step 'Installing backend dependencies'
& $py -m pip install --upgrade pip --quiet
& $py -m pip install -r (Join-Path $backend 'requirements.txt') --quiet
if ($LASTEXITCODE -ne 0) { throw 'pip install failed - see the output above.' }
Good 'installed'

Step 'Configuration (.env)'
$envFile = Join-Path $root '.env'
if (Test-Path $envFile) {
    Good '.env already exists - leaving it alone'
} else {
    Copy-Item (Join-Path $root '.env.example') $envFile
    Good 'created .env from .env.example (DEMO_MODE=true, no key needed)'
}

Step 'Seeding the database'
Push-Location $backend
try {
    & $py -c @'
from app.db import Base, engine, SessionLocal
import app.models
from app.seed.loader import seed_all
Base.metadata.create_all(engine)
db = SessionLocal()
out = seed_all(db)
db.commit()
print("    seeded:", out["vacancies"], "vacancies,", out["company_requests"], "company requests")
'@
    if ($LASTEXITCODE -ne 0) { throw 'seeding failed - see the output above.' }

    if (-not $SkipTests) {
        Step 'Running the tests (about a minute)'
        & $py -m pytest -q
        if ($LASTEXITCODE -ne 0) { Warn 'some tests failed - the app still runs, but tell Claude' }
        else { Good 'all green' }
    }

    Step 'AI configuration'
    & $py -m app.ai.cli doctor
}
finally { Pop-Location }

if ($Frontend) {
    Step 'Installing frontend packages'
    $npm = Get-Command npm -ErrorAction SilentlyContinue
    if (-not $npm) {
        Warn 'npm not found. Install Node.js from https://nodejs.org/ and run this again with -Frontend.'
    } else {
        Push-Location (Join-Path $root 'frontend')
        try {
            & npm install
            if ($LASTEXITCODE -ne 0) { Warn 'npm install failed - see the output above.' }
            else { Good 'installed' }
        }
        finally { Pop-Location }
    }
}

Write-Host @"

Done. To start the app:

    cd backend
    .venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

    cd frontend
    npm run dev

To use a real model, put the key in .env with:

    powershell -ExecutionPolicy Bypass -File scripts\set-key.ps1

"@ -ForegroundColor Cyan
