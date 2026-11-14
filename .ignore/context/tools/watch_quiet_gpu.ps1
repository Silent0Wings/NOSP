# Waits until the machine stays quiet: below -Threshold busy cores, RTX 3080 use below -GpuMax %, and no compiler
# running, for -Need samples in a row. Prints a heartbeat each sample and exits by itself before its limit.
# Exit 0 quiet, 3 limit reached. A missing or failing nvidia-smi counts the sample as not quiet.
param([int]$LimitMinutes = 50, [double]$Threshold = 1.0, [int]$Need = 3, [double]$GpuMax = 5.0)
$start = Get-Date
$streak = 0
function Get-GpuUse {
    try {
        $line = & nvidia-smi --query-gpu=name,utilization.gpu --format=csv,noheader,nounits 2>$null |
            Where-Object { $_ -match 'RTX 3080' } | Select-Object -First 1
        if (-not $line) { return -1.0 }
        return [double](($line -split ',')[-1].Trim())
    } catch { return -1.0 }
}
while (((Get-Date) - $start).TotalMinutes -lt $LimitMinutes) {
    $a = @{}
    foreach ($p in Get-Process) { if ($null -ne $p.CPU) { $a[$p.Id] = $p.CPU } }
    Start-Sleep -Seconds 30
    $busy = 0.0
    $top = @()
    foreach ($p in Get-Process) {
        if ($null -ne $p.CPU -and $a.ContainsKey($p.Id)) {
            $d = ($p.CPU - $a[$p.Id]) / 30.0
            $busy += $d
            if ($d -gt 0.15) { $top += ("{0}={1:N2}" -f $p.ProcessName, $d) }
        }
    }
    $gpu = Get-GpuUse
    $builders = @(Get-Process | Where-Object { $_.ProcessName -match '^(cl|link|ninja|cmake|ctest)$|^nosp_' }).Count
    $elapsed = [int]((Get-Date) - $start).TotalSeconds
    $gpuOk = ($gpu -ge 0) -and ($gpu -lt $GpuMax)
    if ($busy -lt $Threshold -and $gpuOk -and $builders -eq 0) { $streak++ } else { $streak = 0 }
    "heartbeat elapsed=${elapsed}s busy={0:N2} gpu={1}% builders=$builders streak=$streak top: {2}" -f $busy, $gpu, ($top -join ' ')
    if ($streak -ge $Need) { "QUIET after ${elapsed}s"; exit 0 }
}
"LIMIT reached without a quiet window"
exit 3
