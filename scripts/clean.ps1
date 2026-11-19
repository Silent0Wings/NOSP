# Thin wrapper: real script is scripts\build\clean.ps1 (arguments forwarded with @args).
& "$PSScriptRoot\build\clean.ps1" @args
exit $LASTEXITCODE
