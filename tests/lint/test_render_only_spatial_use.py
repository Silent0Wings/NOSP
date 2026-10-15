"""
Render-only translation units must not acquire an out-of-line spatial call
(render-demo-link-graph-latent-gap).

The targets that compile PartitionGizmoVisualizer.cpp / PartitionGizmoDemo.cpp
(nosp_partition_gizmo_demo, nosp_viewer_presets_demo, nosp_viewer_presets_tests)
link no src/spatial/*.cpp. That only works while these files use header-only
spatial types. NOSP_MODULE_LINK_DEPS can only guard edges somebody declared;
this lint makes the "render-only" property itself checked:

  * each file may include only its allowlisted nosp/spatial headers;
  * every nosp::spatial name it references must be on its allowlist of
    header-only types (`using namespace nosp::spatial` is refused, since it
    would hide unqualified calls from this check).

Adding a spatial call therefore fails here first; the fix is to link the
module (and add a NOSP_MODULE_LINK_DEPS row), not to widen the allowlist blindly.
"""

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# file -> (allowed nosp/spatial headers, allowed nosp::spatial names: header-only types only)
RENDER_ONLY = {
    "src/render/PartitionGizmoVisualizer.cpp": (set(), set()),
    "include/nosp/render/PartitionGizmoVisualizer.hpp": (set(), set()),
    "src/render/PartitionGizmoDemo.cpp": (
        {"nosp/spatial/TraversalKernel.hpp", "nosp/spatial/SpatialIndex.hpp"},
        {"Triangle", "Frustum", "FrustumPlane"},  # POD / in-class inline Intersects
    ),
}

INCLUDE_RE = re.compile(r'#\s*include\s*"(nosp/spatial/[^"]+)"')
NAME_RE = re.compile(r"\bnosp::spatial::([A-Za-z_]\w*)")
USING_NS_RE = re.compile(r"\busing\s+namespace\s+nosp::spatial\b")


def strip_comments(text):
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


def violations(rel, text, allowed_headers, allowed_names):
    errors = []
    code = strip_comments(text)
    for inc in INCLUDE_RE.findall(code):
        if inc not in allowed_headers:
            errors.append(f"{rel}: includes {inc} (not in its render-only allowlist)")
    for name in sorted(set(NAME_RE.findall(code))):
        if name not in allowed_names:
            errors.append(f"{rel}: references nosp::spatial::{name} (not a header-only allowlisted type)")
    if USING_NS_RE.search(code):
        errors.append(f"{rel}: `using namespace nosp::spatial` hides unqualified spatial calls from this check")
    return errors


def test_render_only_files_stay_render_only():
    errors = []
    for rel, (headers, names) in RENDER_ONLY.items():
        path = REPO_ROOT / rel
        assert path.is_file(), f"{rel} missing; update RENDER_ONLY"
        errors += violations(rel, path.read_text(encoding="utf-8"), headers, names)
    assert not errors, "; ".join(errors)


def test_seeded_violations_are_caught():
    headers, names = RENDER_ONLY["src/render/PartitionGizmoDemo.cpp"]
    good = '#include "nosp/spatial/TraversalKernel.hpp"\nusing nosp::spatial::Triangle;\n'
    assert violations("x.cpp", good, headers, names) == []
    bad_include = good + '#include "nosp/spatial/MeshSplitter.hpp"\n'
    assert any("MeshSplitter.hpp" in e for e in violations("x.cpp", bad_include, headers, names))
    bad_call = good + "auto r = nosp::spatial::TriIntersect(t, ray);\n"
    assert any("TriIntersect" in e for e in violations("x.cpp", bad_call, headers, names))
    bad_using = good + "using namespace nosp::spatial;\n"
    assert any("using namespace" in e for e in violations("x.cpp", bad_using, headers, names))
    commented = good + "// nosp::spatial::MeshSplitter is not used here\n"
    assert violations("x.cpp", commented, headers, names) == []


if __name__ == "__main__":
    # Plain-Python runner so CTest (render_only_spatial_use_lint) needs no pytest.
    failures = 0
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        try:
            fn()
            print(f"PASS {name}")
        except AssertionError as exc:
            failures += 1
            print(f"FAIL {name}: {exc}")
    print(f"render_only_spatial_use: {len(tests)} tests, {failures} failures")
    sys.exit(1 if failures else 0)
