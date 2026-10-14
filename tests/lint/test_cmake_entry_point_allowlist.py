"""
Lint test for the explicit entry-point allowlist (plan_cmake_glob_hygiene.md).

NOSP_ENTRY_POINT_SOURCES in CMakeLists.txt must list exactly the files under the
core-glob directories (src/camera, src/spatial, src/neural, src/render,
src/benchmark) that define `int main(` / `auto main(` / `wmain(`. The same rule
is enforced at configure time; this test catches drift without configuring.
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CORE_GLOB_DIRS = ("camera", "spatial", "neural", "render", "benchmark")
# Same rule as cmake/NospEntryPointGuard.cmake: the int|auto prefix keeps GLSL
# `void main()` inside shader string literals from matching.
MAIN_RE = re.compile(r"(?:^|[ \t\r\n])(?:int|auto)[ \t\r\n]+w?main[ \t\r\n]*\(")


def defines_main(text):
    return MAIN_RE.search("\n" + text) is not None


def listed_entry_points(cmake_text):
    m = re.search(r"set\(\s*NOSP_ENTRY_POINT_SOURCES\s+(.*?)\)", cmake_text, re.S)
    assert m is not None, "set(NOSP_ENTRY_POINT_SOURCES ...) not found in CMakeLists.txt"
    return [tok for tok in m.group(1).split() if not tok.startswith("#")]


def tree_entry_points(root):
    found = set()
    for sub in CORE_GLOB_DIRS:
        for path in (root / "src" / sub).rglob("*.cpp"):
            if defines_main(path.read_text(encoding="utf-8", errors="replace")):
                found.add(path.relative_to(root).as_posix())
    return found


def check_agreement(listed, found, root):
    errors = []
    for rel in listed:
        path = root / rel
        if not path.is_file():
            errors.append(f"listed but missing: {rel}")
        elif not defines_main(path.read_text(encoding="utf-8", errors="replace")):
            errors.append(f"listed but defines no main(): {rel}")
    for rel in sorted(found - set(listed)):
        errors.append(f"defines main() but is not listed: {rel}")
    return errors


def test_allowlist_matches_tree():
    listed = listed_entry_points((REPO_ROOT / "CMakeLists.txt").read_text(encoding="utf-8"))
    assert len(listed) == len(set(listed)), "NOSP_ENTRY_POINT_SOURCES has duplicates"
    errors = check_agreement(listed, tree_entry_points(REPO_ROOT), REPO_ROOT)
    assert not errors, "; ".join(errors)


def test_glsl_void_main_is_not_an_entry_point():
    assert not defines_main('const char* k = "#version 330\\nvoid main() { }";')
    assert defines_main("int main() { return 0; }")
    assert defines_main("auto main(int argc, char** argv) -> int { return 0; }")
    assert defines_main("int wmain() { return 0; }")


def test_unlisted_probe_is_reported():
    # Mutation check: a main() file the list does not name must be reported.
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "src" / "spatial").mkdir(parents=True)
        (root / "src" / "spatial" / "Probe.cpp").write_text("int main() { return 0; }\n")
        (root / "src" / "spatial" / "Listed.cpp").write_text("int main() { return 0; }\n")
        (root / "src" / "spatial" / "NoMain.cpp").write_text("int f() { return 0; }\n")
        found = tree_entry_points(root)
        errors = check_agreement(["src/spatial/Listed.cpp", "src/spatial/NoMain.cpp"], found, root)
        assert errors == [
            "listed but defines no main(): src/spatial/NoMain.cpp",
            "defines main() but is not listed: src/spatial/Probe.cpp",
        ], errors


if __name__ == "__main__":
    # Plain-Python runner so CTest (cmake_entry_point_allowlist_lint) needs no pytest.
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
    print(f"cmake_entry_point_allowlist: {len(tests)} tests, {failures} failures")
    sys.exit(1 if failures else 0)
