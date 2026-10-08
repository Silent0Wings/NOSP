"""
No duplicated draw/orbit helpers in the legacy demos (demo-scenedraw-helper-migration).

    python tests/lint/test_demo_helper_duplication.py <repo_root>
    python tests/lint/test_demo_helper_duplication.py <repo_root> --selftest

Scans every ``src/**/*Demo.cpp`` for a private DEFINITION (not a call) of one of
the helpers the migration hoisted onto ``SceneDraw`` / ``SceneDrawMath``:

  * ``HandleMouseOrbit``
  * ``ApplyOrbit*``  (``ApplyOrbit`` / ``ApplyOrbitCamera`` -- private camera
    writers, e.g. the +X-yaw one ViewerPresetsDemo used to keep for itself)
  * ``BuildModelFromTriangles``
  * ``DrawPlaneQuad``
  * ``DrawFrustum*``  (``DrawFrustumEdges`` / ``DrawFrustumWire`` / ``DrawFrustumWireframe``)

The definition test reuses the regex from ``test_examples_real_code_path.py``:
a DEFINITION needs a return type, an unqualified name (a ``ns::Name(`` is a call),
a parameter list with no nested ``)`` (a wrapped ``f(x)) {`` inside an ``if`` is a
call), and a body brace. Calls and ``using`` declarations never match.

Every exception must be listed in ``tests/lint/demo_helper_allowlist.txt`` as
``relative/path:IDENTIFIER -- justification -- owner``; an unlisted hit fails, and
so does an allowlist line whose hit no longer exists (stale exception).

``--selftest`` writes a temporary ``Demo.cpp`` defining each helper and asserts
that every definition is detected, so a regression in the regex itself fails.

Exit 0 = clean (or self-test passed), 1 = violations.
"""

from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path

FUNCS = ("HandleMouseOrbit", "BuildModelFromTriangles", "DrawPlaneQuad")
# Private camera writers: the bare ``ApplyOrbit`` a demo keeps next to its
# orbit state, and the shared name it would shadow (``ApplyOrbitCamera``).
ORBIT = r"ApplyOrbit[A-Za-z]*"
FRUSTUM = r"DrawFrustum[A-Za-z]*"

DEF_RE = re.compile(
    # A definition: return type, an UNQUALIFIED name (a `ns::Name(` is a call),
    # a parameter list with no nested ')' (a wrapped `f(x)) {` inside an `if` is
    # a call), then the body brace.
    r"^[ \t]*(?:static\s+|inline\s+|constexpr\s+|\[\[nodiscard\]\]\s*)*[\w:<>,\s\*&]+?(?<!::)\b(" +
    "|".join(FUNCS) + "|" + ORBIT + "|" + FRUSTUM + r")\s*\([^;{}()]*\)\s*(?:const\s*)?(?:noexcept\s*)?\{",
    re.MULTILINE,
)


def strip_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    return re.sub(r"//[^\n]*", "", text)


def hits_in(code: str) -> set[str]:
    return set(DEF_RE.findall(code))


def parse_allowlist(path: Path) -> tuple[dict[str, str], list[str]]:
    allowed: dict[str, str] = {}
    bad_lines: list[str] = []
    if not path.is_file():
        return allowed, bad_lines
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("--")]
        if len(parts) < 3 or not parts[1] or not parts[2]:
            bad_lines.append(line)
            continue
        allowed[parts[0]] = parts[1]
    return allowed, bad_lines


def scan_demos(repo: Path) -> tuple[set[str], int]:
    files = sorted((repo / "src").rglob("*Demo.cpp"))
    hits: set[str] = set()
    for f in files:
        rel = f.relative_to(repo).as_posix()
        for name in hits_in(f.read_text(encoding="utf-8", errors="replace")):
            hits.add(f"{rel}:{name}")
    return hits, len(files)


def selftest() -> int:
    """Prove the definition regex catches every helper it must reject."""
    cases = {
        "HandleMouseOrbit": "void HandleMouseOrbit(Camera3D& cam) {\n    cam.position.x = 0.0f;\n}\n",
        "BuildModelFromTriangles": "Model BuildModelFromTriangles(const std::vector<Triangle>& t) {\n    return Model{};\n}\n",
        "DrawPlaneQuad": "void DrawPlaneQuad(const Plane3& p, const Box3& b, Color fill, Color edge) {\n}\n",
        "DrawFrustumEdges": "void DrawFrustumEdges(const OrbitPose& pose, float fovy, Color c) {\n}\n",
        "DrawFrustumWire": "void DrawFrustumWire(const Camera3D& cam, float a, float n, float f, Color c) {\n}\n",
        "DrawFrustumWireframe": "void DrawFrustumWireframe(const Camera3D& cam, float a, float n, float f, Color c) {\n}\n",
        "ApplyOrbit": "void ApplyOrbit(const OrbitState& o, Camera3D& cam) {\n    cam.position.x = 0.0f;\n}\n",
        "ApplyOrbitCamera": "void ApplyOrbitCamera(const OrbitState& o, Camera3D& cam) {\n}\n",
    }
    failures = 0
    for name, code in cases.items():
        found = hits_in(code)
        if name not in found:
            print(f"FAIL  self-test: definition of {name} was NOT detected")
            failures += 1
        else:
            print(f"OK    self-test: definition of {name} detected")

    # A call and a using-declaration must NOT be flagged as definitions.
    non_defs = {
        "call": "        HandleMouseOrbit(cam);\n",
        "qualified-call": "        nosp::render::example::DrawFrustumWireframe(cam, 1.0f, 0.1f, 10.0f, GREEN);\n",
        "using": "using nosp::render::example::DrawPlaneQuad;\n",
        "wrapped-call": "        if (HandleMouseOrbit(cam)) break;\n",
        "orbit-camera-call": "        ApplyOrbitCamera(orbit, cam);\n",
        "orbit-camera-using": "using nosp::render::example::ApplyOrbitCamera;\n",
    }
    for name, code in non_defs.items():
        found = hits_in(code)
        if found:
            print(f"FAIL  self-test: non-definition '{name}' falsely flagged as {sorted(found)}")
            failures += 1
        else:
            print(f"OK    self-test: non-definition '{name}' not flagged")

    print(f"demo_helper_duplication self-test: {failures} failure(s)")
    return 1 if failures else 0


def main() -> int:
    repo = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]).resolve()
    if "--selftest" in sys.argv:
        return selftest()

    allow_path = repo / "tests" / "lint" / "demo_helper_allowlist.txt"
    allowed, bad_lines = parse_allowlist(allow_path)

    hits, file_count = scan_demos(repo)

    failures = 0
    print(f"scanned {file_count} demo source(s)")
    for h in sorted(hits):
        if h in allowed:
            print(f"ALLOWED  {h}  ({allowed[h]})")
        else:
            print(f"FAIL     {h}: demo re-defines a hoisted SceneDraw helper")
            failures += 1
    for key in sorted(set(allowed) - hits):
        print(f"FAIL     stale allowlist entry (no such hit any more): {key}")
        failures += 1
    for line in bad_lines:
        print(f"FAIL     allowlist line needs 'path:ID -- justification -- owner': {line}")
        failures += 1

    print(f"demo_helper_duplication: {failures} failure(s), {len(hits)} hit(s), "
          f"{len(allowed)} allowlisted")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
