"""
Lint test for the PartitionGizmo / PartitionGizmoVisualizer role comments
(plan_partition_gizmo_vs_visualizer_name_collision.md).

Each class doc-comment names the targets that compile its .cpp explicitly
("Compiled explicitly by targets: a, b, c"). This test checks that list against
CMakeLists.txt in both directions, so a later target rename or a new consumer
breaks the test instead of silently making the documentation wrong again.
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# header -> the translation unit whose consumers the comment documents
GIZMO_HEADERS = {
    "include/nosp/render/PartitionGizmo.hpp": "src/render/PartitionGizmo.cpp",
    "include/nosp/render/PartitionGizmoVisualizer.hpp": "src/render/PartitionGizmoVisualizer.cpp",
}

TARGET_DECL_RE = re.compile(r"^\s*(?:add_executable|add_library|nosp_add_example)\(\s*([A-Za-z0-9_]+)", re.M)


def documented_targets(header_text):
    comment = " ".join(line.strip().lstrip("/").strip()
                       for line in header_text.splitlines() if line.strip().startswith("///"))
    m = re.search(r"Compiled explicitly by targets:\s*(.*?)\(", comment)
    assert m is not None, "no 'Compiled explicitly by targets:' sentence in the class doc-comment"
    return {t.strip() for t in m.group(1).replace(" and ", ",").split(",") if t.strip()}


def explicit_consumers(cmake_text, cpp):
    """Targets whose own declaration block lists `cpp` (core-glob use excluded)."""
    decls = list(TARGET_DECL_RE.finditer(cmake_text))
    consumers = set()
    for i, m in enumerate(decls):
        end = decls[i + 1].start() if i + 1 < len(decls) else len(cmake_text)
        block = cmake_text[m.start():end]
        # Close the block at the call's matching ')' so later lines never leak in.
        depth, stop = 0, len(block)
        for j, ch in enumerate(block):
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    stop = j
                    break
        code = "\n".join(line.split("#", 1)[0] for line in block[:stop].splitlines())
        if re.search(r"(^|[\s/\"])" + re.escape(cpp) + r"\b", code):
            consumers.add(m.group(1))
    return consumers


def check(cmake_text, headers):
    errors = []
    for header, cpp in GIZMO_HEADERS.items():
        documented = documented_targets(headers[header])
        actual = explicit_consumers(cmake_text, cpp)
        for t in sorted(documented - actual):
            errors.append(f"{header}: documents '{t}', which does not compile {cpp}")
        for t in sorted(actual - documented):
            errors.append(f"{header}: '{t}' compiles {cpp} but is not documented")
    return errors


def _read_all():
    cmake = (REPO_ROOT / "CMakeLists.txt").read_text(encoding="utf-8")
    headers = {h: (REPO_ROOT / h).read_text(encoding="utf-8") for h in GIZMO_HEADERS}
    return cmake, headers


def test_role_comments_match_cmake():
    cmake, headers = _read_all()
    errors = check(cmake, headers)
    assert not errors, "; ".join(errors)


def test_demo_disclaimer_present():
    _, headers = _read_all()
    text = headers["include/nosp/render/PartitionGizmo.hpp"]
    assert "nosp_partition_gizmo_demo does NOT use this class" in " ".join(
        line.strip().lstrip("/").strip() for line in text.splitlines())


def test_seeded_target_rename_is_caught():
    cmake, headers = _read_all()
    renamed = cmake.replace("nosp_add_example(nosp_partition_gizmo_demo",
                            "nosp_add_example(nosp_partition_gizmo_demo_renamed")
    assert renamed != cmake, "control: the seeded rename must change CMakeLists.txt text"
    errors = check(renamed, headers)
    assert any("documents 'nosp_partition_gizmo_demo'" in e for e in errors), errors
    assert any("'nosp_partition_gizmo_demo_renamed' compiles" in e for e in errors), errors


if __name__ == "__main__":
    # Plain-Python runner so CTest (gizmo_role_comments_lint) needs no pytest.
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
    print(f"gizmo_role_comments: {len(tests)} tests, {failures} failures")
    sys.exit(1 if failures else 0)
