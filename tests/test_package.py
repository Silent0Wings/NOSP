"""Checks of the NOSP installer's inputs (tools/package, tools/install): fast and deterministic, no build, no install.

Run with the developer venv: tools/training/.venv/Scripts/python.exe -I -m pytest tests/test_package.py -q
The replay smoke of the stage and of the MSI extract (GUI runs) is tools/package/smoke_replay.py, not part of this file.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools" / "package"))
import collect_files  # noqa: E402

MANIFEST = json.loads((REPO / "tools" / "package" / "package_manifest.json").read_text(encoding="utf-8"))
STAGE = REPO / ".ignore" / "package" / "stage"
# Inputs of the env-gated same-answers checks (developer diagnostics), deliberately not shipped.
CHECK_ONLY = (
    "winning_ideas/_output/146_shadow_caster_table_frustum/full/08_draw",
    "playground/_output/168_scene_stored_tables/full/02_tool/table_checks",
    "playground/_output/149_gpu_resident_visibility/full/06_guard",
)

# Large inputs a feature offers only when the file is present (a developer's repository): the installed app does not
# ship them, the feature skips them with a reason, and the smoke run from an extracted installer proves the feature
# still loads without them (features 220 and 223, added 2026-11-29). Never list a file a feature cannot run without.
OPTIONAL_WHEN_PRESENT = (
    "external/splat_scenes/markkellogg/bonsai/bonsai.ksplat",     # 220: the full scenes (198 MB); bonsai_trimmed.ksplat ships
    "external/splat_scenes/markkellogg/truck/truck.ksplat",
    "external/splat_scenes/markkellogg/garden/garden.ksplat",
    "external/splat_scenes/markkellogg/stump/stump.ksplat",
    "external/3d/stanford/converted/happy_buddha.obj.txt",       # 223: the third statue (42 MB); armadillo and dragon ship
)


@pytest.fixture(scope="module")
def resolved():
    groups, empty = collect_files.resolve(MANIFEST)
    files = {f for fs in groups.values() for f in fs}
    return groups, empty, files


def test_every_manifest_entry_matches_files(resolved):
    _, empty, _ = resolved
    assert empty == [], f"manifest entries matching nothing: {empty}"


def test_nothing_excluded_is_shipped(resolved):
    _, _, files = resolved
    bad = [f for f in files if "/.venv/" in f or "__pycache__" in f or f.endswith((".pdb", ".pyc", ".ilk"))]
    assert bad == []


def test_install_paths_stay_short(resolved):
    # C:\Program Files\NOSP\ is 20 characters; MAX_PATH is 260
    _, _, files = resolved
    longest = max(files, key=len)
    assert len(longest) + 21 < 250, longest


def _app_paths():
    """Repo-relative replay paths written as string literals in the app's loaders."""
    found = set()
    for folder in ("src/features", "src/scene", "src/ui", "include/nosp/features", "include/nosp/scene", "include/nosp/render"):
        for p in (REPO / folder).rglob("*.[ch]pp"):
            for m in re.finditer(r'"((?:winning_ideas|playground|external|assets)/[^"*]+)"', p.read_text(encoding="utf-8", errors="replace")):
                found.add(m.group(1).rstrip("/"))
    return found


def test_app_replay_paths_are_shipped(resolved):
    _, _, files = resolved
    missing = []
    for path in sorted(_app_paths()):
        if path.startswith(CHECK_ONLY) or "..." in path or path in OPTIONAL_WHEN_PRESENT:
            continue
        target = REPO / path
        if target.is_file():
            if path not in files:
                missing.append(path)
        elif target.is_dir():
            if not any(f.startswith(path + "/") for f in files):
                missing.append(path + "/")
        # a prefix such as "external/3d/dragon_res" or "winning_ideas/_output/": covered by the folder checks
    assert missing == [], f"the app reads these, the manifest ships nothing there: {missing}"


