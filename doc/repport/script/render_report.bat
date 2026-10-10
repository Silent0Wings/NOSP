@echo off
setlocal enabledelayedexpansion

echo ====================================================================
echo NOSP Architectural Report Generator: PlantUML -> LaTeX -> PDF
echo ====================================================================

set SCRIPT_DIR=%~dp0
set REPPORT_DIR=%SCRIPT_DIR%..
set ROOT=%REPPORT_DIR%\..\..
set JAR_PATH=%ROOT%\.agents\skills\plantuml\plantuml-mit-1.2026.5.jar

rem 1. Check Python
where python >nul 2>nul
if %errorlevel% neq 0 (
    echo [ERROR] Python not found in PATH.
    pause
    exit /b 1
)

rem 2. Run Python orchestrator
python "%SCRIPT_DIR%render_report.py"
if %errorlevel% neq 0 (
    echo [ERROR] Report generation failed.
    pause
    exit /b %errorlevel%
)

echo.
echo ====================================================================
echo [DONE] Report generated: %REPPORT_DIR%\repport_1.pdf
echo ====================================================================
