# Builds the NOSP MSI (WiX v5) from the stage that tools/package/collect_files.py wrote.
#   pwsh -File tools/package/build_msi.ps1 [-Stage DIR] [-Out FILE] [-Version X.Y.Z] [-TimeoutMin 30]
# Needs: the WiX v5 dotnet tool (dotnet tool install --global wix --version 5.0.2) and its UI extension
# (wix extension add -g WixToolset.UI.wixext/5.0.2); Pillow in tools/training/.venv for the icon.
param(
    [string]$Stage = '',
    [string]$Out = '',
    [string]$Version = '',
    [int]$TimeoutMin = 30
)
$ErrorActionPreference = 'Stop'
$Repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Package = Join-Path $Repo '.ignore\package'
if (-not $Stage) { $Stage = Join-Path $Package 'stage' }
$manifest = Get-Content -Raw (Join-Path $PSScriptRoot 'package_manifest.json') | ConvertFrom-Json
if (-not $Version) { $Version = $manifest.product.version }
if (-not $Out) { $Out = Join-Path $Package "NOSP-$Version-x64.msi" }
$Wxs = Join-Path $PSScriptRoot 'wix\NOSP.wxs'
$License = Join-Path $PSScriptRoot 'wix\license.rtf'
$Icon = Join-Path $Package 'nosp.ico'

if (-not (Test-Path -LiteralPath (Join-Path $Stage 'nosp_root.txt'))) { throw "no stage at $Stage (run tools/package/collect_files.py first)" }

$wix = Get-Command wix -ErrorAction SilentlyContinue
$wixExe = if ($wix) { $wix.Source } else { Join-Path $env:USERPROFILE '.dotnet\tools\wix.exe' }
if (-not (Test-Path -LiteralPath $wixExe)) { throw 'WiX is not installed: dotnet tool install --global wix --version 5.0.2' }
$wixVer = (& $wixExe --version) -join ''
if ($wixVer -notmatch '^5\.') { throw "WiX v5 is needed, found $wixVer" }
$ext = (& $wixExe extension list -g) -join "`n"
if ($ext -notmatch 'WixToolset\.UI\.wixext') { throw 'the WiX UI extension is missing: wix extension add -g WixToolset.UI.wixext/5.0.2' }

# The icon: assets/Icon/icon.png as a multi-size .ico (Pillow from the developer venv; read-only use).
$py = Join-Path $Repo 'tools\training\.venv\Scripts\python.exe'
$png = Join-Path $Repo 'assets\Icon\icon.png'
New-Item -ItemType Directory -Force -Path $Package | Out-Null
& $py -I -c "import sys; from PIL import Image; im = Image.open(sys.argv[1]).convert('RGBA'); im.save(sys.argv[2], sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])" $png $Icon
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $Icon)) { throw 'could not make the icon' }

Write-Host "wix ${wixVer}: $Stage -> $Out (version $Version)"
$tmpOut = "$Out.tmp.msi"
Remove-Item -LiteralPath $tmpOut -Force -ErrorAction SilentlyContinue
$log = Join-Path $Package 'wix_build.log'
$argv = @('build', '-arch', 'x64', '-ext', 'WixToolset.UI.wixext', '-d', "StageDir=$Stage", '-d', "Version=$Version",
          '-d', "IconFile=$Icon", '-d', "LicenseRtf=$License", '-intermediatefolder', (Join-Path $Package 'wixobj'),
          '-o', $tmpOut, $Wxs)
$quoted = ($argv | ForEach-Object { if ($_ -match '\s') { '"' + $_ + '"' } else { $_ } }) -join ' '
$t0 = Get-Date
$p = Start-Process -FilePath $wixExe -ArgumentList $quoted -NoNewWindow -PassThru -RedirectStandardOutput $log -RedirectStandardError "$log.err"
$null = $p.Handle # Windows PowerShell 5.1 keeps the exit code only when the handle is read at start
$lastSize = -1; $lastGrow = Get-Date
while (-not $p.HasExited) {
    Start-Sleep -Seconds 5
    $size = if (Test-Path -LiteralPath $tmpOut) { (Get-Item -LiteralPath $tmpOut).Length } else { 0 }
    $size += (Get-ChildItem -LiteralPath (Join-Path $Package 'wixobj') -Recurse -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum
    # the cabinets are compressed in memory by wixnative.exe before they are written: its CPU time counts as progress
    $size += [long]((Get-Process -Name wix, wixnative -ErrorAction SilentlyContinue | Measure-Object CPU -Sum).Sum)
    if ($size -ne $lastSize) { $lastSize = $size; $lastGrow = Get-Date }
    if (((Get-Date) - $t0).TotalMinutes -gt $TimeoutMin) { & taskkill.exe /T /F /PID $p.Id | Out-Null; throw "wix build timed out after $TimeoutMin min" }
    if (((Get-Date) - $lastGrow).TotalMinutes -gt 10) { & taskkill.exe /T /F /PID $p.Id | Out-Null; throw 'wix build stalled (no output growth for 10 min)' }
}
$p.WaitForExit()
Get-Content -LiteralPath $log, "$log.err" -ErrorAction SilentlyContinue | Where-Object { $_ } | ForEach-Object { Write-Host "  $_" }
if ($p.ExitCode -ne 0) { throw "wix build failed with exit code $($p.ExitCode) (see $log)" }
Move-Item -LiteralPath $tmpOut -Destination $Out -Force
$mb = [math]::Round((Get-Item -LiteralPath $Out).Length / 1MB, 1)
Write-Host ("MSI: {0} ({1} MB, {2:N0} s)" -f $Out, $mb, ((Get-Date) - $t0).TotalSeconds)
