param(
    [ValidateSet('correctness', 'headless', 'perf', 'gui', 'all')]
    [string]$Suite = 'correctness',
    [string]$BuildDir = 'build',
    [string]$Config = 'Release',
    [int]$Jobs = 8,
    [string]$Label,
    [string]$Regex
)

# Suites follow scripts/README.md "Running the tests":
#   correctness  -LE perf                 load-independent default (CI and agents)
#   headless     -LE "gui|perf|pipeline"  CI job A: no window, no budget, no pipeline e2e
#   perf         -L perf                  wall-clock budgets, always serial
#   gui          -L gui                   windowed tests, serial (needs a desktop, OpenGL 3.3)
#   all          -LE "gui|perf" (parallel), then -L "gui|perf" (serial)
# -Label / -Regex are passed to ctest as extra filters on top of the suite filter.
# Exit code: ctest's exit code (worst phase for 'all'); 2 for setup errors.

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

Write-Host "===================================================" -ForegroundColor Cyan
Write-Host "[NOSP] Running tests (suite: $Suite, config: $Config)" -ForegroundColor Cyan
Write-Host "===================================================" -ForegroundColor Cyan

$ProgramRoots = @($env:ProgramFiles, ${env:ProgramFiles(x86)}) | Where-Object { $_ }

# 1. Build tree must exist and be configured.
$BuildPath = if ([System.IO.Path]::IsPathRooted($BuildDir)) { $BuildDir } else { Join-Path $ProjectRoot $BuildDir }
$CacheFile = Join-Path $BuildPath "CMakeCache.txt"
if (-not (Test-Path $CacheFile)) {
    Write-Host "[NOSP] No CMake cache at '$BuildPath'. Configure and build first (scripts\build.ps1)." -ForegroundColor Red
    exit 2
}

function Get-CacheValue([string]$Key) {
    $line = Get-Content $CacheFile | Where-Object { $_ -like "$Key`:*" } | Select-Object -First 1
    if ($line) { return ($line -split '=', 2)[1] }
    return $null
}

# 2. ctest: PATH first, then the Visual Studio bundled CMake.
function Find-Ctest {
    $cmd = Get-Command ctest -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $hits = foreach ($root in $ProgramRoots) {
        Get-ChildItem -Path (Join-Path $root 'Microsoft Visual Studio\*\*\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\ctest.exe') -ErrorAction SilentlyContinue
    }
    $hit = $hits | Sort-Object FullName -Descending | Select-Object -First 1
    if ($hit) { return $hit.FullName }
    return $null
}

$Ctest = Find-Ctest
if (-not $Ctest) {
    Write-Host "[NOSP] ctest not found: not on PATH and no Visual Studio bundled CMake under Program Files." -ForegroundColor Red
    Write-Host "[NOSP] Install CMake or the Visual Studio C++ workload, or add ctest.exe to PATH." -ForegroundColor Red
    exit 2
}
Write-Host "[NOSP] ctest: $Ctest" -ForegroundColor DarkGray

# 3. MSVC environment. Some lint tests (examples_manifest_deterministic) need rc.exe,
#    which is only on PATH inside vcvars. Skipped when already in a developer prompt.
$Cxx = Get-CacheValue 'CMAKE_CXX_COMPILER'
if ($Cxx -match '(?i)cl\.exe$' -and -not $env:VSCMD_VER) {
    $hits = foreach ($root in $ProgramRoots) {
        Get-ChildItem -Path (Join-Path $root 'Microsoft Visual Studio\*\*\VC\Auxiliary\Build\vcvars64.bat') -ErrorAction SilentlyContinue
    }
    $Vcvars = ($hits | Sort-Object FullName -Descending | Select-Object -First 1).FullName
    if (-not $Vcvars) {
        Write-Host "[NOSP] Build tree uses MSVC ($Cxx) but vcvars64.bat was not found under Program Files." -ForegroundColor Red
        Write-Host "[NOSP] Install the Visual Studio C++ workload or run the tests from a Developer PowerShell." -ForegroundColor Red
        exit 2
    }
    Write-Host "[NOSP] Loading MSVC environment: $Vcvars" -ForegroundColor DarkGray
    # A temp .cmd avoids cmd.exe quoting problems when the path contains spaces.
    $Tmp = Join-Path ([System.IO.Path]::GetTempPath()) ("nosp_vcvars_{0}.cmd" -f [guid]::NewGuid().ToString('N'))
    Set-Content -Path $Tmp -Value @("@echo off", "call `"$Vcvars`" >nul", "if errorlevel 1 exit /b 1", "set") -Encoding ASCII
    $EnvDump = & cmd.exe /d /c $Tmp
    $VcvarsRc = $LASTEXITCODE
    Remove-Item $Tmp -ErrorAction SilentlyContinue
    if ($VcvarsRc -ne 0) {
        Write-Host "[NOSP] vcvars64.bat failed (exit $VcvarsRc)." -ForegroundColor Red
        exit 2
    }
    foreach ($entry in $EnvDump) {
        if ($entry -match '^([^=]+)=(.*)$') {
            Set-Item -Path "env:$($Matches[1])" -Value $Matches[2]
        }
    }
}

# 4. Run ctest. --no-tests=error makes an empty selection a failure, not a silent pass.
$script:CtestRc = 0
function Invoke-Ctest {
    param([string[]]$Selection, [bool]$Parallel)
    $ctestArgs = @('--test-dir', $BuildPath, '-C', $Config, '--output-on-failure', '--no-tests=error') + $Selection
    if ($Parallel) { $ctestArgs += @('-j', $Jobs) }
    if ($Label) { $ctestArgs += @('-L', $Label) }
    if ($Regex) { $ctestArgs += @('-R', $Regex) }
    Write-Host "[NOSP] ctest $($ctestArgs -join ' ')" -ForegroundColor Yellow
    & $Ctest @ctestArgs | Out-Host
    $script:CtestRc = $LASTEXITCODE
}

switch ($Suite) {
    'correctness' { Invoke-Ctest -Selection @('-LE', 'perf') -Parallel $true }
    'headless'    { Invoke-Ctest -Selection @('-LE', 'gui|perf|pipeline') -Parallel $true }
    'perf'        { Invoke-Ctest -Selection @('-L', 'perf') -Parallel $false }
    'gui'         { Invoke-Ctest -Selection @('-L', 'gui') -Parallel $false }
    'all' {
        Invoke-Ctest -Selection @('-LE', 'gui|perf') -Parallel $true
        $rc = $script:CtestRc
        Invoke-Ctest -Selection @('-L', 'gui|perf') -Parallel $false
        if ($rc -eq 0) { $rc = $script:CtestRc }
        $script:CtestRc = $rc
    }
}

if ($script:CtestRc -ne 0) {
    Write-Host "[NOSP] Tests FAILED (suite: $Suite, ctest exit $($script:CtestRc))." -ForegroundColor Red
} else {
    Write-Host "[NOSP] Tests passed (suite: $Suite)." -ForegroundColor Green
}
exit $script:CtestRc
