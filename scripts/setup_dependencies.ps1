# Thin wrapper: real script is scripts\setup\setup_dependencies.ps1 (arguments forwarded with @args).
& "$PSScriptRoot\setup\setup_dependencies.ps1" @args
exit $LASTEXITCODE
