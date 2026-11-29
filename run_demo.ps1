# PeerQuest Local Demo Launcher (Windows PowerShell)
$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendPython = Join-Path $RepoRoot "backend\.venv\Scripts\python.exe"
$FrontendDir = Join-Path $RepoRoot "frontend"

if (-not (Test-Path $BackendPython)) {
    Write-Error "Missing backend virtual environment at $BackendPython. Create it and install backend\requirements.txt first."
    exit 1
}

if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
    Write-Host "Installing frontend npm dependencies..."
    npm --prefix $FrontendDir install
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Host "Starting PeerQuest FastAPI Backend on http://localhost:8000 ..."
Start-Process powershell -WorkingDirectory $RepoRoot -ArgumentList @(
    "-NoExit",
    "-Command",
    "& '$BackendPython' -m uvicorn backend.service.main:app --reload --host 127.0.0.1 --port 8000"
)

$NextDir = Join-Path $FrontendDir ".next"
if (Test-Path (Join-Path $NextDir "BUILD_ID")) {
    Write-Host "Clearing production .next cache before starting dev server..."
    Remove-Item -Recurse -Force $NextDir
}

Write-Host "Starting PeerQuest Next.js Frontend on http://localhost:3000 ..."
Start-Process powershell -WorkingDirectory $FrontendDir -ArgumentList @(
    "-NoExit",
    "-Command",
    "npm run dev"
)

Write-Host ""
Write-Host "PeerQuest Demo Ready:"
Write-Host "  Frontend UI : http://localhost:3000"
Write-Host "  Backend API : http://localhost:8000/docs"
Write-Host "  Demo PDFs   : content\demo_lectures\IN0007_Ch06_Suchstrukturen.pdf + IN0007_Aufgabenblatt_07.pdf"
