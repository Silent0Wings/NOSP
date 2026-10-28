# Thin wrapper: real script is scripts\dashboard\dashboard_server.ps1 (arguments forwarded with @args).
& "$PSScriptRoot\dashboard\dashboard_server.ps1" @args
exit $LASTEXITCODE