def test_training_tools_are_shipped(resolved):
    _, _, files = resolved
    sandbox = (REPO / "tools" / "sessions_sandbox").rglob("*.py")
    names = set()
    for p in sandbox:
        names |= set(re.findall(r'"((?:nosp|hgl)_[a-z0-9_]+\.exe)"', p.read_text(encoding="utf-8")))
    shipped = {Path(f).name for f in files if f.endswith(".exe")}
    assert names and names <= shipped, sorted(names - shipped)


def test_lock_matches_the_venv():
    py = REPO / "tools" / "training" / ".venv" / "Scripts" / "python.exe"
    if not py.exists():
        pytest.skip("no developer venv")
    r = subprocess.run([str(py), "-I", str(REPO / "tools" / "package" / "freeze_requirements.py"), "--check"],
                       capture_output=True, text=True, timeout=180)
    assert r.returncode == 0, r.stdout + r.stderr


def test_lock_pins_exact_versions():
    lines = (REPO / "tools" / "install" / "requirements-training.lock").read_text(encoding="utf-8").splitlines()
    pins = [l for l in lines if l and not l.startswith(("#", "--"))]
    assert all(re.fullmatch(r"[A-Za-z0-9_.\-]+==[A-Za-z0-9_.+\-]+", l) for l in pins), pins
    assert "torch==2.8.0+cu126" in pins
    assert "--extra-index-url https://download.pytorch.org/whl/cu126" in lines
    assert not any(l.lower().startswith(("pytest==", "pluggy==", "iniconfig==")) for l in pins)


def test_installer_script_sources():
    ps1 = (REPO / "tools" / "install" / "install_training_deps.ps1").read_text(encoding="utf-8")
    assert "https://www.python.org/ftp/python/$PyVersion/python-$PyVersion-amd64.exe" in ps1
    assert "$PyVersion = '3.9.13'" in ps1
    assert "Get-AuthenticodeSignature" in ps1 and "'Python Software Foundation'" in ps1
    assert "$MinDriver = 560" in ps1


def test_installer_dry_run_writes_nothing(tmp_path):
    root = tmp_path / "deps"
    bat = REPO / "tools" / "install" / "install_training_deps.bat"
    r = subprocess.run(["cmd", "/d", "/c", str(bat), "--dry-run", "--root", str(root)], capture_output=True, text=True, timeout=120)
    out = r.stdout + r.stderr
    if "no NVIDIA GPU" in out:
        pytest.skip("no NVIDIA GPU on this machine")
    assert r.returncode == 0, out
    assert "nothing downloaded, installed or written" in out
    assert "python-3.9.13-amd64.exe" in out
    assert not root.exists()


def test_stage_is_consistent():
    marker = STAGE / collect_files.ROOT_MARKER
    if not marker.exists():
        pytest.skip("no stage (run tools/package/collect_files.py)")
    listed = {}
    for line in (STAGE / collect_files.SHA_LIST).read_text(encoding="utf-8").splitlines():
        digest, rel = line.split("  ", 1)
        listed[rel] = digest
    on_disk = {p.relative_to(STAGE).as_posix() for p in STAGE.rglob("*") if p.is_file()}
    assert on_disk - set(listed) <= {collect_files.SHA_LIST, collect_files.REPORT}
    assert set(listed) <= on_disk
    for rel in ("build/bin/nosp_app.exe", "build/bin/vcruntime140.dll", "build-variants/x149/bin/msvcp140.dll",
                "tools/install/install_training_deps.bat", collect_files.ROOT_MARKER):
        assert rel in listed, rel
        assert collect_files.sha256(STAGE / rel) == listed[rel], rel


def test_optional_inputs_have_a_shipped_stand_in(resolved):
    """Each optional input's feature still has data in the installer: the trimmed splat scene and two statues with atlases."""
    _, _, files = resolved
    for needed in ("external/splat_scenes/markkellogg/bonsai/bonsai_trimmed.ksplat",
                   "external/3d/stanford/converted/armadillo.obj.txt", "external/3d/dragon_res1.obj.txt",
                   "winning_ideas/_output/183_curved_occlusion_statues/full/06_train/armadillo/seed1337/atlas.x179f.bin",
                   "winning_ideas/_output/183_curved_occlusion_statues/full/06_train/dragon_res1/seed1337/atlas.x179f.bin"):
        assert needed in files, needed
