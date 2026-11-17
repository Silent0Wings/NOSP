@echo off
rem Opens the NOSP example pages through a local web server. The pages load their code as JavaScript
rem modules, which browsers block when an HTML file is opened straight from disk (file://), so a page
rem opened by double-click shows blank. Close this window to stop the server.
setlocal
set "HERE=%~dp0"
set "PORT=8765"
set "PY=%HERE%..\..\tools\training\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
start "" "http://127.0.0.1:%PORT%/index.html"
echo Serving %HERE% at http://127.0.0.1:%PORT%/  (Ctrl+C or close this window to stop)
"%PY%" -m http.server %PORT% --bind 127.0.0.1 --directory "%HERE%."
