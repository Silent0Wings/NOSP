# Installs (or removes) the NOSP training dependencies for the current user, without admin rights:
# Python 3.9.13 x64 from python.org and a venv with the exact packages of requirements-training.lock
# (torch 2.8.0+cu126 from the PyTorch CUDA 12.6 index). Everything lands in %LOCALAPPDATA%\NOSP\python:
#   base\        the Python installed by the official installer (per user, no PATH change, no launcher)
#   venv\        the venv the app runs the training with (venv\Scripts\python.exe)
#   download\    the installer, kept for the uninstall
#   install.log  everything this script and the tools it runs print
#   status.json  {"state": "running" | "ok" | "failed" | "removed", ...}: the app polls it
# Never touches the NOSP install folder (Program Files) or a repository. Re-running repairs a broken install.
#
# Usage (normally through install_training_deps.bat, which the app starts in a console):
#   install_training_deps.ps1 [--dry-run] [--remove] [--root DIR] [--no-pause]
#   --dry-run  checks the machine and prints the plan; downloads, installs and writes nothing
#   --remove   uninstalls the Python and empties the folder (the folder stays, with status.json saying 'removed')
#   --root     another folder instead of %LOCALAPPDATA%\NOSP\python (tests)
param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Rest)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$PyVersion = '3.9.13'
$PyUrl = "https://www.python.org/ftp/python/$PyVersion/python-$PyVersion-amd64.exe"
$PySigner = 'Python Software Foundation'
$TorchIndex = 'https://download.pytorch.org/whl/cu126'
$MinDriver = 560
$MinFreeGB = 10

$DryRun = $false; $Remove = $false; $Root = $null
for ($i = 0; $i -lt $Rest.Count; $i++) {
    switch ($Rest[$i]) {
        '--dry-run' { $DryRun = $true }
        '--remove' { $Remove = $true }
        '--no-pause' { }
        '--root' { $i++; $Root = $Rest[$i] }
        default { Write-Host "unknown option $($Rest[$i])"; exit 2 }
    }
}
if (-not $Root) {
    if (-not $env:LOCALAPPDATA) { Write-Host 'LOCALAPPDATA is not set'; exit 2 }
    $Root = Join-Path $env:LOCALAPPDATA 'NOSP\python'
}
$Base = Join-Path $Root 'base'
$Venv = Join-Path $Root 'venv'
$Download = Join-Path $Root 'download'
$Installer = Join-Path $Download "python-$PyVersion-amd64.exe"
$Log = Join-Path $Root 'install.log'
$Status = Join-Path $Root 'status.json'
$Lock = Join-Path $PSScriptRoot 'requirements-training.lock'
$VenvPy = Join-Path $Venv 'Scripts\python.exe'
$BasePy = Join-Path $Base 'python.exe'

function Write-Log([string]$text) {
    $line = "[{0}] {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $text
    Write-Host $line
    if (-not $DryRun) { Add-Content -LiteralPath $Log -Value $line -Encoding UTF8 }
}

function Write-Status([string]$state, [string]$step, [hashtable]$extra = @{}) {
    if ($DryRun) { return }
    $o = [ordered]@{ state = $state; step = $step; log = $Log; root = $Root; venv_python = $VenvPy;
                     updated = (Get-Date -Format 'yyyy-MM-ddTHH:mm:ss') }
    foreach ($k in $extra.Keys) { $o[$k] = $extra[$k] }
    $tmp = "$Status.tmp"
    ($o | ConvertTo-Json -Depth 4) | Set-Content -LiteralPath $tmp -Encoding UTF8
    Move-Item -LiteralPath $tmp -Destination $Status -Force
}

function Stop-WithError([string]$step, [string]$why) {
    Write-Log "FAILED ($step): $why"
    Write-Status 'failed' $step @{ error = $why }
    exit 1
}

