<#
.SYNOPSIS
    Renders all 15 NOSP PlantUML diagrams and builds doc/repport/repport_1.pdf.
#>

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepportDir = Split-Path -Parent $ScriptDir
$PyScript = Join-Path $ScriptDir "render_report.py"

Write-Host "====================================================================" -ForegroundColor Cyan
Write-Host "NOSP Architectural Report Generator: PlantUML -> LaTeX -> PDF" -ForegroundColor Cyan
Write-Host "====================================================================" -ForegroundColor Cyan

if (Get-Command python -ErrorAction SilentlyContinue) {
    & python $PyScript
    if ($LASTEXITCODE -eq 0) {
        Write-Host "`n[SUCCESS] repport_1.pdf generated successfully in $RepportDir" -ForegroundColor Green
    } else {
        Write-Host "`n[ERROR] Build script failed with exit code $LASTEXITCODE" -ForegroundColor Red
        exit $LASTEXITCODE
    }
} else {
    Write-Host "[ERROR] Python is not installed or not in PATH." -ForegroundColor Red
    exit 1
}
