# One entry point for the NOSP installer: build -> check the session tools -> freeze requirements -> stage ->
# stage smoke -> MSI. Output: .ignore/package/NOSP-<version>-x64.msi (and the stage next to it).
#   powershell -ExecutionPolicy Bypass -File scripts/package/build_installer.ps1 [-SkipBuild] [-SkipSmoke]
# Every step has a timeout (about twice its normal time) and fails loudly. Nothing is installed on this machine.
param([switch]$SkipBuild, [switch]$SkipSmoke)
$ErrorActionPreference = 'Stop'
$Repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Package = Join-Path $Repo '.ignore\package'
$Stage = Join-Path $Package 'stage'
$Py = Join-Path $Repo 'tools\training\.venv\Scripts\python.exe'
New-Item -ItemType Directory -Force -Path $Package | Out-Null
$t0 = Get-Date

# Runs a command with a timeout and a stall watch on its log; throws on a non-zero exit.
function Invoke-Timed([string]$name, [string]$exe, [string]$arguments, [int]$timeoutMin, [int]$stallMin) {
    $log = Join-Path $Package ("step_" + ($name -replace '[^A-Za-z0-9]+', '_') + '.log')
    Write-Host "== $name (timeout $timeoutMin min)"
    $s = Get-Date
    $p = Start-Process -FilePath $exe -ArgumentList $arguments -WorkingDirectory $Repo -NoNewWindow -PassThru `
                       -RedirectStandardOutput $log -RedirectStandardError "$log.err"
    $null = $p.Handle # Windows PowerShell 5.1 keeps the exit code only when the handle is read at start
    $last = -1; $grow = Get-Date
    while (-not $p.HasExited) {
        Start-Sleep -Seconds 5
        $len = (Get-Item -LiteralPath $log).Length + (Get-Item -LiteralPath "$log.err").Length
        if ($len -ne $last) { $last = $len; $grow = Get-Date }
        if (((Get-Date) - $s).TotalMinutes -gt $timeoutMin) { & taskkill.exe /T /F /PID $p.Id | Out-Null; throw "$name timed out after $timeoutMin min (log $log)" }
        if (((Get-Date) - $grow).TotalMinutes -gt $stallMin) { & taskkill.exe /T /F /PID $p.Id | Out-Null; throw "$name stalled: no output for $stallMin min (log $log)" }
    }
    $p.WaitForExit()
    Get-Content -LiteralPath $log -Tail 25 | ForEach-Object { Write-Host "   $_" }
    if ($p.ExitCode -ne 0) { Get-Content -LiteralPath "$log.err" -Tail 25 | ForEach-Object { Write-Host "   $_" }; throw "$name failed (exit $($p.ExitCode), log $log)" }
    Write-Host ("   {0}: {1:N0} s" -f $name, ((Get-Date) - $s).TotalSeconds)
}

if (-not (Test-Path -LiteralPath $Py)) { throw "the developer venv is missing: $Py (scripts/setup_dependencies)" }

# 1. the Release build (scripts/build/build.bat), inside the VS x64 environment when cmake is not on PATH
if (-not $SkipBuild) {
    $build = Join-Path $Repo 'scripts\build\build.bat'
    if (Get-Command cmake -ErrorAction SilentlyContinue) {
        Invoke-Timed 'build' $env:ComSpec "/d /c `"`"$build`"`"" 60 15
    } else {
        $vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
        $vs = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
        if (-not $vs) { throw 'Visual Studio with the C++ tools was not found' }
        $vcvars = Join-Path $vs 'VC\Auxiliary\Build\vcvars64.bat'
        $cmakeDir = Join-Path $vs 'Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin'
        Invoke-Timed 'build' $env:ComSpec "/d /c `"call `"$vcvars`" >nul && set `"PATH=$cmakeDir;%PATH%`" && call `"$build`"`"" 60 15
    }
}

# 2. the session tools of the nine idea builds: never rebuilt here (their recorded verdicts name the binary)
foreach ($v in 'x75', 'x79', 'x80', 'x100', 'x109', 'x146', 'x149', 'x162', 'x169', 'x179', 'x184', 'x230') {
    $bin = Join-Path $Repo "build-variants\$v\bin"
    if (-not (Get-ChildItem -LiteralPath $bin -Filter '*.exe' -ErrorAction SilentlyContinue)) {
        throw "build-variants\$v\bin has no tool: build it with that idea's cpp/build_tool.bat (playground/<idea>/cpp), then run this again"
    }
}
Write-Host '== session tools: the build-variants of the session tools are present'

# 3. the pinned training packages, from the developer venv (read only: pip freeze)
Invoke-Timed 'freeze requirements' $Py "-I `"$Repo\tools\package\freeze_requirements.py`"" 5 3

# 4. the stage (fails on any manifest entry that matches nothing)
Invoke-Timed 'collect files' $Py "-I `"$Repo\tools\package\collect_files.py`"" 20 10

# 5. the replay smoke from the stage (working dir = the stage root), screenshots in .ignore/package/smoke_stage
if (-not $SkipSmoke) {
    $shots = Join-Path $Package 'smoke_stage'
    Invoke-Timed 'stage smoke' $Py "-I `"$Repo\tools\package\smoke_replay.py`" --root `"$Stage`" --shots `"$shots`"" 60 10
}

# 6. the MSI
$pwsh = (Get-Process -Id $PID).Path
Invoke-Timed 'wix build' $pwsh "-NoProfile -ExecutionPolicy Bypass -File `"$Repo\tools\package\build_msi.ps1`" -Stage `"$Stage`"" 40 12

$report = Get-Content -Raw (Join-Path $Stage 'stage_report.json') | ConvertFrom-Json
$msi = Get-ChildItem -LiteralPath $Package -Filter 'NOSP-*-x64.msi' | Sort-Object LastWriteTime | Select-Object -Last 1
Write-Host ''
Write-Host ("Installer: {0}  {1:N1} MB, {2} files ({3:N1} MB installed), {4:N0} s in all" -f $msi.FullName, ($msi.Length / 1MB),
            $report.files, ($report.bytes / 1MB), ((Get-Date) - $t0).TotalSeconds)
