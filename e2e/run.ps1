<#
.SYNOPSIS
  Runs the Robot Framework E2E suite locally (Windows / PowerShell).

.DESCRIPTION
  Starts a fake Anthropic/Gemini API (e2e/mock_ai), applies the migrations to the TEST database, starts the backend
  with ONE uvicorn worker (it serves the built frontend, like production) and runs `robot`.
  The app database (DATABASE_URL) is never used: the suite needs TEST_DATABASE_URL (environment or backend/.env).

.EXAMPLE
  ./e2e/run.ps1                                 # build the frontend, run everything
  ./e2e/run.ps1 -SkipBuild -Headed              # reuse frontend/dist and watch the browser
  ./e2e/run.ps1 -RobotArgs "--include","smoke"  # extra arguments for robot
  ./e2e/run.ps1 -RobotArgs "--test","*Swipe*"
#>
[CmdletBinding()]
param(
    [switch]$SkipBuild,
    [switch]$Headed,
    [int]$AppPort = 8765,
    [int]$MockPort = 4010,
    [string[]]$RobotArgs = @()
)
$ErrorActionPreference = "Continue"  # native tools write notices to stderr; exit codes are checked explicitly
$root = Split-Path -Parent $PSScriptRoot
$e2e = Join-Path $root "e2e"
$backend = Join-Path $root "backend"
$results = Join-Path $e2e "results"
$env:PYTHONIOENCODING = "utf-8"   # some shells set an error-handler suffix that Python 3.13 rejects
$env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path", "User")

function Read-DotEnv([string]$name) {
    $file = Join-Path $backend ".env"
    if (-not (Test-Path $file)) { return $null }
    foreach ($line in Get-Content $file) {
        if ($line -match "^\s*$name\s*=\s*(.*)$") { return $Matches[1].Trim().Trim('"') }
    }
    return $null
}

# ---- the database: TEST only ----------------------------------------------------------------------------------------
$testUrl = if ($env:TEST_DATABASE_URL) { $env:TEST_DATABASE_URL } else { Read-DotEnv "TEST_DATABASE_URL" }
$appUrl = Read-DotEnv "DATABASE_URL"
if (-not $testUrl -or -not $testUrl.StartsWith("postgresql")) { throw "TEST_DATABASE_URL (a PostgreSQL URL for the test database) is required" }
if ($appUrl -and $appUrl -eq $testUrl) { throw "TEST_DATABASE_URL must differ from DATABASE_URL" }
if ($env:DATABASE_URL -and $env:DATABASE_URL -eq $testUrl) { throw "TEST_DATABASE_URL must differ from DATABASE_URL" }
$libpq = if ($env:LIBPQ_DIR) { $env:LIBPQ_DIR } else { Read-DotEnv "LIBPQ_DIR" }

# ---- python environments ------------------------------------------------------------------------------------------
$py = if ($env:E2E_PYTHON) { $env:E2E_PYTHON } else { Join-Path $e2e ".venv/Scripts/python.exe" }
if (-not (Test-Path $py)) {
    Write-Host "Creating e2e/.venv (Python 3.13 if available) ..."
    & py -3.13 -m venv (Join-Path $e2e ".venv") 2>$null
    if ($LASTEXITCODE -ne 0) { & python -m venv (Join-Path $e2e ".venv") }
}
$stamp = Join-Path $e2e ".venv/.deps-installed"
$reqHash = (Get-FileHash (Join-Path $e2e "requirements.txt")).Hash
if (-not (Test-Path $stamp) -or (Get-Content $stamp) -ne $reqHash) {
    & $py -m pip install --quiet --disable-pip-version-check -r (Join-Path $e2e "requirements.txt")
    if ($LASTEXITCODE -ne 0) { throw "pip install failed" }
    & $py -m Browser.entry init chromium
    if ($LASTEXITCODE -ne 0) { throw "rfbrowser init failed" }
    Set-Content $stamp $reqHash
}
$backendPy = Join-Path $backend ".venv/Scripts/python.exe"
if (-not (Test-Path $backendPy)) { throw "backend/.venv is missing (see CLAUDE.md)" }

