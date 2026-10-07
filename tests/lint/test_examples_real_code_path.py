"""
Examples must call the REAL pipeline code (plan_pipeline_stage_examples.md HTP G
`real_code_path_lint`; audit_20261006-182259 W3).

    python tests/lint/test_examples_real_code_path.py <repo_root>

Scans src/examples/** and src/render/example/** (and their headers) for:
  * private OBJ parsing     -- sscanf with a "%f %f %f" vertex pattern;
  * placeholder scenes      -- GenerateSyntheticScene / BuildSyntheticScene /
                               LoadBunnyOrSyntheticScene / StubPredictor;
  * re-implemented pipeline -- a DEFINITION (not a call) of a function named like
    the scorer, builder, collector or traversal kernel.
Every exception must be listed in tests/lint/examples_real_code_allowlist.txt as
`relative/path:IDENTIFIER -- justification -- owner`; an unlisted hit fails, and
so does an allowlist line whose hit no longer exists (stale exception).
Exit 0 = clean, 1 = violations.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

PLACEHOLDERS = ("GenerateSyntheticScene", "BuildSyntheticScene", "LoadBunnyOrSyntheticScene",
                "StubPredictor")
PIPELINE_FUNCS = ("TraceRay", "TraceRaySet", "TraverseRay", "BuildWithSplit", "BuildDefaultSAH",
                  "EvaluateViewpoint", "EvaluateViewpointWithCachedRays", "ProfileViewpoint",
                  "SlabTestInv", "TriIntersect", "ClassifyTriangles", "AuditHeadroom",
                  "ComputeFileSha256Hex", "ParseObjMesh", "LoadObjMesh", "GenerateRayGrid")
OBJ_SSCANF = re.compile(r'sscanf\s*\([^;]*"%f\s+%f\s+%f')
DEF_RE = re.compile(
    # A definition: return type, an UNQUALIFIED name (a `ns::Name(` is a call),
    # a parameter list with no nested ')' (a wrapped `f(x)) {` inside an `if` is
    # a call), then the body brace.
    r"^[ \t]*(?:static\s+|inline\s+|constexpr\s+|\[\[nodiscard\]\]\s*)*[\w:<>,\s\*&]+?(?<!::)\b(" +
    "|".join(PIPELINE_FUNCS) + r")\s*\([^;{}()]*\)\s*(?:const\s*)?(?:noexcept\s*)?\{", re.MULTILINE)


def strip_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    return re.sub(r"//[^\n]*", "", text)


def main() -> int:
    repo = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]).resolve()
    roots = [repo / "src" / "examples", repo / "src" / "render" / "example",
             repo / "include" / "nosp" / "render" / "example"]
    files = [p for r in roots if r.is_dir() for p in r.rglob("*") if p.suffix in (".cpp", ".hpp", ".h")]
    hits: set[str] = set()
    for f in files:
        rel = f.relative_to(repo).as_posix()
        code = strip_comments(f.read_text(encoding="utf-8", errors="replace"))
        for name in PLACEHOLDERS:
            if re.search(rf"\b{name}\b", code):
                hits.add(f"{rel}:{name}")
        if OBJ_SSCANF.search(code):
            hits.add(f"{rel}:sscanf-obj-parser")
        for m in DEF_RE.finditer(code):
            hits.add(f"{rel}:{m.group(1)}")

    allow_path = repo / "tests" / "lint" / "examples_real_code_allowlist.txt"
    allowed: dict[str, str] = {}
    bad_lines: list[str] = []
    if allow_path.is_file():
        for raw in allow_path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = [p.strip() for p in line.split("--")]
            if len(parts) < 3 or not parts[1] or not parts[2]:
                bad_lines.append(line)
                continue
            allowed[parts[0]] = parts[1]

    failures = 0
    print(f"scanned {len(files)} example source(s)")
    for h in sorted(hits):
        if h in allowed:
            print(f"ALLOWED  {h}  ({allowed[h]})")
        else:
            print(f"FAIL     {h}: example re-implements or substitutes pipeline code")
            failures += 1
    for key in sorted(set(allowed) - hits):
        print(f"FAIL     stale allowlist entry (no such hit any more): {key}")
        failures += 1
    for line in bad_lines:
        print(f"FAIL     allowlist line needs 'path:ID -- justification -- owner': {line}")
        failures += 1
    print(f"examples_real_code_path: {failures} failure(s), {len(hits)} hit(s), "
          f"{len(allowed)} allowlisted")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
