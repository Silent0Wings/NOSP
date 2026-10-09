@echo off
if exist "C:\Users\silent\Github\NOSP-\playground\_output\10_partitioner_gradient_whole_view\_selftest\exiter.py" (
    "C:\Users\silent\Github\NOSP-\tools\training\.venv\Scripts\python.exe" "C:\Users\silent\Github\NOSP-\playground\_output\10_partitioner_gradient_whole_view\_selftest\exiter.py" 4
    exit /b %errorlevel%
)
