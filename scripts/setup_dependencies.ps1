param (
    [switch]$DownloadSpatialLibs = $true,
    [switch]$CheckOnnxRuntime = $true
)

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

Write-Host "===================================================" -ForegroundColor Cyan
Write-Host "[NOSP] Verifying & Setting Up Dependencies" -ForegroundColor Cyan
Write-Host "===================================================" -ForegroundColor Cyan

# 1. Check Toolchain
Write-Host "`n--- Toolchain Checks ---" -ForegroundColor Yellow
$tools = @("cmake", "python", "git")
foreach ($t in $tools) {
    $found = Get-Command $t -ErrorAction SilentlyContinue
    if ($found) {
        Write-Host "  [OK] $t found: $($found.Source)" -ForegroundColor Green
    } else {
        Write-Host "  [WARN] $t not found in PATH." -ForegroundColor Red
    }
}

# 2. Check Raylib
Write-Host "`n--- Raylib ---" -ForegroundColor Yellow
if (Test-Path "$ProjectRoot\external\raylib\src\raylib.h") {
    Write-Host "  [OK] Raylib source verified in external/raylib" -ForegroundColor Green
} else {
    Write-Host "  [NOTICE] Extracting Raylib from raylib-master.zip..." -ForegroundColor Yellow
    Expand-Archive -Path "$ProjectRoot\raylib-master.zip" -DestinationPath "$ProjectRoot\external\temp" -Force
    Move-Item "$ProjectRoot\external\temp\raylib-master\*" "$ProjectRoot\external\raylib" -Force
    Remove-Item "$ProjectRoot\external\temp" -Recurse -Force
}

# 3. Spatial Partition Libraries
if ($DownloadSpatialLibs) {
    Write-Host "`n--- Spatial Partition Libraries (C++20 Header-Only) ---" -ForegroundColor Yellow
    $spatialLibs = @{
        "external\Octree"             = "https://github.com/attcs/Octree.git";
        "external\sparse_spatial_hash" = "https://github.com/queelius/sparse_spatial_hash.git";
        "external\bvh"                 = "https://github.com/madmann91/bvh.git"
    }

    foreach ($entry in $spatialLibs.GetEnumerator()) {
        $dest = Join-Path $ProjectRoot $entry.Key
        if (Test-Path $dest) {
            Write-Host "  [OK] $($entry.Key) present." -ForegroundColor Green
        } else {
            Write-Host "  [CLONING] $($entry.Value) -> $($entry.Key)..." -ForegroundColor Yellow
            git clone --depth 1 $entry.Value $dest
            if ($LASTEXITCODE -eq 0) {
                Write-Host "  [OK] Cloned $($entry.Key)" -ForegroundColor Green
            } else {
                Write-Host "  [WARN] Failed to clone $($entry.Value)" -ForegroundColor Red
            }
        }
    }
}

# 4. Check ONNX Runtime
if ($CheckOnnxRuntime) {
    Write-Host "`n--- ONNX Runtime C++ ---" -ForegroundColor Yellow
    $ortPath = "$ProjectRoot\external\onnxruntime"
    if (Test-Path "$ortPath\include\onnxruntime_cxx_api.h") {
        Write-Host "  [OK] ONNX Runtime C++ headers found in $ortPath" -ForegroundColor Green
    } else {
        Write-Host "  [INFO] ONNX Runtime C++ not found in external/onnxruntime." -ForegroundColor Gray
        Write-Host "         Download pre-compiled Windows zip from:" -ForegroundColor Gray
        Write-Host "         https://github.com/microsoft/onnxruntime/releases" -ForegroundColor Cyan
        Write-Host "         Extract into external/onnxruntime (with include/, lib/, bin/)." -ForegroundColor Gray
    }
}

Write-Host "`n[NOSP] Dependency setup check complete." -ForegroundColor Green
