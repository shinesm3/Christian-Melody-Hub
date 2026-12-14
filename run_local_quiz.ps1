param([string]$QuestionId = '001',[switch]$ReuseAudio)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $repo

$python = Join-Path $env:USERPROFILE 'Documents\Codex\.venvs\cmh-quiz\Scripts\python.exe'
$tokenPath = Join-Path $env:USERPROFILE '.cache\huggingface\token'
if (-not (Test-Path -LiteralPath $python)) { throw "Project Python not found: $python" }
if (-not (Test-Path -LiteralPath $tokenPath)) { throw 'Hugging Face is not signed in. Use the Python CLI login command in README_LOCAL_WINDOWS.md.' }

$env:HF_HOME = Join-Path $env:USERPROFILE 'Documents\Codex\.hf-cache\cmh-quiz'
$env:HF_TOKEN = [System.IO.File]::ReadAllText($tokenPath).Trim()
$pythonArgs = @('-u', '.\cmh\quiz_short.py', '--local')
if ($QuestionId) { $pythonArgs += @('--question-id', $QuestionId) }
if ($ReuseAudio) { $pythonArgs += '--reuse-audio' }

try {
    & $python @pythonArgs
    $exitCode = $LASTEXITCODE
} finally {
    Remove-Item Env:HF_TOKEN -ErrorAction SilentlyContinue
    Remove-Item Env:HF_HOME -ErrorAction SilentlyContinue
}
exit $exitCode

