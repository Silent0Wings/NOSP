"""
Lint test ensuring build entry points (CMakeLists.txt, CMakePresets.json, scripts/build.bat, scripts/build.ps1)
agree on the intended default for NOSP_BUILD_BENCHMARKS.
"""

import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_presets_benchmark_default_is_on():
    presets_file = REPO_ROOT / "CMakePresets.json"
    assert presets_file.is_file(), "CMakePresets.json must exist"
    data = json.loads(presets_file.read_text(encoding="utf-8"))
    base_preset = next((p for p in data.get("configurePresets", []) if p.get("name") == "base"), None)
    assert base_preset is not None, "base preset must exist in CMakePresets.json"
    bench_val = base_preset.get("cacheVariables", {}).get("NOSP_BUILD_BENCHMARKS")
    assert bench_val == "ON", f"base preset NOSP_BUILD_BENCHMARKS must be 'ON', got {bench_val}"


def test_cmakelists_option_default_is_on():
    cmakelists = REPO_ROOT / "CMakeLists.txt"
    assert cmakelists.is_file(), "CMakeLists.txt must exist"
    content = cmakelists.read_text(encoding="utf-8")
    m = re.search(r'option\s*\(\s*NOSP_BUILD_BENCHMARKS\s+"[^"]*"\s+(ON|OFF)\s*\)', content)
    assert m is not None, "option(NOSP_BUILD_BENCHMARKS ...) not found in CMakeLists.txt"
    assert m.group(1) == "ON", f"CMakeLists.txt option default must be ON, got {m.group(1)}"


def test_build_bat_does_not_hardcode_benchmarks_off():
    bat_file = REPO_ROOT / "scripts" / "build.bat"
    assert bat_file.is_file(), "scripts/build.bat must exist"
    content = bat_file.read_text(encoding="utf-8")
    assert "NOSP_BUILD_BENCHMARKS=OFF" not in content, "scripts/build.bat must not hardcode NOSP_BUILD_BENCHMARKS=OFF"


def test_build_ps1_defaults_to_preset():
    ps1_file = REPO_ROOT / "scripts" / "build.ps1"
    assert ps1_file.is_file(), "scripts/build.ps1 must exist"
    content = ps1_file.read_text(encoding="utf-8")
    assert "$EnableBenchmarks = $false" not in content, "scripts/build.ps1 must not default benchmarks to OFF"


if __name__ == "__main__":
    # Plain-Python runner so CTest (benchmark_option_lint) needs no pytest.
    import sys

    failures = 0
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        try:
            fn()
            print(f"PASS {name}")
        except AssertionError as exc:
            failures += 1
            print(f"FAIL {name}: {exc}")
    print(f"build_entry_points_agree: {len(tests)} tests, {failures} failures")
    sys.exit(1 if failures else 0)
