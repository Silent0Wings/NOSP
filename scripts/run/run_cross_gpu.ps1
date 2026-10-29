<#
.SYNOPSIS
  Cross-GPU transfer benchmark runner (plan_cross_gpu_transfer_benchmark.md, Stage 1 Item 2).

.DESCRIPTION
  Runs the IDENTICAL nosp_neural_index_demo bench procedure on this machine and writes
  .ignore/benchmark_results/cross_gpu/<Machine>.md with the machine metadata and per-pass
  tables. Raw demo reports are kept next to it as <Machine>/<config>_p<k>.txt.

  Procedure: capture metadata, a 30 s warm-up (unrecorded bench runs of the first
  configuration, so clocks and temperature settle), then 5 measured passes over the
  configuration matrix (10k @ draw-cap 500 / 1000 / 2000, 1k @ default cap), every run
  with --bench-gpu timer so the per-pass GPU times (the primary cross-GPU comparison;
  Total Frame may be compositor-paced) are captured. Odd passes walk the matrix forward,
  even passes backward (ABBA), so drift does not line up with one configuration.

  It opens a window for every run, so it refuses to start without -Approved (standing
  rule: ask before windowed / long runs). It does NOT build anything.

  Compare machines by RANKING and qualitative conclusions only; never by ratios
  normalised to another GPU.

.PARAMETER Machine     Short id used in file names, e.g. "intel155u-ac" or "rtx3080-ac".
.PARAMETER ExpectGpu   Text the demo's GL renderer must contain (hybrid laptops can pick
                       the wrong GPU); a mismatch marks the record INVALID and exits 1.
.PARAMETER Exe         Path to nosp_neural_index_demo.exe.
.PARAMETER Frames      Recorded frames per run (default 1200, so 1 % low = 12 frames).
.PARAMETER Passes      Measured passes (default 5).
.PARAMETER WarmupSeconds  Unrecorded warm-up (default 30).
.PARAMETER Approved    Required to launch the windowed runs.

.NOTES
  Exit codes: 0 ok, 1 a run failed / wrong GPU, 3 bad usage / not approved.
