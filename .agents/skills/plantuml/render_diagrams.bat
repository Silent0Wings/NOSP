@echo off
setlocal

:: Set the path to the PlantUML JAR (assumes it's in the same directory as this script)
set JAR_PATH=%~dp0plantuml-mit-1.2026.5.jar

:: Ensure the JAR exists
if not exist "%JAR_PATH%" (
    echo [ERROR] PlantUML JAR not found at "%JAR_PATH%"
    pause
    exit /b 1
)

:: Define the output directory
set OUT_DIR=%~dp0output

echo Rendering all PlantUML diagrams to PNG images...
echo Using JAR: "%JAR_PATH%"
echo Output Directory: "%OUT_DIR%"
echo.

:: Run PlantUML recursively on all .puml files in the documentation folder and its subfolders
:: using all CPU threads for faster generation.
java -jar "%JAR_PATH%" --threads auto --output-dir "%OUT_DIR%" "%~dp0**\*.puml"

echo.
echo Rendering complete. Images have been saved to: "%OUT_DIR%"
pause
