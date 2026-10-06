# =============================================================================
# Agent dispatcher for the NOSP orchestration run.
# =============================================================================
# Boots one DeepSeek Harness agent as an independent headless session in the
# NOSP workspace, routed to a specific provider by a patch overlay, with full
# tool access. Intended to be started as a background PowerShell job so several
# agents can run concurrently.
#
#   .ignore/agent_patches/dispatch.ps1 -Agent <name> -Patch <provider.yml> -Task <directive.md>
#
# The directive is passed by path rather than inline so the Windows command line
# stays far below its length limit; the agent reads the file itself.
# =============================================================================
param(
    [Parameter(Mandatory = $true)][string]$Agent,
    [Parameter(Mandatory = $true)][string]$Patch,
    [Parameter(Mandatory = $true)][string]$Task,
    [string]$RepoRoot = 'C:\Users\silent\Github\NOSP-'
)

$ErrorActionPreference = 'Continue'

# The desktop application's own home: profiles, credentials, sessions.
$env:DSH_HOME = 'C:\Users\silent\AppData\Roaming\com.deepseek.harness'
# These agents edit this repository, so they need unrestricted file access.
$env:DSH_PERMISSION_MODE = 'danger-full-access'

$bin = 'C:\Users\silent\AppData\Local\DeepSeek Harness\resources\backend\app\lib\bin.js'

$logDir = Join-Path $RepoRoot '.ignore\agent_patches\logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$logPath = Join-Path $logDir "$Agent.log"

$taskAbs = (Resolve-Path $Task).Path
$patchAbs = (Resolve-Path $Patch).Path -replace '\\', '/'

$prompt = "Read the file $taskAbs completely with the read tool, then carry out exactly the instructions it contains. That file is your complete directive for this session: it names your goal, your exclusive file ownership, your acceptance criteria and how to report. Work autonomously to completion; do not stop to ask the user questions. When you are finished, print a final summary that begins with the line 'AGENT RESULT: $Agent' and states, for each deliverable, either the evidence that it works or the exact blocker that stopped you."

Write-Host "=== dispatched agent '$Agent' (log: $logPath) ===" -ForegroundColor Cyan
Write-Host "provider patch: $patchAbs" -ForegroundColor DarkGray
Write-Host "directive     : $taskAbs" -ForegroundColor DarkGray

Push-Location $RepoRoot
try {
    & node $bin --profile headless --patch $patchAbs $prompt *>&1 | Tee-Object -FilePath $logPath
    $code = $LASTEXITCODE
} finally {
    Pop-Location
}

Write-Host "=== agent '$Agent' exited with code $code ===" -ForegroundColor Cyan
exit $code
