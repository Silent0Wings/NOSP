# Minimal NOSP Dashboard Server
$Port = 8123
$listener = New-Object System.Net.HttpListener
$listener.Prefixes.Add("http://127.0.0.1:$Port/")
$listener.Start()

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$ExamplesDir = Join-Path $ProjectRoot "build\examples"
$HtmlPath = Join-Path $PSScriptRoot "dashboard.html"

Write-Host "==================================================" -ForegroundColor Cyan
Write-Host " NOSP Demonstrator Launcher running at http://127.0.0.1:$Port/" -ForegroundColor Green
Write-Host " Press Ctrl+C to close." -ForegroundColor Gray
Write-Host "==================================================" -ForegroundColor Cyan

Start-Process "http://127.0.0.1:$Port/"

try {
    while ($listener.IsListening) {
        $context = $listener.GetContext()
        $req = $context.Request
        $res = $context.Response

        # Enable CORS for local fetch
        $res.AddHeader("Access-Control-Allow-Origin", "*")

        if ($req.Url.AbsolutePath -eq "/launch") {
            $app = $req.QueryString["app"]
            if ($app) {
                if (-not $app.EndsWith(".exe")) { $app += ".exe" }
                $exePath = Join-Path $ExamplesDir $app
                if (Test-Path $exePath) {
                    Start-Process -FilePath $exePath -WorkingDirectory $ExamplesDir
                    $bytes = [System.Text.Encoding]::UTF8.GetBytes("Launched $app")
                    $res.StatusCode = 200
                    $res.OutputStream.Write($bytes, 0, $bytes.Length)
                } else {
                    $bytes = [System.Text.Encoding]::UTF8.GetBytes("Not found: $exePath")
                    $res.StatusCode = 404
                    $res.OutputStream.Write($bytes, 0, $bytes.Length)
                }
            }
        } else {
            if (Test-Path $HtmlPath) {
                $bytes = [System.IO.File]::ReadAllBytes($HtmlPath)
                $res.ContentType = "text/html; charset=utf-8"
                $res.StatusCode = 200
                $res.OutputStream.Write($bytes, 0, $bytes.Length)
            } else {
                $res.StatusCode = 404
            }
        }
        $res.Close()
    }
} finally {
    $listener.Stop()
    $listener.Close()
}
