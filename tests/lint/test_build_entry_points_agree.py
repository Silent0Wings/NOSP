"""
Lint test ensuring build entry points (CMakeLists.txt, CMakePresets.json, scripts/build/build.bat, scripts/build/build.ps1)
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
    bat_file = REPO_ROOT / "scripts" / "build" / "build.bat"
    assert bat_file.is_file(), "scripts/build/build.bat must exist"
    content = bat_file.read_text(encoding="utf-8")
    assert "NOSP_BUILD_BENCHMARKS=OFF" not in content, "scripts/build/build.bat must not hardcode NOSP_BUILD_BENCHMARKS=OFF"


def benchmarks_off_outside_switch(content):
    """1-based line numbers of every `-DNOSP_BUILD_BENCHMARKS=OFF` NOT inside an
    `if ($NoBenchmarks) { ... }` block. Benchmarks are ON by default; only the
    explicit -NoBenchmarks switch may turn them off (build-ps1-lint-vacuous)."""
    # Brace-matched spans of every `if ($NoBenchmarks) { ... }` body.
    spans = []
    for m in re.finditer(r"if\s*\(\s*\$NoBenchmarks\s*\)\s*\{", content, re.I):
        depth, i = 1, m.end()
        while i < len(content) and depth:
            depth += {"{": 1, "}": -1}.get(content[i], 0)
            i += 1
        spans.append((m.end(), i))
    bad = []
    for m in re.finditer(r"-DNOSP_BUILD_BENCHMARKS=OFF", content, re.I):
        if not any(a <= m.start() < b for a, b in spans):
            bad.append(content.count("\n", 0, m.start()) + 1)
    return bad


def test_build_ps1_benchmarks_off_only_behind_switch():
    ps1_file = REPO_ROOT / "scripts" / "build" / "build.ps1"
    assert ps1_file.is_file(), "scripts/build/build.ps1 must exist"
    content = ps1_file.read_text(encoding="utf-8")
    bad = benchmarks_off_outside_switch(content)
    assert not bad, f"scripts/build/build.ps1 turns benchmarks OFF outside `if ($NoBenchmarks)` at line(s) {bad}"


def test_benchmarks_off_check_catches_a_seeded_violation():
    good = "if ($NoBenchmarks) {\n    cmake --preset release -DNOSP_BUILD_BENCHMARKS=OFF\n} else {\n    cmake --preset release\n}\n"
    bad = "cmake --preset release -DNOSP_BUILD_BENCHMARKS=OFF\n"
    else_branch = "if ($NoBenchmarks) {\n    cmake --preset release\n} else {\n    cmake --preset release -DNOSP_BUILD_BENCHMARKS=OFF\n}\n"
    assert benchmarks_off_outside_switch(good) == []
    assert benchmarks_off_outside_switch(bad) == [1]
    assert benchmarks_off_outside_switch(else_branch) == [4]


def build_ps1_switches():
    """The parameter names declared in scripts/build/build.ps1's param() block."""
    content = (REPO_ROOT / "scripts" / "build" / "build.ps1").read_text(encoding="utf-8")
    block = re.search(r"param\s*\((.*?)\)\s*\n", content, re.S | re.I)
    assert block is not None, "scripts/build/build.ps1 has no param() block"
    return {name.lower() for name in re.findall(r"\]\s*\$(\w+)", block.group(1))}


def find_stale_build_ps1_switches(declared, texts):
    """(file, switch) for every `build.ps1 -Switch` call naming an undeclared switch.

    build.ps1 has no [CmdletBinding()], so PowerShell does NOT reject an unknown
    switch: it lands in $args and is silently ignored. scripts/run/run_benchmarks.*
    passed `-EnableBenchmarks` for that reason long after the switch was renamed
    (found 2026-10-15), working only because ON is the default.
    """
    stale = []
    for name, text in texts:
        for call in re.finditer(r"build\.ps1['\"]?((?:\s+-\w+)+)", text):
            for switch in re.findall(r"-(\w+)", call.group(1)):
                if switch.lower() not in declared:
                    stale.append((name, switch))
    return stale


def test_build_ps1_callers_use_declared_switches():
    declared = build_ps1_switches()
    texts = []
    for pattern in ("scripts/**/*.bat", "scripts/**/*.ps1", "playground/**/*.bat", "playground/**/*.ps1"):
        for path in REPO_ROOT.glob(pattern):
            if path.name == "build.ps1":
                continue
            texts.append((str(path.relative_to(REPO_ROOT)), path.read_text(encoding="utf-8", errors="replace")))
    stale = find_stale_build_ps1_switches(declared, texts)
    assert not stale, f"build.ps1 called with undeclared switches (silently ignored): {stale}"


def test_stale_switch_detector_is_not_vacuous():
    # The 2026-10-15 regression, seeded: must be reported.
    seeded = [("seed.ps1", "& \"$PSScriptRoot\\build.ps1\" -EnableBenchmarks -Reconfigure")]
    assert find_stale_build_ps1_switches({"buildtype", "nobenchmarks", "reconfigure"}, seeded) == [
        ("seed.ps1", "EnableBenchmarks")
    ]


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
