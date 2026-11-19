# Thin wrapper: real script is scripts\dashboard\dasjboard.ps1 (arguments forwarded with @args).
& "$PSScriptRoot\dashboard\dasjboard.ps1" @args
exit $LASTEXITCODE
