# Thin wrapper: real script is scripts\ml\train_models.ps1 (arguments forwarded with @args).
& "$PSScriptRoot\ml\train_models.ps1" @args
exit $LASTEXITCODE
