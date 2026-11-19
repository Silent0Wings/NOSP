# Thin wrapper: real script is scripts\dashboard\dashboard.ps1 (arguments forwarded with @args).
& "$PSScriptRoot\dashboard\dashboard.ps1" @args
exit $LASTEXITCODE
