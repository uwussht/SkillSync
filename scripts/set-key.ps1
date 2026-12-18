<#
.SYNOPSIS
    Put an LLM key into .env without it appearing on screen or in your history.

.DESCRIPTION
        powershell -ExecutionPolicy Bypass -File scripts\set-key.ps1

    The key is typed, not pasted into a command, so it does not land in your
    PowerShell history, in a screenshot, or in a chat message. .env is in
    .gitignore, so it is not committed either.

    Afterwards it asks the provider which models the key can use, which is the
    quickest way to find the right LLM_MODEL - and proof the key works at all.
#>
[CmdletBinding()]
param(
    [string]$BaseUrl,
    [string]$Model
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $root '.env'

if (-not (Test-Path $envFile)) {
    if (-not (Test-Path (Join-Path $root '.env.example'))) {
        throw "No .env.example in $root - are you running this inside the repository?"
    }
    Copy-Item (Join-Path $root '.env.example') $envFile
    Write-Host "created .env from .env.example" -ForegroundColor Green
}

if (-not $BaseUrl) {
    Write-Host ''
    Write-Host 'Which endpoint? Press Enter for Google Gemini (free key, no card).' -ForegroundColor Cyan
    Write-Host '  Gemini      https://generativelanguage.googleapis.com/v1beta/openai'
    Write-Host '  Groq        https://api.groq.com/openai/v1'
    Write-Host '  OpenRouter  https://openrouter.ai/api/v1'
    Write-Host '  xAI / Grok  https://api.x.ai/v1'
    Write-Host '  alem.ai     https://llm.alem.ai/v1'
    Write-Host '  OpenAI      https://api.openai.com/v1'
    $BaseUrl = Read-Host 'LLM_BASE_URL'
    if (-not $BaseUrl) { $BaseUrl = 'https://generativelanguage.googleapis.com/v1beta/openai' }
}

# A host on its own ("alem.ai") is not a URL. httpx refuses it with "Request URL
# is missing an 'http://' or 'https://' protocol" at the moment of the call, long
# after this script has written it, so catch it here where it can still be fixed.
if ($BaseUrl -notmatch '^https?://') {
    throw "LLM_BASE_URL must start with http:// or https:// - you gave '$BaseUrl'. Copy the whole endpoint, e.g. https://llm.alem.ai/v1. Nothing was written."
}

Write-Host ''
Write-Host 'Paste the key. It will not be shown.' -ForegroundColor Cyan
$secure = Read-Host 'LLM_API_KEY' -AsSecureString
$key = [System.Net.NetworkCredential]::new('', $secure).Password

# A key pasted from a browser often carries a trailing newline, and sometimes a
# zero-width character from the page. Either one makes the Authorization header
# illegal - "Specified value has invalid Control characters" - and would be
# written into .env as a broken line, so strip them before anything uses the key.
$clean = ($key -replace '[\u0000-\u001F\u007F\u00A0\u200B-\u200D\uFEFF]', '').Trim()
if ($clean -ne $key) {
    Write-Host '    (stripped whitespace or an invisible character from the key)' -ForegroundColor Yellow
    $key = $clean
}
if (-not $key) { throw 'No key given; nothing was changed.' }
if ($key.Length -lt 20) {
    throw "That key is only $($key.Length) characters, which is too short to be real - if you pasted with Ctrl+V and nothing appeared, use right-click to paste instead. Nothing was written."
}
Write-Host "    got a key of $($key.Length) characters" -ForegroundColor Green

# Ask the provider what this key can actually use, before writing anything.
Write-Host ''
Write-Host "Asking $BaseUrl which models this key can use..." -ForegroundColor Cyan
$models = @()
try {
    $response = Invoke-RestMethod -Uri "$($BaseUrl.TrimEnd('/'))/models" -Headers @{
        Authorization = "Bearer $key"
    } -TimeoutSec 30
    $models = @($response.data | ForEach-Object { $_.id })
    if ($models.Count -gt 0) {
        Write-Host "    the key works. Models available:" -ForegroundColor Green
        $models | ForEach-Object { Write-Host "      $_" }
    } else {
        Write-Host "    the key works, but the endpoint listed no models." -ForegroundColor Yellow
    }
}
catch {
    $status = $_.Exception.Response.StatusCode.value__
    if ($status -eq 401 -or $status -eq 403) {
        throw "The provider rejected the key ($status). Either the key is wrong, or it belongs to a different endpoint than $BaseUrl. Nothing was written."
    }
    Write-Host "    could not list models ($($_.Exception.Message))." -ForegroundColor Yellow
    Write-Host "    carrying on - but the key is UNVERIFIED: this did not reach the" -ForegroundColor Yellow
    Write-Host "    provider, so nothing here says the key is good. The recorder will." -ForegroundColor Yellow
}

if (-not $Model) {
    if ($models.Count -eq 1) {
        $Model = $models[0]
        Write-Host "    using the only model offered: $Model" -ForegroundColor Green
    } else {
        Write-Host ''
        $Model = Read-Host 'LLM_MODEL (copy one from the list above)'
        if (-not $Model) { throw 'No model given; nothing was changed.' }
    }
}

# Rewrite the three lines in place, keeping every other line as it is.
$wanted = [ordered]@{
    LLM_BASE_URL = $BaseUrl
    LLM_API_KEY  = $key
    LLM_MODEL    = $Model
}
$lines = [System.Collections.Generic.List[string]](Get-Content -LiteralPath $envFile)
foreach ($name in $wanted.Keys) {
    $done = $false
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -match "^\s*$name\s*=") {
            $lines[$i] = "$name=$($wanted[$name])"
            $done = $true
            break
        }
    }
    if (-not $done) { $lines.Add("$name=$($wanted[$name])") }
}
Set-Content -LiteralPath $envFile -Value $lines -Encoding utf8

Write-Host ''
Write-Host "Wrote LLM_BASE_URL, LLM_API_KEY and LLM_MODEL to .env (.gitignore covers it)." -ForegroundColor Green
Write-Host @"

Next:

    cd backend
    .venv\Scripts\python.exe -m app.ai.cli doctor
    .venv\Scripts\python.exe scripts\record_demo.py
    .venv\Scripts\python.exe -m app.ai.cli demo --check

"@ -ForegroundColor Cyan
