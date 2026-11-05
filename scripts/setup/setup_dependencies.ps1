param (
    [switch]$DownloadSpatialLibs = $true,
    [switch]$CheckOnnxRuntime = $true,
    # Opt-in (torch is a large download): create tools/training/.venv and install
    # the training package. CMake's E09 bound-run fixture and every training /
    # pipeline script need it (setup-deps-fresh-machine, 2026-10-28).
    [switch]$TrainingVenv,
    # With -TrainingVenv: install the newest versions pyproject.toml allows, not requirements.lock.
    [switch]$PythonRanges
)

$ProjectRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $ProjectRoot

# Clones $Url into $Dir and detaches at $Ref (full or abbreviated commit, or a tag).
# Verifies HEAD against the pin for existing git checkouts and warns on mismatch; it
# never rewrites an existing checkout, because a local patch may live there. A
# directory without .git is reported as unverifiable, since `git -C` there would act
# on the parent repository instead.
function Install-PinnedRepo {
    param([string]$Dir, [string]$Url, [string]$Ref)
    $dest = Join-Path $ProjectRoot $Dir
    $label = "$Dir @ $($Ref.Substring(0, [Math]::Min(8, $Ref.Length)))"
    if (Test-Path $dest) {
        if (-not (Test-Path (Join-Path $dest ".git"))) {
            Write-Host "  [OK] $Dir present (not a git checkout; pin not verifiable)." -ForegroundColor Yellow
            return
        }
        $want = git -C $dest rev-parse --verify --quiet "$Ref^{commit}" 2>$null
        $have = git -C $dest rev-parse HEAD 2>$null
        if ($want -and $want -eq $have) {
            Write-Host "  [OK] $label verified." -ForegroundColor Green
        } else {
            Write-Host "  [WARN] $Dir is at $have, pin is $Ref. Not changed; check out the pin by hand." -ForegroundColor Red
        }
        return
    }
    Write-Host "  [CLONING] $Url -> $label..." -ForegroundColor Yellow
    git clone --quiet $Url $dest
    if ($LASTEXITCODE -ne 0) {
        Write-Host "  [WARN] Failed to clone $Url" -ForegroundColor Red
        return
    }
    git -C $dest checkout --quiet --detach $Ref
    if ($LASTEXITCODE -eq 0) {
        Write-Host "  [OK] Cloned $label" -ForegroundColor Green
    } else {
        Write-Host "  [WARN] $Ref not found in $Url; $Dir is left on the default branch." -ForegroundColor Red
    }
}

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
} elseif (Test-Path "$ProjectRoot\raylib-master.zip") {
    Write-Host "  [NOTICE] Extracting Raylib from raylib-master.zip..." -ForegroundColor Yellow
    Expand-Archive -Path "$ProjectRoot\raylib-master.zip" -DestinationPath "$ProjectRoot\external\temp" -Force
    Move-Item "$ProjectRoot\external\temp\raylib-master\*" "$ProjectRoot\external\raylib" -Force
    Remove-Item "$ProjectRoot\external\temp" -Recurse -Force
} else {
    # setup-deps-fresh-machine (2026-10-28): a fresh checkout has neither
    # external/raylib nor the old raylib-master.zip. That is fine: CMakeLists.txt
    # FetchContent-s raylib at its pinned commit when external/raylib is absent.
    Write-Host "  [OK] external/raylib absent: CMake fetches raylib at its pinned commit (FetchContent)." -ForegroundColor Green
}

