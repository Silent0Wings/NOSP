param([string]$Model1 = $env:NOSP_GATE_MODEL1, [switch]$AllowPreflightFail)
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

Write-Host "===================================================" -ForegroundColor Cyan
Write-Host "[NOSP] Running Headless Microbenchmarks" -ForegroundColor Cyan
Write-Host "===================================================" -ForegroundColor Cyan

$BenchExe = Join-Path $ProjectRoot "build\bin\nosp_benchmark.exe"

if (-not (Test-Path $BenchExe)) {
    Write-Host "[NOSP] Benchmark executable not found. Building with benchmarks enabled..." -ForegroundColor Yellow
    & "$PSScriptRoot\build.ps1" -Reconfigure
    if ($LASTEXITCODE -ne 0) {
        Write-Error "[NOSP] Benchmark build failed."
        exit 1
    }
}

$ResultsDir = Join-Path $ProjectRoot ".ignore\benchmark_results"
if (-not (Test-Path $ResultsDir)) {
    New-Item -ItemType Directory -Path $ResultsDir -Force | Out-Null
}

$OutputFile = Join-Path $ResultsDir "benchmark_latest.json"

# Hardware preflight (.ignore/HARDWARE_ENVIRONMENT_WARNING.md): machine, AC power
# and CPU load are recorded next to the results; a FAIL (exit 4) stops the run
# unless -AllowPreflightFail is given.
$PreflightMd = Join-Path $ResultsDir "benchmark_latest_preflight.md"
$Py = Join-Path $ProjectRoot "tools\training\.venv\Scripts\python.exe"
if (-not (Test-Path $Py)) { $Py = "python" }
& $Py (Join-Path $ProjectRoot "tools\bench\preflight.py") --md $PreflightMd
$PreflightRc = $LASTEXITCODE
if ($PreflightRc -eq 4 -and -not $AllowPreflightFail) {
    Write-Error "[NOSP] Hardware preflight FAILED: nothing was run (pass -AllowPreflightFail to run anyway)."
    exit 4
} elseif ($PreflightRc -eq 4) {
    Add-Content -Path $PreflightMd -Value "`n**Ran despite preflight FAIL (-AllowPreflightFail).**"
} elseif ($PreflightRc -ne 0) {
    Write-Error "[NOSP] Hardware preflight could not run (exit $PreflightRc)."
    exit $PreflightRc
}

Write-Host "[NOSP] Running $BenchExe..." -ForegroundColor Green
& $BenchExe --benchmark_out=$OutputFile --benchmark_out_format=json

# performance-acceptance-gate `measured-inputs`: the gate evaluates only measured,
# hashed inputs. A Model 1 ONNX is required (-Model1 or $env:NOSP_GATE_MODEL1);
# without one the gate is INCOMPLETE (exit 3), never a default PASS.

Write-Host "`n[NOSP] Running Performance Acceptance Gate (measured inputs)..." -ForegroundColor Green
if (-not $Model1 -or -not (Test-Path $Model1)) {
    Write-Host "[NOSP] Gate INCOMPLETE: pass -Model1 <bound Model 1 .onnx> (or set NOSP_GATE_MODEL1)." -ForegroundColor Yellow
    exit 3
}
$GateDir = Join-Path $ResultsDir ("gate_run_" + (Get-Date -Format "yyyyMMdd_HHmmss"))
New-Item -ItemType Directory -Path $GateDir -Force | Out-Null
$Replay = Join-Path $ProjectRoot "build\bin\nosp_runtime_replay.exe"
& $Replay --model $Model1 --model-type model1 --out (Join-Path $GateDir "replay") --path slow_orbit --frames 4000 --rays 32
if ($LASTEXITCODE -ne 0) { Write-Error "[NOSP] runtime replay failed ($LASTEXITCODE)"; exit 1 }
& $Py (Join-Path $ProjectRoot "tools\bench\collect_gate_inputs.py") --replay-prefix (Join-Path $GateDir "replay") `
    --path slow_orbit --backend "Model 1 ($Model1)" --ctest-dir (Join-Path $ProjectRoot "build") `
    --out (Join-Path $GateDir "gate_inputs.json")
if ($LASTEXITCODE -ne 0) { Write-Error "[NOSP] collecting gate inputs failed ($LASTEXITCODE)"; exit 1 }
& $BenchExe --gate --inputs (Join-Path $GateDir "gate_inputs.json") --gate-out $GateDir --benchmark_filter=none
exit $LASTEXITCODE
