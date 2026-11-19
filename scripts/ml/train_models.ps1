# train_models.ps1 -- DEPRECATED (pipeline-runner-orchestrator, 2026-10-16).
#
# The old script looked for tools that do not exist (export_onnx.py, an
# unscaffolded Model 2 path) and still printed "finished" with exit 0. It now
# forwards to the orchestrator's train + export stages, which need an existing
# run directory whose collect / audit-headroom stages already ran:
#
#   scripts\train_models.ps1 -RunDir .ignore\pipeline_runs\<stamp> [-Epochs E]
#
# It never reports success it did not measure: a missing venv, a missing run
# directory or a missing upstream stage is a non-zero exit (2 / 3), and the
# orchestrator's own exit code is returned unchanged.
param(
    [string]$RunDir = "",
    [int]$Epochs = 200
)
Write-Warning "[NOSP] scripts\train_models.ps1 is deprecated; use scripts\nosp_pipeline.ps1 -Stages train,export -RunDir <run> -Resume"
$ProjectRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$VenvPy = Join-Path $ProjectRoot "tools\training\.venv\Scripts\python.exe"
if (-not (Test-Path $VenvPy)) {
    Write-Error "[NOSP] python venv not found: $VenvPy"
    exit 2
}
if (-not $RunDir -or -not (Test-Path (Join-Path $RunDir "pipeline_manifest.json"))) {
    Write-Error "[NOSP] -RunDir must name a pipeline run directory with a manifest (run scripts\nosp_pipeline.ps1 first)"
    exit 3
}
& (Join-Path $PSScriptRoot "..\nosp_pipeline.ps1") -Stages "train,export" -RunDir $RunDir -Resume -Epochs $Epochs
exit $LASTEXITCODE
