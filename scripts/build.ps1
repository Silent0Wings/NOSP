# Thin wrapper: real script is scripts\build\build.ps1 (arguments forwarded with @args).
& "$PSScriptRoot\build\build.ps1" @args
exit $LASTEXITCODE
