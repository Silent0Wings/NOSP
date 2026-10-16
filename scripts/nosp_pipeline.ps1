# nosp_pipeline.ps1 -- thin wrapper over tools/pipeline/run.py (pipeline-runner-orchestrator).
#
#   scripts\nosp_pipeline.ps1 [-Stages a,b,..] [-Views N] [-Rays M] [-Seed S] [-Epochs E]
#       [-RadiusScales L] [-Families F] [-ReplayFrames K] [-MinHeadroomPct P]
#       [-RunDir DIR] [-Resume] [-ForceTrain] [-Visual STAGE]
#
# Exit code = the orchestrator's: 0 PASS, 4 gate FAIL, 3 INCOMPLETE, 1 ERROR, 2 environment.
param(
    [string]$Stages = "",
    [int]$Views = 1000,
    [int]$Rays = 64,
    [int]$Seed = 1337,
    [int]$Epochs = 200,
    [string]$RadiusScales = "",
    [string]$Families = "",
    [int]$ReplayFrames = 300,
    [double]$MinHeadroomPct = -1,
    [string]$RunDir = "",
    [switch]$Resume,
    [switch]$ForceTrain,
    [string]$Visual = ""
)
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$VenvPy = Join-Path $ProjectRoot "tools\training\.venv\Scripts\python.exe"
if (-not (Test-Path $VenvPy)) {
    Write-Error "[nosp_pipeline] python venv not found: $VenvPy (create tools/training/.venv)"
    exit 2
}
$argv = @((Join-Path $ProjectRoot "tools\pipeline\run.py"),
          "--views", $Views, "--rays", $Rays, "--seed", $Seed, "--epochs", $Epochs,
          "--replay-frames", $ReplayFrames)
if ($Stages) { $argv += @("--stages", $Stages) }
if ($RadiusScales) { $argv += @("--radius-scales", $RadiusScales) }
if ($Families) { $argv += @("--families", $Families) }
if ($MinHeadroomPct -ge 0) { $argv += @("--min-headroom-pct", $MinHeadroomPct) }
if ($RunDir) { $argv += @("--run-dir", $RunDir) }
if ($Resume) { $argv += "--resume" }
if ($ForceTrain) { $argv += "--force-train" }
if ($Visual) { $argv += @("--visual", $Visual) }
& $VenvPy @argv
exit $LASTEXITCODE
