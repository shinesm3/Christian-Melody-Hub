$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $repo

if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw 'FFmpeg is missing and winget is unavailable. Install FFmpeg and reopen PowerShell.'
    }
    winget install --exact --id Gyan.FFmpeg
    if ($LASTEXITCODE -ne 0) { throw 'FFmpeg installation failed. Reopen PowerShell and rerun this setup.' }
}
Write-Host "Found $(ffmpeg -version | Select-Object -First 1)"

$pythonCommand = $null
$pythonArgs = @()
$launcher = Get-Command py -ErrorAction SilentlyContinue
if ($launcher) {
    try {
        $python310 = & $launcher.Source -3.10 --version 2>$null
        if ($LASTEXITCODE -eq 0) {
            $pythonCommand = $launcher.Source
            $pythonArgs = @('-3.10')
            Write-Host $python310
        }
    } catch {
        # Windows PowerShell 5.1 promotes stderr from native programs to errors.
        # A missing Python 3.10 runtime should fall through to the installed python.exe.
    }
}
if (-not $pythonCommand) {
    $installedPython = Get-Command python -ErrorAction SilentlyContinue
    if (-not $installedPython) { throw 'Python 3.10 or 3.11 is required. Install it from python.org, then rerun this setup.' }
    $versionText = & $installedPython.Source --version 2>&1
    if ($LASTEXITCODE -ne 0 -or $versionText -notmatch 'Python 3\.(10|11)\.') {
        throw "Python 3.10 or 3.11 is required. Found: $versionText"
    }
    $pythonCommand = $installedPython.Source
    Write-Host "Using installed $versionText (workflow uses Python 3.10)."
}

$venvRoot = Join-Path $env:USERPROFILE 'Documents\Codex\.venvs\cmh-quiz'
$venvPython = Join-Path $venvRoot 'Scripts\python.exe'
if (-not (Test-Path $venvPython)) {
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $venvRoot) | Out-Null
    & $pythonCommand @pythonArgs -m venv $venvRoot
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the Python virtual environment.' }
}
$python = $venvPython
& $python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw 'Could not upgrade pip.' }
& $python -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
if ($LASTEXITCODE -ne 0) { throw 'PyTorch CPU installation failed.' }
& $python -m pip install -r requirements-local.txt
if ($LASTEXITCODE -ne 0) { throw 'IndicF5 or project dependency installation failed.' }
Write-Host ''
Write-Host 'Local Python environment is ready.'
Write-Host 'Next: copy .env.local.example to .env.local, add your existing voice recording and its exact transcript, then sign in using the Python CLI command in README_LOCAL_WINDOWS.md.'
Write-Host 'No GitHub Actions workflow or YouTube upload was started.'

