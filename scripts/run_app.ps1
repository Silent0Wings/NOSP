# Thin wrapper: real script is scripts\run\run_app.ps1 (arguments forwarded with @args).
& "$PSScriptRoot\run\run_app.ps1" @args
exit $LASTEXITCODE