# Runs a program with its output appended to the log and echoed to this console; kills it (and its children)
# after $timeoutMin minutes, or after $stallMin minutes with no new output. Returns the exit code.
function Invoke-Step([string]$step, [string]$exe, [string[]]$argv, [int]$timeoutMin, [int]$stallMin) {
    Write-Log "$step`: $exe $($argv -join ' ')"
    Write-Status 'running' $step
    $quoted = ($argv | ForEach-Object { if ($_ -match '[\s"]') { '"' + ($_ -replace '"', '\"') + '"' } else { $_ } }) -join ' '
    $cmd = "/d /s /c `"`"$exe`" $quoted >> `"$Log`" 2>&1`""
    $p = Start-Process -FilePath $env:ComSpec -ArgumentList $cmd -NoNewWindow -PassThru
    $null = $p.Handle # Windows PowerShell 5.1 keeps the exit code only when the handle is read at start
    $start = Get-Date; $lastGrow = Get-Date; $seen = (Get-Item -LiteralPath $Log).Length
    while (-not $p.HasExited) {
        Start-Sleep -Seconds 2
        $len = (Get-Item -LiteralPath $Log).Length
        if ($len -gt $seen) {
            $fs = [IO.File]::Open($Log, 'Open', 'Read', 'ReadWrite')
            try {
                [void]$fs.Seek($seen, 'Begin')
                $buf = New-Object byte[] ($len - $seen)
                [void]$fs.Read($buf, 0, $buf.Length)
                Write-Host -NoNewline ([Text.Encoding]::UTF8.GetString($buf))
            } finally { $fs.Close() }
            $seen = $len; $lastGrow = Get-Date
        }
        $why = $null
        if (((Get-Date) - $start).TotalMinutes -gt $timeoutMin) { $why = "timed out after $timeoutMin min" }
        elseif (((Get-Date) - $lastGrow).TotalMinutes -gt $stallMin) { $why = "no output for $stallMin min" }
        if ($why) {
            & taskkill.exe /T /F /PID $p.Id | Out-Null
            Stop-WithError $step $why
        }
    }
    $p.WaitForExit()
    return $p.ExitCode
}

function Get-Driver {
    $smi = Get-Command nvidia-smi.exe -ErrorAction SilentlyContinue
    $path = if ($smi) { $smi.Source } else { Join-Path $env:SystemRoot 'System32\nvidia-smi.exe' }
    if (-not (Test-Path -LiteralPath $path)) { return $null }
    $out = & $path --query-gpu=driver_version,name --format=csv,noheader 2>$null | Select-Object -First 1
    if (-not $out) { return $null }
    $parts = $out -split ',', 2
    return [pscustomobject]@{ Version = $parts[0].Trim(); Name = $parts[1].Trim();
                              Major = [int](($parts[0].Trim() -split '\.')[0]) }
}

