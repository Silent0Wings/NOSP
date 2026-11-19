# Thin wrapper: real script is scripts\run\run_benchmarks.ps1 (arguments forwarded with @args).
& "$PSScriptRoot\run\run_benchmarks.ps1" @args
exit $LASTEXITCODE