# ---- frontend -----------------------------------------------------------------------------------------------------------
if (-not $SkipBuild -or -not (Test-Path (Join-Path $root "frontend/dist/index.html"))) {
    Push-Location (Join-Path $root "frontend")
    try {
        if (-not (Test-Path "node_modules")) { npm ci }
        npm run build
        if ($LASTEXITCODE -ne 0) { throw "frontend build failed" }
    } finally { Pop-Location }
}

New-Item -ItemType Directory -Force $results | Out-Null
$dataDir = Join-Path $results "app-data"
Remove-Item -Recurse -Force $dataDir -ErrorAction SilentlyContinue

# ---- environment shared by the backend and the migration step ------------------------------------------------------------
$env:DATABASE_URL = $testUrl            # the backend's database IS the test database
$env:SECRET_KEY = "e2e-secret-key-0123456789-abcdefghijklmnop"
$env:DATA_DIR = $dataDir
$env:DISABLE_SCHEDULER = "true"
$env:COOKIE_SECURE = "false"
$env:GOOGLE_CLIENT_ID = ""
$env:FRONTEND_DIST = Join-Path $root "frontend/dist"
if ($libpq) { $env:LIBPQ_DIR = $libpq }
# AI providers and Open Food Facts: nothing may leave the machine
$env:ANTHROPIC_BASE_URL = "http://127.0.0.1:$MockPort"
$env:GOOGLE_GEMINI_BASE_URL = "http://127.0.0.1:$MockPort"
$env:HTTPS_PROXY = "http://127.0.0.1:9"   # Open Food Facts (https) fails soft instead of reaching the internet
$env:HTTP_PROXY = "http://127.0.0.1:9"
$env:NO_PROXY = "127.0.0.1,localhost"

$procs = @()
try {
    Push-Location $backend
    try {
        & $backendPy -m alembic upgrade head 2>&1 | ForEach-Object { "$_" }
        if ($LASTEXITCODE -ne 0) { throw "alembic upgrade failed" }
    } finally { Pop-Location }

    Write-Host "Starting mock AI on :$MockPort and the app on :$AppPort ..."
    $procs += Start-Process -PassThru -WindowStyle Hidden -FilePath $py -ArgumentList @((Join-Path $e2e "mock_ai/server.py"), "--port", $MockPort) `
        -RedirectStandardOutput (Join-Path $results "mock-ai.log") -RedirectStandardError (Join-Path $results "mock-ai.err.log")
    # exactly one worker: APScheduler runs in-process in production (the scheduler itself is disabled here)
    $procs += Start-Process -PassThru -WindowStyle Hidden -WorkingDirectory $backend -FilePath $backendPy `
        -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", $AppPort, "--workers", "1") `
        -RedirectStandardOutput (Join-Path $results "backend.log") -RedirectStandardError (Join-Path $results "backend.err.log")

    foreach ($url in @("http://127.0.0.1:$MockPort/__mock/health", "http://127.0.0.1:$AppPort/api/health")) {
        $ok = $false
        for ($i = 0; $i -lt 60 -and -not $ok; $i++) {
            try { Invoke-RestMethod $url -TimeoutSec 2 | Out-Null; $ok = $true } catch { Start-Sleep -Milliseconds 500 }
        }
        if (-not $ok) { throw "$url did not come up, see e2e/results/*.log" }
    }

    & $py (Join-Path $e2e "scripts/check_test_names.py")
    if ($LASTEXITCODE -ne 0) { throw "test names check failed" }

    $headless = if ($Headed) { "False" } else { "True" }
    $robotCmd = @("-m", "robot", "--outputdir", $results, "--variable", "BASE_URL:http://127.0.0.1:$AppPort",
        "--variable", "MOCK_URL:http://127.0.0.1:$MockPort", "--variable", "HEADLESS:$headless") + $RobotArgs + @((Join-Path $e2e "tests"))
    & $py @robotCmd
    $exit = $LASTEXITCODE
} finally {
    foreach ($p in $procs) { if ($p -and -not $p.HasExited) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue } }
}
exit $exit
