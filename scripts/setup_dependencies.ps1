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

# 4. Check & Download ONNX Runtime
if ($CheckOnnxRuntime) {
    Write-Host "`n--- ONNX Runtime C++ ---" -ForegroundColor Yellow
    $ortPath = "$ProjectRoot\external\onnxruntime"
    if (Test-Path "$ortPath\include\onnxruntime_cxx_api.h") {
        Write-Host "  [OK] ONNX Runtime C++ package verified in external/onnxruntime" -ForegroundColor Green
    } else {
        Write-Host "  [DOWNLOADING] Downloading official ONNX Runtime C++ v1.30.0 for Windows x64..." -ForegroundColor Yellow
        $zipUrl = "https://github.com/microsoft/onnxruntime/releases/download/v1.30.0/onnxruntime-win-x64-1.30.0.zip"
        $tempZip = "$ProjectRoot\external\onnxruntime_temp.zip"
        $tempExtract = "$ProjectRoot\external\onnx_temp_extract"

        try {
            Invoke-WebRequest -Uri $zipUrl -OutFile $tempZip -UseBasicParsing
            Write-Host "  [EXTRACTING] Extracting into external/onnxruntime..." -ForegroundColor Yellow
            Expand-Archive -Path $tempZip -DestinationPath $tempExtract -Force
            
            $innerFolder = Get-ChildItem -Path $tempExtract -Directory | Select-Object -First 1
            if (-not (Test-Path $ortPath)) { New-Item -ItemType Directory -Path $ortPath -Force | Out-Null }
            Move-Item -Path "$($innerFolder.FullName)\*" -Destination $ortPath -Force

            Remove-Item $tempZip -Force -ErrorAction SilentlyContinue
            Remove-Item $tempExtract -Recurse -Force -ErrorAction SilentlyContinue
            Write-Host "  [OK] ONNX Runtime C++ successfully installed to external/onnxruntime" -ForegroundColor Green
        } catch {
            Write-Host "  [WARN] Failed to automatically download ONNX Runtime: $($_.Exception.Message)" -ForegroundColor Red
            Write-Host "         Please manually download from https://github.com/microsoft/onnxruntime/releases" -ForegroundColor Gray
            Write-Host "         and extract into external/onnxruntime." -ForegroundColor Gray
        }
    }
}

Write-Host "`n[NOSP] Dependency setup check complete." -ForegroundColor Green