function Test-Signer([string]$file) {
    $sig = Get-AuthenticodeSignature -LiteralPath $file
    $subject = if ($sig.SignerCertificate) { $sig.SignerCertificate.Subject } else { '' }
    return [pscustomobject]@{ Ok = ($sig.Status -eq 'Valid' -and $subject -match "(CN|O)=`"?$PySigner"); Status = $sig.Status; Subject = $subject }
}

function Get-PyVersion([string]$py) {
    if (-not (Test-Path -LiteralPath $py)) { return $null }
    try { return (& $py -I -c "import sys; print('%d.%d.%d' % sys.version_info[:3])" 2>$null | Select-Object -First 1) } catch { return $null }
}

# ---------------------------------------------------------------- remove
if ($Remove) {
    Write-Host "Removing the NOSP training dependencies in $Root"
    if ($DryRun) { Write-Host "(dry run) would uninstall the Python in $Base and delete $Root"; exit 0 }
    if (Test-Path -LiteralPath $Root) {
        if ((Test-Path -LiteralPath $Installer) -and (Test-Path -LiteralPath $BasePy)) {
            Write-Host 'Uninstalling the Python (per user)...'
            $p = Start-Process -FilePath $Installer -ArgumentList '/quiet', '/uninstall' -PassThru -Wait
            Write-Host "uninstaller exit code $($p.ExitCode)"
        }
        Remove-Item -LiteralPath $Root -Recurse -Force -ErrorAction SilentlyContinue
    }
    if (Test-Path -LiteralPath $Root) { Write-Host "Could not delete everything in $Root (a file in use?)"; exit 1 }
    # the folder is kept on purpose: status.json with state 'removed' is how the app knows (it shows "Not installed")
    New-Item -ItemType Directory -Force -Path $Root | Out-Null
    Write-Status 'removed' 'remove'
    Write-Host 'Removed.'
    exit 0
}

# ---------------------------------------------------------------- checks
Write-Host '=== NOSP: install the training dependencies ==='
Write-Host "Folder: $Root"
if (-not $DryRun) {
    New-Item -ItemType Directory -Force -Path $Root, $Download | Out-Null
    Add-Content -LiteralPath $Log -Value '' -Encoding UTF8
}
Write-Status 'running' 'checks'

if (-not [Environment]::Is64BitOperatingSystem) { Stop-WithError 'checks' 'a 64-bit Windows is needed' }
if (-not (Test-Path -LiteralPath $Lock)) { Stop-WithError 'checks' "the package list is missing: $Lock" }
$pins = @(Get-Content -LiteralPath $Lock | Where-Object { $_ -match '^[A-Za-z0-9_.\-]+==' })
$torchPin = $pins | Where-Object { $_ -match '^torch==' }
if (-not $torchPin) { Stop-WithError 'checks' "no torch pin in $Lock" }
Write-Log "package list: $($pins.Count) pinned packages, $torchPin"

$drv = Get-Driver
if (-not $drv) { Stop-WithError 'checks' 'no NVIDIA GPU or driver found (nvidia-smi is missing): training needs an NVIDIA GPU' }
Write-Log "GPU: $($drv.Name), driver $($drv.Version)"
if ($drv.Major -lt $MinDriver) { Stop-WithError 'checks' "the NVIDIA driver $($drv.Version) is too old: CUDA 12.6 needs $MinDriver or newer" }

$drive = (Get-Item -LiteralPath $env:LOCALAPPDATA).PSDrive
$freeGB = [math]::Round((Get-PSDrive $drive.Name).Free / 1GB, 1)
Write-Log "free space on ${drive}: $freeGB GB (need $MinFreeGB GB)"
if ($freeGB -lt $MinFreeGB) { Stop-WithError 'checks' "only $freeGB GB free on ${drive}:, about $MinFreeGB GB are needed" }

$basePyVer = Get-PyVersion $BasePy
$venvPyVer = Get-PyVersion $VenvPy
if ($DryRun) {
    Write-Host ''
    Write-Host '(dry run) the plan:'
    if ($basePyVer -eq $PyVersion) { Write-Host "  1. Python $PyVersion is already in ${Base}: kept" }
    else {
        Write-Host "  1. download $PyUrl"
        Write-Host "     to $Installer, check it is signed by '$PySigner',"
        Write-Host "     install it per user into $Base (no PATH change, no launcher, no shortcuts)"
    }
    Write-Host "  2. create the venv $Venv$(if ($venvPyVer) { " (exists: Python $venvPyVer, repaired)" })"
    Write-Host "  3. pip install --no-deps --only-binary=:all: -r $Lock"
    Write-Host "     ($($pins.Count) packages; torch from $TorchIndex; about 3 GB download)"
    Write-Host '  4. check: import torch, numpy, onnx, onnxruntime, sklearn, lightgbm; torch.cuda.is_available(); one GPU op; pip check'
    Write-Host "  5. write $Status (the app reads it) and $Log"
    Write-Host '(dry run) nothing downloaded, installed or written.'
    exit 0
}

# ---------------------------------------------------------------- 1. Python
if ($basePyVer -ne $PyVersion) {
    if (-not (Test-Path -LiteralPath $Installer) -or -not (Test-Signer $Installer).Ok) {
        Write-Log "downloading $PyUrl"
        Write-Status 'running' 'download Python'
        $part = "$Installer.part"
        Remove-Item -LiteralPath $part -Force -ErrorAction SilentlyContinue
        $curl = Join-Path $env:SystemRoot 'System32\curl.exe'
        if (Test-Path -LiteralPath $curl) {
            $rc = Invoke-Step 'download Python' $curl @('--fail', '--location', '--retry', '3', '--silent', '--show-error', '--max-time', '1200', '--output', $part, $PyUrl) 25 10
            if ($rc -ne 0) { Stop-WithError 'download Python' "curl exit code $rc" }
        } else {
            [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
            try { Invoke-WebRequest -Uri $PyUrl -OutFile $part -UseBasicParsing -TimeoutSec 1200 }
            catch { Stop-WithError 'download Python' $_.Exception.Message }
        }
        Move-Item -LiteralPath $part -Destination $Installer -Force
    }
    $sig = Test-Signer $Installer
    Write-Log "installer signature: $($sig.Status), $($sig.Subject)"
    if (-not $sig.Ok) {
        Remove-Item -LiteralPath $Installer -Force -ErrorAction SilentlyContinue
        Stop-WithError 'download Python' "the installer is not signed by $PySigner (status $($sig.Status)); deleted"
    }
    Write-Log "installing Python $PyVersion into $Base"
    Write-Status 'running' 'install Python'
    $pyArgs = @('/quiet', 'InstallAllUsers=0', "TargetDir=$Base", 'Include_launcher=0', 'InstallLauncherAllUsers=0',
                'PrependPath=0', 'Shortcuts=0', 'AssociateFiles=0', 'Include_doc=0', 'Include_test=0', 'Include_tcltk=0',
                'Include_pip=1', 'Include_dev=0', 'CompileAll=0', "/log", (Join-Path $Root 'python_installer.log'))
    $p = Start-Process -FilePath $Installer -ArgumentList $pyArgs -PassThru
    $null = $p.Handle # Windows PowerShell 5.1 keeps the exit code only when the handle is read at start
    if (-not $p.WaitForExit(20 * 60 * 1000)) { & taskkill.exe /T /F /PID $p.Id | Out-Null; Stop-WithError 'install Python' 'timed out after 20 min' }
    Write-Log "Python installer exit code $($p.ExitCode)"
    $basePyVer = Get-PyVersion $BasePy
    if ($basePyVer -ne $PyVersion) {
        Stop-WithError 'install Python' ("Python $PyVersion is not in $Base after the installer (exit code $($p.ExitCode)). " +
            "If Python $PyVersion from python.org is already installed for this user, the installer only repairs that copy: " +
            "see $(Join-Path $Root 'python_installer.log')")
    }
}
Write-Log "Python $basePyVer in $Base"

# ---------------------------------------------------------------- 2. venv
if ((Get-PyVersion $VenvPy) -ne $PyVersion) {
    if (Test-Path -LiteralPath $Venv) { Remove-Item -LiteralPath $Venv -Recurse -Force }
    $rc = Invoke-Step 'create the venv' $BasePy @('-I', '-m', 'venv', $Venv) 10 5
    if ($rc -ne 0 -or -not (Test-Path -LiteralPath $VenvPy)) { Stop-WithError 'create the venv' "python -m venv exit code $rc" }
}

# ---------------------------------------------------------------- 3. packages
$rc = Invoke-Step 'install the packages (about 3 GB)' $VenvPy @('-I', '-m', 'pip', 'install', '--no-deps', '--only-binary=:all:',
      '--disable-pip-version-check', '--no-input', '--progress-bar', 'off', '-r', $Lock) 120 20
if ($rc -ne 0) { Stop-WithError 'install the packages' "pip exit code $rc" }

# ---------------------------------------------------------------- 4. checks
$rc = Invoke-Step 'pip check' $VenvPy @('-I', '-m', 'pip', 'check', '--disable-pip-version-check') 5 5
if ($rc -ne 0) { Stop-WithError 'pip check' "pip check exit code $rc (see the log)" }
$probe = "import torch, numpy, onnx, onnxruntime, sklearn, lightgbm; assert torch.cuda.is_available(), 'CUDA is not available to torch'; " +
         "x = torch.arange(1 << 20, device='cuda', dtype=torch.float32); s = float((x * 2).sum()); torch.cuda.synchronize(); " +
         "print('NOSP_PROBE', torch.__version__, torch.version.cuda, torch.cuda.get_device_name(0), numpy.__version__, onnxruntime.__version__, s)"
$rc = Invoke-Step 'GPU check' $VenvPy @('-I', '-c', $probe) 10 10
if ($rc -ne 0) { Stop-WithError 'GPU check' "torch could not use the GPU (exit code $rc, see the log)" }
$probeLine = Get-Content -LiteralPath $Log | Where-Object { $_ -like 'NOSP_PROBE *' } | Select-Object -Last 1
$f = if ($probeLine) { $probeLine -split ' ' } else { @() }

Write-Status 'ok' 'done' @{ python = $PyVersion; torch = $(if ($f.Count -gt 1) { $f[1] } else { '' });
                             cuda = $(if ($f.Count -gt 2) { $f[2] } else { '' }); driver = $drv.Version; gpu = $drv.Name }
Write-Log 'Done. Restart NOSP to train.'
exit 0