#>
param(
    [Parameter(Mandatory = $true)][string]$Machine,
    [Parameter(Mandatory = $true)][string]$ExpectGpu,
    [string]$Exe = "",
    [int]$Frames = 1200,
    [int]$Passes = 5,
    [int]$WarmupSeconds = 30,
    [switch]$Approved
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $ProjectRoot

if ($Machine -notmatch '^[A-Za-z0-9._-]+$') { Write-Error "-Machine must match [A-Za-z0-9._-]+"; exit 3 }
if ($Frames -lt 1200) { Write-Error "-Frames must be >= 1200 (plan: 1 % low needs >= 12 frames, 0.1 % low >= 1000)"; exit 3 }
if ($Passes -lt 1 -or $WarmupSeconds -lt 0) { Write-Error "-Passes must be >= 1 and -WarmupSeconds >= 0"; exit 3 }
if (-not $Exe) { $Exe = Join-Path $ProjectRoot "build\examples\spatial_indexing\nosp_neural_index_demo.exe" }
if (-not (Test-Path $Exe)) { Write-Error "Demo executable not found: $Exe (build it first; this script does not build)"; exit 3 }
if (-not $Approved) {
    Write-Error "Refusing to launch windowed benchmark runs without -Approved."
    exit 3
}

# --- Metadata -----------------------------------------------------------------
$gpus = @(Get-CimInstance Win32_VideoController)
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$os = Get-CimInstance Win32_OperatingSystem
$batt = @(Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue)
$powerPlan = (powercfg /getactivescheme) -join " "
$acState = if ($batt.Count -eq 0) { "no battery (desktop or AC-only)" }
           elseif ($batt[0].BatteryStatus -in 2, 6, 7, 8, 9) { "AC (battery status $($batt[0].BatteryStatus), charge $($batt[0].EstimatedChargeRemaining) %)" }
           else { "BATTERY (status $($batt[0].BatteryStatus), charge $($batt[0].EstimatedChargeRemaining) %) -- INVALID for a benchmark" }
$gitSha = (git rev-parse --short HEAD 2>$null)
if (-not $gitSha) { $gitSha = "unknown" }
$gitDirty = if ((git status --porcelain 2>$null)) { "dirty" } else { "clean" }
$exeInfo = Get-Item $Exe
$exeHash = (Get-FileHash $Exe -Algorithm SHA256).Hash.Substring(0, 16)

$outRoot = Join-Path $ProjectRoot ".ignore\benchmark_results\cross_gpu"
$rawDir = Join-Path $outRoot $Machine
New-Item -ItemType Directory -Path $rawDir -Force | Out-Null
$mdPath = Join-Path $outRoot "$Machine.md"

# --- Configuration matrix (identical on every machine) ------------------------
$matrix = @(
    [pscustomobject]@{ Name = "10k_cap500";  Args = @("--instances", "10000", "--draw-cap", "500") },
    [pscustomobject]@{ Name = "10k_cap1000"; Args = @("--instances", "10000", "--draw-cap", "1000") },
    [pscustomobject]@{ Name = "10k_cap2000"; Args = @("--instances", "10000", "--draw-cap", "2000") },
    [pscustomobject]@{ Name = "1k_default";  Args = @("--instances", "1000") }
)

function Invoke-Demo([string[]]$ExtraArgs) {
    $all = @("--bench-frames", "$Frames", "--bench-gpu", "timer") + $ExtraArgs
    $text = & $Exe @all 2>&1 | Out-String
    return [pscustomobject]@{ Code = $LASTEXITCODE; Text = $text }
}

# --- Warm-up (unrecorded) -----------------------------------------------------
Write-Host "[cross-gpu] warm-up $WarmupSeconds s on $($matrix[0].Name)" -ForegroundColor Cyan
$sw = [System.Diagnostics.Stopwatch]::StartNew()
while ($sw.Elapsed.TotalSeconds -lt $WarmupSeconds) {
    $w = Invoke-Demo $matrix[0].Args
    if ($w.Code -ne 0) { Write-Error "warm-up run failed (exit $($w.Code))"; exit 1 }
}

# --- Measured passes ----------------------------------------------------------
function Get-Row([string]$text, [string]$label) {
    $m = [regex]::Match($text, "(?m)^" + [regex]::Escape($label) + "\s*\|\s*([0-9.]+)\s*\|\s*([0-9.]+)\s*\|\s*([0-9.]+)\s*\|\s*([0-9.]+)")
    if (-not $m.Success) { return $null }
    return @{ Mean = [double]$m.Groups[1].Value; P50 = [double]$m.Groups[2].Value; P95 = [double]$m.Groups[3].Value; Max = [double]$m.Groups[4].Value }
}

$records = New-Object System.Collections.Generic.List[object]
$renderer = "unknown"
$wrongGpu = $false
for ($p = 1; $p -le $Passes; $p++) {
    $order = if ($p % 2 -eq 1) { $matrix } else { $matrix[($matrix.Count - 1)..0] }
    foreach ($cfg in $order) {
        Write-Host "[cross-gpu] pass $p/$Passes $($cfg.Name)" -ForegroundColor Green
        $r = Invoke-Demo $cfg.Args
        $rawFile = Join-Path $rawDir ("{0}_p{1}.txt" -f $cfg.Name, $p)
        Set-Content -Path $rawFile -Value $r.Text -Encoding UTF8
        if ($r.Code -ne 0) { Write-Error "run failed (exit $($r.Code)): $rawFile"; exit 1 }
        $rm = [regex]::Match($r.Text, "(?m)^renderer:\s*(.+)$")
        if ($rm.Success) { $renderer = $rm.Groups[1].Value.Trim() }
        if ($renderer -notlike "*$ExpectGpu*") { $wrongGpu = $true }
        $total = Get-Row $r.Text "Total Frame"
        $bun = Get-Row $r.Text "GPU Bunnies"
        $per = Get-Row $r.Text "GPU Period"
        $lm = [regex]::Match($r.Text, "(?m)^Total Frame lows.*$")
        $records.Add([pscustomobject]@{
            Config = $cfg.Name; Pass = $p; Total = $total; Bunnies = $bun; Period = $per
            Lows = $(if ($lm.Success) { $lm.Value.TrimEnd() } else { "n/a" })
        })
    }
}

# --- Report -------------------------------------------------------------------
function Fmt($row, $key) { if ($row) { "{0:N4}" -f $row[$key] } else { "n/a" } }
$sb = New-Object System.Text.StringBuilder
[void]$sb.AppendLine("# Cross-GPU transfer benchmark: $Machine")
[void]$sb.AppendLine()
if ($wrongGpu) { [void]$sb.AppendLine("> **INVALID: a run rendered on a GPU that does not contain '$ExpectGpu' (renderer: $renderer).**"); [void]$sb.AppendLine() }
[void]$sb.AppendLine("Compare machines by ranking and qualitative conclusions only; no cross-machine ratios.")
[void]$sb.AppendLine()
[void]$sb.AppendLine("## Metadata")
[void]$sb.AppendLine("| Item | Value |")
[void]$sb.AppendLine("|---|---|")
[void]$sb.AppendLine("| Date | $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') |")
[void]$sb.AppendLine("| GL renderer (from the demo) | $renderer |")
foreach ($g in $gpus) {
    [void]$sb.AppendLine("| GPU (WMI) | $($g.Name), driver $($g.DriverVersion), $($g.CurrentHorizontalResolution)x$($g.CurrentVerticalResolution) @ $($g.CurrentRefreshRate) Hz |")
}
[void]$sb.AppendLine("| CPU | $($cpu.Name.Trim()) ($($cpu.NumberOfCores) cores / $($cpu.NumberOfLogicalProcessors) threads) |")
[void]$sb.AppendLine("| OS | $($os.Caption) build $($os.BuildNumber) |")
[void]$sb.AppendLine("| Power plan | $powerPlan |")
[void]$sb.AppendLine("| AC / battery | $acState |")
[void]$sb.AppendLine("| Git | $gitSha ($gitDirty tree) |")
[void]$sb.AppendLine("| Demo exe | $($exeInfo.FullName), sha256[0..16] $exeHash, built $($exeInfo.LastWriteTime.ToString('yyyy-MM-dd HH:mm')) |")
[void]$sb.AppendLine("| Procedure | $WarmupSeconds s warm-up, $Passes passes, $Frames recorded frames per run, --bench-gpu timer, matrix: $((($matrix | ForEach-Object { $_.Name }) -join ', ')) |")
[void]$sb.AppendLine("| Not captured | GPU clocks / temperature / utilisation and GetRenderWidth/Height (the demo report does not print them): record by hand and check equal render size across machines |")
[void]$sb.AppendLine()
[void]$sb.AppendLine("## Per-pass results (ms)")
[void]$sb.AppendLine("| Config | Pass | Total mean | Total p50 | Total p95 | GPU Bunnies mean | GPU Period mean | Lows line |")
[void]$sb.AppendLine("|---|---|---|---|---|---|---|---|")
foreach ($rec in ($records | Sort-Object Config, Pass)) {
    [void]$sb.AppendLine("| $($rec.Config) | $($rec.Pass) | $(Fmt $rec.Total 'Mean') | $(Fmt $rec.Total 'P50') | $(Fmt $rec.Total 'P95') | $(Fmt $rec.Bunnies 'Mean') | $(Fmt $rec.Period 'Mean') | $($rec.Lows) |")
}
[void]$sb.AppendLine()
[void]$sb.AppendLine("## Per-config summary over passes (median of per-pass means, ms)")
[void]$sb.AppendLine("| Config | Total mean (median of passes) | GPU Bunnies (median of passes) | Passes |")
[void]$sb.AppendLine("|---|---|---|---|")
function Get-Median([double[]]$v) {
    if (-not $v -or $v.Count -eq 0) { return $null }
    $s = $v | Sort-Object
    $n = $s.Count
    if ($n % 2 -eq 1) { return $s[($n - 1) / 2] } else { return ($s[$n / 2 - 1] + $s[$n / 2]) / 2 }
}
foreach ($cfg in $matrix) {
    $rs = @($records | Where-Object { $_.Config -eq $cfg.Name })
    $tm = Get-Median ([double[]]@($rs | Where-Object { $_.Total } | ForEach-Object { $_.Total.Mean }))
    $bm = Get-Median ([double[]]@($rs | Where-Object { $_.Bunnies } | ForEach-Object { $_.Bunnies.Mean }))
    $tms = if ($null -ne $tm) { "{0:N4}" -f $tm } else { "n/a" }
    $bms = if ($null -ne $bm) { "{0:N4}" -f $bm } else { "n/a" }
    [void]$sb.AppendLine("| $($cfg.Name) | $tms | $bms | $($rs.Count) |")
}
Set-Content -Path $mdPath -Value $sb.ToString() -Encoding UTF8
Write-Host "[cross-gpu] wrote $mdPath" -ForegroundColor Cyan
if ($wrongGpu) { exit 1 }
exit 0