# 3. Spatial Partition Libraries
if ($DownloadSpatialLibs) {
    Write-Host "`n--- Spatial Partition Libraries (C++20 Header-Only) ---" -ForegroundColor Yellow
    # Every library is cloned and detached at its pin. The pins for the header-only
    # libraries are the upstream HEADs they were restored at on 2026-10-11, because
    # their original revisions were never recorded (they are not verified originals).
    # tinybvh's pin is the revision every recorded tinybvh number was measured with
    # (byte-identical local tiny_bvh.h, owner decision 2026-11-05; it was bfd3e819).
    # A change to any pin must also be made in .agents/dependencies.md.
    $spatialLibs = @(
        @{ Dir = "external\Octree";                         Url = "https://github.com/attcs/Octree.git";                 Ref = "082c9304ea477a7f723e53b3d90f4106717d4ca8" },
        @{ Dir = "external\sparse_spatial_hash";            Url = "https://github.com/queelius/sparse_spatial_hash.git"; Ref = "dc16ac17c8fc0ec3e59dc739da390c63e7431b83" },
        @{ Dir = "external\bvh";                            Url = "https://github.com/madmann91/bvh.git";                Ref = "ad9f7ee3fa54014cef8e789a8d45a3c2e7a117d0" },
        @{ Dir = "external\Indexicon-Spatial-Library-main"; Url = "https://github.com/psimatis/Indexicon-Spatial-Library.git"; Ref = "1cb460953bc2af4967db8d398af8a20ff71f552e" },
        @{ Dir = "external\tinybvh";                        Url = "https://github.com/jbikker/tinybvh.git";              Ref = "53076ad6" }
    )

    foreach ($lib in $spatialLibs) {
        Install-PinnedRepo -Dir $lib.Dir -Url $lib.Url -Ref $lib.Ref
    }

    # Local patch, Indexicon only (NOT upstream). Upstream HEAD redefines FixedVector when
    # rtree_mbr.hpp and kdtree.hpp are both included. Wrap it in the FIXED_VECTOR_DEFINED
    # guard that kdtree.hpp already uses. Re-applied after every fresh clone; recorded in
    # external/Indexicon-Spatial-Library-main/VENDOR.md.
    $rtreeHeader = "$ProjectRoot\external\Indexicon-Spatial-Library-main\indexes\rtree_mbr.hpp"
    if (Test-Path $rtreeHeader) {
        $text = [System.IO.File]::ReadAllText($rtreeHeader)
        if ($text.Contains("#ifndef FIXED_VECTOR_DEFINED")) {
            Write-Host "  [OK] Indexicon FixedVector guard present (local patch)." -ForegroundColor Green
        } else {
            $nl = if ($text.Contains("`r`n")) { "`r`n" } else { "`n" }
            $open  = "template <typename T, size_t Capacity>$nl" + "struct FixedVector {"
            $close = "    void resize(size_t new_size) { count = new_size; }$nl" + "};$nl"
            $openCount  = ([regex]::Matches($text, [regex]::Escape($open))).Count
            $closeCount = ([regex]::Matches($text, [regex]::Escape($close))).Count
            if ($openCount -eq 1 -and $closeCount -eq 1) {
                $text = $text.Replace($open, "#ifndef FIXED_VECTOR_DEFINED$nl#define FIXED_VECTOR_DEFINED$nl" + $open)
                $text = $text.Replace($close, $close + "#endif$nl")
                [System.IO.File]::WriteAllText($rtreeHeader, $text)
                Write-Host "  [WARN] Applied Indexicon local FixedVector guard to rtree_mbr.hpp (not upstream)." -ForegroundColor Yellow
            } else {
                Write-Host "  [WARN] Indexicon FixedVector anchors not found; rtree_mbr.hpp differs from the pin." -ForegroundColor Red
                Write-Host "         Add the FIXED_VECTOR_DEFINED guard by hand (see external/Indexicon-Spatial-Library-main/VENDOR.md)." -ForegroundColor Gray
            }
        }
    } else {
        Write-Host "  [WARN] Indexicon not present; its FixedVector patch was not applied." -ForegroundColor Red
    }

    # nlohmann/json v3.11.3: single header, pinned by SHA-256 (same policy as the bunny
    # below). The hash comes from the restored copy and is NOT yet checked against the
    # upstream release asset. A mismatch removes the file so it cannot be used silently.
    Write-Host "`n--- Header-Only JSON (nlohmann/json v3.11.3) ---" -ForegroundColor Yellow
    $jsonPath = "$ProjectRoot\external\nlohmann\json.hpp"
    $jsonUrl  = "https://raw.githubusercontent.com/nlohmann/json/v3.11.3/single_include/nlohmann/json.hpp"
    $jsonSha  = "9bea4c8066ef4a1c206b2be5a36302f8926f7fdc6087af5d20b417d0cf103ea6"

    if ((Test-Path $jsonPath) -and ((Get-FileHash -Algorithm SHA256 $jsonPath).Hash.ToLower() -eq $jsonSha)) {
        Write-Host "  [OK] external/nlohmann/json.hpp present and verified." -ForegroundColor Green
    } else {
        if (Test-Path $jsonPath) {
            Write-Host "  [WARN] external/nlohmann/json.hpp SHA-256 MISMATCH; removing it." -ForegroundColor Red
            Remove-Item $jsonPath -Force -ErrorAction SilentlyContinue
        }
        Write-Host "  [DOWNLOADING] $jsonUrl" -ForegroundColor Yellow
        New-Item -ItemType Directory -Path (Split-Path -Parent $jsonPath) -Force | Out-Null
        try {
            Invoke-WebRequest -Uri $jsonUrl -OutFile $jsonPath -UseBasicParsing
        } catch {
            Write-Host "  [WARN] Download failed: $($_.Exception.Message)" -ForegroundColor Red
        }
        if (Test-Path $jsonPath) {
            $actual = (Get-FileHash -Algorithm SHA256 $jsonPath).Hash.ToLower()
            if ($actual -eq $jsonSha) {
                Write-Host "  [OK] Downloaded and verified nlohmann/json.hpp" -ForegroundColor Green
            } else {
                Write-Host "  [WARN] Downloaded nlohmann/json.hpp FAILED SHA-256 verification (actual $actual)." -ForegroundColor Red
                Remove-Item $jsonPath -Force -ErrorAction SilentlyContinue
            }
        } else {
            Write-Host "         Fetch it manually from $jsonUrl" -ForegroundColor Gray
            Write-Host "         and place it at external/nlohmann/json.hpp." -ForegroundColor Gray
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

# 5. Canonical Target Mesh (Stanford Bunny)
#    `external/*` is git-ignored, so the bunny has to be re-downloadable. It is
#    the asset every "measured on the bunny" claim depends on, so a digest
#    mismatch is a HARD FAILURE rather than a warning: a wrong mesh left on disk
#    would silently invalidate downstream training data and benchmark artefacts.
if ($DownloadSpatialLibs) {
    Write-Host "`n--- Canonical Target Mesh (Stanford Bunny) ---" -ForegroundColor Yellow
    $bunnyPath = "$ProjectRoot\external\3d\bunny.obj.txt"
    $bunnyUrl  = "https://graphics.stanford.edu/~mdfisher/Data/Meshes/bunny.obj"
    $bunnySha  = "e4bfe098950c61c42190fefe8f23ad7b469da8d5d488c8f8e28a0e0b00c4c88c"

    $needsDownload = $true
    if (Test-Path $bunnyPath) {
        $actual = (Get-FileHash -Algorithm SHA256 $bunnyPath).Hash.ToLower()
        if ($actual -eq $bunnySha) {
            Write-Host "  [OK] bunny.obj.txt present and verified (SHA-256 $($actual.Substring(0,16))...)" -ForegroundColor Green
            $needsDownload = $false
        } else {
            Write-Host "  [WARN] bunny.obj.txt SHA-256 MISMATCH" -ForegroundColor Red
            Write-Host "         expected $bunnySha" -ForegroundColor Red
            Write-Host "         actual   $actual" -ForegroundColor Red
            Remove-Item $bunnyPath -Force -ErrorAction SilentlyContinue
            Write-Host "         Removed the corrupt file so it cannot silently feed downstream training." -ForegroundColor Red
            exit 1
        }
    }

    # The tracked copy is the same bytes, and the upstream host can be unreachable
    # (it failed every CI run): prefer it, and let the digest check below verify it.
    $bunnyPinned = "$ProjectRoot\assets\canonical\bunny.obj.txt"
    if ($needsDownload -and (Test-Path $bunnyPinned)) {
        New-Item -ItemType Directory -Path (Split-Path -Parent $bunnyPath) -Force | Out-Null
        Copy-Item $bunnyPinned $bunnyPath -Force
        $actual = (Get-FileHash -Algorithm SHA256 $bunnyPath).Hash.ToLower()
        if ($actual -eq $bunnySha) {
            Write-Host "  [OK] bunny.obj.txt restored from assets/canonical (SHA-256 verified)" -ForegroundColor Green
            $needsDownload = $false
        } else {
            Write-Host "  [WARN] assets/canonical/bunny.obj.txt SHA-256 mismatch; trying the download" -ForegroundColor Red
            Remove-Item $bunnyPath -Force -ErrorAction SilentlyContinue
        }
    }

    if ($needsDownload) {
        Write-Host "  [DOWNLOADING] $bunnyUrl" -ForegroundColor Yellow
        Write-Host "                -> external/3d/bunny.obj.txt" -ForegroundColor Yellow
        New-Item -ItemType Directory -Path (Split-Path -Parent $bunnyPath) -Force | Out-Null
        try {
            Invoke-WebRequest -Uri $bunnyUrl -OutFile $bunnyPath -UseBasicParsing
        } catch {
            Write-Host "  [WARN] Download failed: $($_.Exception.Message)" -ForegroundColor Red
            Write-Host "         Fetch it manually from $bunnyUrl" -ForegroundColor Gray
            Write-Host "         and place it at external/3d/bunny.obj.txt" -ForegroundColor Gray
            exit 1
        }

        $actual = (Get-FileHash -Algorithm SHA256 $bunnyPath).Hash.ToLower()
        if ($actual -eq $bunnySha) {
            Write-Host "  [OK] Downloaded and verified (SHA-256 $($actual.Substring(0,16))...)" -ForegroundColor Green
        } else {
            Write-Host "  [WARN] Downloaded file FAILED SHA-256 verification" -ForegroundColor Red
            Write-Host "         expected $bunnySha" -ForegroundColor Red
            Write-Host "         actual   $actual" -ForegroundColor Red
            Remove-Item $bunnyPath -Force -ErrorAction SilentlyContinue
            Write-Host "         Removed the bad file; the mesh is NOT usable." -ForegroundColor Red
            exit 1
        }
    }

    Write-Host "  [OK] Expected geometry: 2,503 vertices / 4,968 triangles." -ForegroundColor Gray
    Write-Host "       Verify headless with: .\build\bin\nosp_datagen.exe --check-mesh" -ForegroundColor Gray
}

# 7. Training venv (tools/training/.venv)
Write-Host "`n--- Training venv (tools/training/.venv) ---" -ForegroundColor Yellow
$venvPy = "$ProjectRoot\tools\training\.venv\Scripts\python.exe"
if (Test-Path $venvPy) {
    Write-Host "  [OK] $venvPy present" -ForegroundColor Green
} elseif ($TrainingVenv) {
    $basePy = $null
    # Prefer 3.9, the version requirements.lock was frozen on: `py -3` can pick a release too new for onnxruntime.
    $pathPyVer = if (Get-Command python -ErrorAction SilentlyContinue) { & python -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null }
    if ($pathPyVer -eq "3.9") { $basePy = @("python") }
    elseif (Get-Command py -ErrorAction SilentlyContinue) {
        & py -3.9 --version *> $null
        $basePy = if ($LASTEXITCODE -eq 0) { @("py", "-3.9") } else { @("py", "-3") }
    }
    elseif ($pathPyVer) { $basePy = @("python") }
    if (-not $basePy) {
        Write-Host "  [WARN] no Python 3 found (py launcher or python on PATH); install Python 3.9+ first" -ForegroundColor Red
        exit 1
    }
    Write-Host "  [CREATING] tools/training/.venv with $($basePy -join ' ')" -ForegroundColor Yellow
    & $basePy[0] @($basePy | Select-Object -Skip 1) -m venv "$ProjectRoot\tools\training\.venv"
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $venvPy)) {
        Write-Host "  [WARN] venv creation failed" -ForegroundColor Red
        exit 1
    }
    & $venvPy -m pip install --upgrade pip
    # requirements.lock is what recorded results used, frozen on Python 3.9 (owner decision 2026-11-05).
    $venvVer = & $venvPy -c "import sys; print('%d.%d' % sys.version_info[:2])"
    if (-not $PythonRanges -and $venvVer -eq "3.9") {
        & $venvPy -m pip install -r "$ProjectRoot\tools\training\requirements.lock"
        if ($LASTEXITCODE -eq 0) { & $venvPy -m pip install --no-deps -e "$ProjectRoot\tools\training" }
    } else {
        if (-not $PythonRanges) {
            Write-Host "  [WARN] Python $venvVer is not the 3.9 the lock was frozen on: installing from ranges, so results may differ" -ForegroundColor Yellow
        }
        & $venvPy -m pip install -e "$ProjectRoot\tools\training[dev]"
    }
    if ($LASTEXITCODE -ne 0) {
        Write-Host "  [WARN] pip install of tools/training failed (see above)" -ForegroundColor Red
        exit 1
    }
    Write-Host "  [OK] training venv created and tools/training installed" -ForegroundColor Green
} else {
    Write-Host "  [NOTICE] absent. CMake with NOSP_BUILD_TESTS=ON (E09 fixture) and the training /" -ForegroundColor Yellow
    Write-Host "           pipeline scripts need it: rerun with -TrainingVenv (large torch download)," -ForegroundColor Yellow
    Write-Host "           or configure with -DNOSP_BUILD_TESTS=OFF." -ForegroundColor Yellow
}

Write-Host "`n[NOSP] Dependency setup check complete." -ForegroundColor Green
