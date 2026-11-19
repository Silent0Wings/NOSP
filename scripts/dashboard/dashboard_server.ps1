#Requires -Version 5.1
# =============================================================================
# NOSP Demonstrator Dashboard Server
# =============================================================================
# Serves the local dashboard and launches example executables.
#
#   GET /                    -> scripts/dashboard/dashboard.html
#   GET /manifest            -> build/examples/examples_manifest.json (application/json)
#   POST /launch?app=<target> -> resolve <target> through the manifest, then start it
#        header X-NOSP-Launch: 1  required; a browser Origin must be this server's
#        [&dryRun=1]           return the resolved command line without starting anything
#        [&args=<argv>]        allowlisted '<flag> <integer>' pairs only
#                              (--smoke, --delay-ms, --step-level, --start-step, --seed)
#   GET /ideas               -> one row per playground/NN_* folder (application/json):
#                               id, number, name, family and one_line from
#                               doc/ideas/catalog.json, verdict from the idea's full
#                               verdict.json (NOT RUN when absent), diagram = whether
#                               doc/repport/diagrams/<id>.png exists
#   GET /diagram?idea=<id>   -> doc/repport/diagrams/<id>.png (image/png); <id> must be
#                               an existing playground folder name, never a path
#
# Security (audit_20261006-182259, B5): no CORS headers are ever sent, /launch is
# POST + custom header (so a cross-origin page needs a preflight this server
# never grants), and free-form argv such as --snapshot-dir <path> is refused.
#
# build/examples/examples_manifest.json, written by cmake/NospExamples.cmake, is
# the single source of truth for this script:
#
#   * the executable path always comes from the manifest row's rel_path under the
#     CMake binary directory -- no path is ever probed or guessed;
#   * the working directory is always the repository root, the same cwd the
#     smoke CTest uses (cmake/NospExamples.cmake: add_test(... WORKING_DIRECTORY
#     ${CMAKE_SOURCE_DIR})), so an example's relative asset lookups such as
#     external/3d/bunny.obj.txt resolve exactly as they do under test, no matter
#     which category folder holds the binary;
#   * an unknown target is an HTTP 404 that names examples_manifest.json.
#
# Dependency-free: System.Net.HttpListener only.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts\dashboard_server.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\dashboard_server.ps1 -Port 8231 -NoBrowser
#
# Parameters:
#   -Port <n>     TCP port to listen on. Default 8123.
#   -NoBrowser    Do not open the default browser on startup (for automated checks).
# =============================================================================
[CmdletBinding()]
param(
    [ValidateRange(1, 65535)]
    [int]$Port = 8123,
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"

$ProjectRoot  = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$ExamplesDir  = Join-Path $ProjectRoot "build\examples"
$ManifestPath = Join-Path $ExamplesDir "examples_manifest.json"
$HtmlPath     = Join-Path $PSScriptRoot "dashboard.html"
# rel_path in the manifest ("examples/<folder>/<exe>") is relative to the CMake
# binary directory, which is the parent of the folder that holds the manifest.
$BuildDir     = Split-Path -Parent $ExamplesDir
# Playground ideas and their architecture diagrams (GET /ideas, GET /diagram).
$PlaygroundDir   = Join-Path $ProjectRoot "playground"
$DiagramDir      = Join-Path $ProjectRoot "doc\repport\diagrams"
$CatalogPath     = Join-Path $ProjectRoot "doc\ideas\catalog.json"
$IdeaNamePattern = '^[0-9]{2}_[a-z0-9_]+$'

# -----------------------------------------------------------------------------
# HTTP helpers
# -----------------------------------------------------------------------------
function Send-Body {
    param(
        [Parameter(Mandatory = $true)][System.Net.HttpListenerResponse]$Response,
        [Parameter(Mandatory = $true)][int]$StatusCode,
        [AllowEmptyString()][string]$Body = "",
        [string]$ContentType = "text/plain; charset=utf-8"
    )
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($Body)
    $Response.StatusCode = $StatusCode
    $Response.ContentType = $ContentType
    $Response.ContentLength64 = $bytes.Length
    if ($bytes.Length -gt 0) {
        $Response.OutputStream.Write($bytes, 0, $bytes.Length)
    }
}

function Send-Bytes {
    param(
        [Parameter(Mandatory = $true)][System.Net.HttpListenerResponse]$Response,
        [Parameter(Mandatory = $true)][byte[]]$Bytes,
        [Parameter(Mandatory = $true)][string]$ContentType
    )
    $Response.StatusCode = 200
    $Response.ContentType = $ContentType
    $Response.ContentLength64 = $Bytes.Length
    $Response.OutputStream.Write($Bytes, 0, $Bytes.Length)
}

# Query values are read case-insensitively so /launch?app=..&dryrun=1 works too.
function Get-QueryValue {
    param(
        [Parameter(Mandatory = $true)][System.Net.HttpListenerRequest]$Request,
        [Parameter(Mandatory = $true)][string]$Name
    )
    foreach ($key in $Request.QueryString.AllKeys) {
        if ($key -and ($key -ieq $Name)) {
            return [string]$Request.QueryString[$key]
        }
    }
    return $null
}

function Read-Manifest {
    # Re-read on every request: a reconfigure/rebuild is picked up immediately.
    if (-not (Test-Path -LiteralPath $ManifestPath -PathType Leaf)) { return $null }
    try {
        return (Get-Content -LiteralPath $ManifestPath -Raw -Encoding UTF8 | ConvertFrom-Json)
    } catch {
        return $null
    }
}

function Find-ExampleRow {
    # Match the manifest target (the documented key) or, for back-compat with the
    # old hand-written dashboard, the exe name. Nothing else resolves.
    param(
        [Parameter(Mandatory = $false)]$Manifest,
        [string]$App
    )
    if ([string]::IsNullOrWhiteSpace($App)) { return $null }
    $want = $App.Trim()
    $stem = $want
    if ($stem.Length -gt 4 -and $stem.ToLowerInvariant().EndsWith(".exe")) {
        $stem = $stem.Substring(0, $stem.Length - 4)
    }
    $rows = @($Manifest.examples)
    foreach ($row in $rows) {
        if (($row.target -ieq $want) -or ($row.target -ieq $stem)) { return $row }
    }
    foreach ($row in $rows) {
        if (($row.exe -ieq $want) -or ($row.exe -ieq ($stem + ".exe"))) { return $row }
    }
    return $null
}

function Get-ManifestProblem {
    if (-not (Test-Path -LiteralPath $ManifestPath -PathType Leaf)) {
        return "examples_manifest.json not found at $ManifestPath"
    }
    if (-not (Read-Manifest)) {
        return "examples_manifest.json at $ManifestPath is not valid JSON"
    }
    return $null
}

# -----------------------------------------------------------------------------
# Route handlers
# -----------------------------------------------------------------------------
function Invoke-ManifestRequest {
    param([System.Net.HttpListenerResponse]$Response)

    $problem = Get-ManifestProblem
    if ($problem) {
        Send-Body $Response 503 (
            "HTTP 503: the project has not been configured yet.`r`n" +
            "$problem`r`n" +
            "Configure the build so nosp_write_examples_manifest() writes it, for example:`r`n" +
            "    cmake -B build -S .`r`n" +
            "The dashboard cards, the category filter buttons, their counts and this " +
            "launcher's executable resolution all read that file, so nothing can be " +
            "served until it exists."
        )
        return
    }
    $bytes = [System.IO.File]::ReadAllBytes($ManifestPath)
    Send-Bytes $Response $bytes "application/json; charset=utf-8"
}

function Get-IdeaRows {
    # One row per playground/NN_* folder, re-read on every request like the manifest.
    $catalog = @{}
    if (Test-Path -LiteralPath $CatalogPath -PathType Leaf) {
        try {
            $parsed = Get-Content -LiteralPath $CatalogPath -Raw -Encoding UTF8 | ConvertFrom-Json
            foreach ($entry in @($parsed.ideas)) { $catalog[[string]$entry.id] = $entry }
        } catch { }
    }
    $rows = @()
    $folders = @(Get-ChildItem -LiteralPath $PlaygroundDir -Directory |
                 Where-Object { $_.Name -cmatch $IdeaNamePattern } | Sort-Object Name)
    foreach ($folder in $folders) {
        $id = $folder.Name
        $entry = $catalog[$id]
        $verdict = "NOT RUN"
        $verdictPath = Join-Path $PlaygroundDir "_output\$id\full\verdict.json"
        if (Test-Path -LiteralPath $verdictPath -PathType Leaf) {
            try {
                $verdict = [string](Get-Content -LiteralPath $verdictPath -Raw -Encoding UTF8 | ConvertFrom-Json).verdict
            } catch {
                $verdict = "UNREADABLE"
            }
        }
        $rows += [pscustomobject]@{
            id       = $id
            number   = $id.Substring(0, 2)
            name     = $id.Substring(3).Replace('_', ' ')
            family   = $(if ($entry) { [string]$entry.family } else { "" })
            one_line = $(if ($entry) { [string]$entry.one_line } else { "" })
            verdict  = $verdict
            diagram  = (Test-Path -LiteralPath (Join-Path $DiagramDir "$id.png") -PathType Leaf)
        }
    }
    return ,$rows
}

function Invoke-IdeasRequest {
    param([System.Net.HttpListenerResponse]$Response)
    $rows = Get-IdeaRows
    $payload = [pscustomobject]@{ version = 1; ideas = @($rows) }
    Send-Body $Response 200 ($payload | ConvertTo-Json -Depth 4 -Compress) "application/json; charset=utf-8"
}

function Invoke-DiagramRequest {
    param(
        [System.Net.HttpListenerRequest]$Request,
        [System.Net.HttpListenerResponse]$Response
    )
    # A strict folder name, then an existing playground folder: no path ever
    # comes from the query, so ..\ or an absolute path cannot reach the disk.
    $idea = Get-QueryValue $Request "idea"
    if ([string]::IsNullOrWhiteSpace($idea) -or ($idea -cnotmatch $IdeaNamePattern)) {
        Send-Body $Response 400 "HTTP 400: 'idea' must be a playground folder name such as 01_axis_split_model1."
        return
    }
    if (-not (Test-Path -LiteralPath (Join-Path $PlaygroundDir $idea) -PathType Container)) {
        Send-Body $Response 404 "HTTP 404: there is no playground idea '$idea'."
        return
    }
    $png = Join-Path $DiagramDir "$idea.png"
    if (-not (Test-Path -LiteralPath $png -PathType Leaf)) {
        Send-Body $Response 404 (
            "HTTP 404: idea '$idea' has no rendered diagram ($png).`r`n" +
            "Render doc/repport/diagrams/$idea.puml with PlantUML first."
        )
        return
    }
    Send-Bytes $Response ([System.IO.File]::ReadAllBytes($png)) "image/png"
}

function Test-SameOrigin {
    # Browsers attach Origin to every POST fetch; it must be this dashboard.
    # Non-browser clients (tests, curl) send none and are allowed: a hostile
    # web page cannot omit it.
    param([System.Net.HttpListenerRequest]$Request)
    $origin = [string]$Request.Headers["Origin"]
    if ([string]::IsNullOrEmpty($origin)) { return $true }
    return ($origin -eq "http://127.0.0.1:$Port") -or ($origin -eq "http://localhost:$Port")
}

# Launch arguments are an allowlist of numeric flags only (B5): free-form argv
# from an HTTP query (e.g. --snapshot-dir <any path>) is never forwarded.
$AllowedLaunchFlags = @("--smoke", "--delay-ms", "--step-level", "--start-step", "--seed")

function Invoke-LaunchRequest {
    param(
        [System.Net.HttpListenerRequest]$Request,
        [System.Net.HttpListenerResponse]$Response
    )

    $manifest = Read-Manifest
    if (-not $manifest) {
        Send-Body $Response 503 (
            "HTTP 503: the project has not been configured yet: " +
            "$(Get-ManifestProblem).`r`n" +
            "Configure the build (cmake -B build -S .) so build/examples/examples_manifest.json " +
            "exists; this launcher resolves every executable through it."
        )
        return
    }

    $app = Get-QueryValue $Request "app"
    if ([string]::IsNullOrWhiteSpace($app)) {
        Send-Body $Response 400 (
            "HTTP 400: missing 'app' query parameter.`r`n" +
            "Usage: /launch?app=<target>[&dryRun=1][&args=<argv>]  " +
            "(e.g. /launch?app=nosp_orbit_demo)."
        )
        return
    }

    $row = Find-ExampleRow $manifest $app
    if (-not $row) {
        Send-Body $Response 404 (
            "HTTP 404: unknown example '$app' -- it is not in examples_manifest.json." + "`r`n" +
            "build/examples/examples_manifest.json ($ManifestPath) is the single source of " +
            "truth for the dashboard and for this launcher, so no executable path can be " +
            "resolved for '$app'. Run scripts\dashboard_server.ps1 against a configured " +
            "build (cmake -B build -S .) or pick a target listed in that manifest."
        )
        return
    }

    # rel_path is manifest-supplied and relative to the CMake binary directory.
    $rel = ([string]$row.rel_path).Replace('/', '\')
    $exePath = [System.IO.Path]::GetFullPath((Join-Path $BuildDir $rel))

    if (-not (Test-Path -LiteralPath $exePath -PathType Leaf)) {
        Send-Body $Response 404 (
            "HTTP 404: example '$($row.target)' is declared in examples_manifest.json but its " +
            "executable is not on disk yet.`r`n" +
            "Resolved from rel_path '$($row.rel_path)': $exePath`r`n" +
            "Build the target first (cmake --build build --target $($row.target))."
        )
        return
    }

    # Extra argv passthrough: args=--smoke%205 -> @('--smoke','5').
    $rawArgs = Get-QueryValue $Request "args"
    $argv = @()
    if (-not [string]::IsNullOrWhiteSpace($rawArgs)) {
        $argv = @($rawArgs.Trim() -split '\s+' | Where-Object { $_ -ne "" })
        $badArg = $null
        if (($argv.Count % 2) -ne 0) { $badArg = "flags must come in '<flag> <integer>' pairs" }
        for ($i = 0; ($null -eq $badArg) -and ($i -lt $argv.Count); $i += 2) {
            if ($AllowedLaunchFlags -notcontains $argv[$i]) {
                $badArg = "flag '$($argv[$i])' is not allowed (allowed: $($AllowedLaunchFlags -join ', '))"
            } elseif ($argv[$i + 1] -notmatch '^[0-9]{1,9}$') {
                $badArg = "value '$($argv[$i + 1])' for $($argv[$i]) is not a non-negative integer"
            }
        }
        if ($null -ne $badArg) {
            Send-Body $Response 400 "HTTP 400: rejected launch args: $badArg."
            return
        }
    }

    $dryRunRaw = Get-QueryValue $Request "dryRun"
    $isDryRun = ($dryRunRaw -eq "1" -or $dryRunRaw -ieq "true")

    if ($isDryRun) {
        $payload = [pscustomobject]@{
            dry_run           = $true
            target            = [string]$row.target
            exe               = [string]$row.exe
            rel_path          = [string]$row.rel_path
            path              = $exePath
            exists            = $true
            working_directory = $ProjectRoot
            args              = @($argv)
            command_line      = ('"' + $exePath + '"' + $(if ($argv.Count -gt 0) { " " + ($argv -join " ") } else { "" }))
        }
        Send-Body $Response 200 ($payload | ConvertTo-Json -Compress) "application/json; charset=utf-8"
        return
    }

    try {
        # Working directory = repository root, exactly as the smoke CTest runs it.
        $proc = if ($argv.Count -gt 0) {
            Start-Process -FilePath $exePath -WorkingDirectory $ProjectRoot -ArgumentList $argv -PassThru
        } else {
            Start-Process -FilePath $exePath -WorkingDirectory $ProjectRoot -PassThru
        }
    } catch {
        Send-Body $Response 500 (
            "HTTP 500: failed to start '$($row.target)'.`r`n" +
            "path: $exePath`r`n" +
            "cwd:  $ProjectRoot`r`n" +
            "error: $($_.Exception.Message)"
        )
        return
    }

    Send-Body $Response 200 (
        "Launched $($row.target) (pid $($proc.Id))`r`n" +
        "path: $exePath`r`n" +
        "cwd:  $ProjectRoot`r`n" +
        "args: $($argv -join ' ')"
    )
}

# -----------------------------------------------------------------------------
# Listener
# -----------------------------------------------------------------------------
$listener = $null
$boundUrl = $null
foreach ($prefix in @("http://127.0.0.1:$Port/", "http://localhost:$Port/")) {
    $candidate = New-Object System.Net.HttpListener
    $candidate.Prefixes.Add($prefix)
    try {
        $candidate.Start()
        $listener = $candidate
        $boundUrl = $prefix
        break
    } catch {
        Write-Warning ("Could not bind {0}: {1}" -f $prefix, $_.Exception.Message)
        try { $candidate.Close() } catch { }
    }
}
if (-not $listener) {
    $hint = ("Could not start an HTTP listener on port {0}. Another listener may already " +
             "hold the port, or the URL prefix is reserved. Try another port: " +
             "powershell -ExecutionPolicy Bypass -File scripts\dashboard_server.ps1 -Port 8231") -f $Port
    throw $hint
}

Write-Host "==================================================" -ForegroundColor Cyan
Write-Host " NOSP Demonstrator Launcher running at $boundUrl" -ForegroundColor Green
Write-Host " Manifest: $ManifestPath" -ForegroundColor Gray
Write-Host " Press Ctrl+C to close." -ForegroundColor Gray
Write-Host "==================================================" -ForegroundColor Cyan

if (-not $NoBrowser) {
    Start-Process $boundUrl
}

try {
    while ($listener.IsListening) {
        $context = $listener.GetContext()
        try {
            $req = $context.Request
            $res = $context.Response

            # No CORS headers at all: the dashboard is served by this same
            # origin, so it never needs them, and without them a page from any
            # other origin can neither read our replies nor pass the preflight a
            # custom header forces (audit_20261006-182259, B5).
            $path = $req.Url.AbsolutePath

            if ($path -eq "/launch") {
                # Starting a process is a side effect: POST only, plus a custom
                # header (cross-origin => preflight => refused, since OPTIONS
                # gets no CORS answer), plus an Origin check when one is sent.
                if ($req.HttpMethod -ne "POST") {
                    Send-Body $res 405 "HTTP 405: /launch requires POST with header 'X-NOSP-Launch: 1'."
                } elseif ($req.Headers["X-NOSP-Launch"] -ne "1") {
                    Send-Body $res 403 "HTTP 403: /launch requires header 'X-NOSP-Launch: 1'."
                } elseif (-not (Test-SameOrigin $req)) {
                    Send-Body $res 403 ("HTTP 403: cross-origin /launch refused (Origin '" +
                                        [string]$req.Headers["Origin"] + "').")
                } else {
                    Invoke-LaunchRequest $req $res
                }
            } elseif ($req.HttpMethod -ne "GET") {
                Send-Body $res 405 "HTTP 405: only GET is supported here (POST for /launch)."
            } elseif ($path -eq "/manifest") {
                $res.AddHeader("Cache-Control", "no-store")
                Invoke-ManifestRequest $res
            } elseif ($path -eq "/ideas") {
                $res.AddHeader("Cache-Control", "no-store")
                Invoke-IdeasRequest $res
            } elseif ($path -eq "/diagram") {
                $res.AddHeader("Cache-Control", "no-store")
                Invoke-DiagramRequest $req $res
            } elseif (($path -eq "/") -or ($path -eq "/index.html") -or ($path -eq "/dashboard.html")) {
                if (Test-Path -LiteralPath $HtmlPath -PathType Leaf) {
                    Send-Bytes $res ([System.IO.File]::ReadAllBytes($HtmlPath)) "text/html; charset=utf-8"
                } else {
                    Send-Body $res 404 "HTTP 404: $HtmlPath not found."
                }
            } else {
                Send-Body $res 404 (
                    "HTTP 404: unknown path '$path'.`r`n" +
                    "Available: GET /, GET /manifest, GET /ideas, GET /diagram?idea=<id>, " +
                    "POST /launch?app=<target>"
                )
            }
        } catch {
            try { Send-Body $context.Response 500 "HTTP 500: $($_.Exception.Message)" } catch { }
        } finally {
            try { $context.Response.Close() } catch { }
        }
    }
} finally {
    $listener.Stop()
    $listener.Close()
    Write-Host "NOSP Demonstrator Launcher stopped." -ForegroundColor Gray
}
