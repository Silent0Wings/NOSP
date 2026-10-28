"""
Placeholder-elimination ratchet (backlog `placeholder-elimination-guard`;
.ignore/implementation/plan_placeholder_elimination_guard.md).

    python tests/lint/test_no_placeholders.py <repo_root>
    python tests/lint/test_no_placeholders.py --selftest   (seeded-violation cases in a temp repo)

Scans src/, include/ and tools/ (skipping tests/, .venv, build dirs, external/)
for placeholder markers and reports every hit as path:line:token:
  * identifiers      -- StubPredictor, SynthesizeData, GenerateSyntheticScene,
                        BuildSyntheticScene, LoadBunnyOrSyntheticScene, Dummy
  * dummy ONNX        -- dummy_onnx (case-insensitive)
  * phrases          -- not yet scaffolded, Synthetic Data Mode, placeholder,
                        TODO: real model (case-insensitive)
  * silent defaults  -- synthetic=args.synthetic or / synthetic or not dataset_path
  * private OBJ parser -- sscanf(..., "%f %f %f") outside src/render/MeshAsset.cpp
Comments are scanned too (the plan wants them matched).

Every hit must be covered by a line in tests/lint/placeholder_allowlist.txt:

    path:token  # owner-entry-id  reason

The allowlist is matched on path and token, not line number, so edits do not
break it. Failures: an unlisted hit; an allowlist line whose hit is gone (stale);
a malformed line; a line without an owner entry id or a reason; a duplicate line.
Exit 0 = clean, 1 = violations.
"""

from __future__ import annotations

import os
import re
import sys
import tempfile
from pathlib import Path

SCAN_ROOTS = ("src", "include", "tools", "scripts")
SOURCE_SUFFIXES = {".cpp", ".cc", ".cxx", ".c", ".hpp", ".hh", ".hxx", ".h", ".inl",
                   ".py", ".js", ".ts", ".ps1", ".psm1", ".cmake", ".sh", ".bat", ".cmd"}
SKIP_DIR_RE = re.compile(r"^(tests|external|node_modules|__pycache__|build|_build|cmake-build.*|build-.*)$")
OWNER_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
MIN_REASON_CHARS = 8

IDENTIFIERS = ("StubPredictor", "SynthesizeData", "GenerateSyntheticScene",
               "BuildSyntheticScene", "LoadBunnyOrSyntheticScene", "Dummy")
PHRASES = ("not yet scaffolded", "Synthetic Data Mode", "placeholder", "TODO: real model")
SILENT_DEFAULTS = ("synthetic=args.synthetic or", "synthetic or not dataset_path")
OBJ_SSCANF = re.compile(r'sscanf\s*\([^;]*"%f\s+%f\s+%f')
OBJ_PARSER_EXEMPT = "src/render/MeshAsset.cpp"

# (token, compiled pattern, relative paths exempt from this token)
PATTERNS: list[tuple[str, re.Pattern[str], frozenset[str]]] = []
for _name in IDENTIFIERS:
    PATTERNS.append((_name, re.compile(rf"\b{re.escape(_name)}\b"), frozenset()))
PATTERNS.append(("dummy_onnx", re.compile(r"dummy_onnx", re.IGNORECASE), frozenset()))
for _phrase in PHRASES:
    PATTERNS.append((_phrase, re.compile(re.escape(_phrase), re.IGNORECASE), frozenset()))
for _default in SILENT_DEFAULTS:
    PATTERNS.append((_default, re.compile(re.escape(_default)), frozenset()))
PATTERNS.append(("sscanf-obj-parser", OBJ_SSCANF, frozenset({OBJ_PARSER_EXEMPT})))


def iter_source_files(repo: Path):
    for root_name in SCAN_ROOTS:
        root = repo / root_name
        if not root.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            # Prune skipped and dot-directories (.venv, .pytest_cache, ...) in place.
            dirnames[:] = [d for d in dirnames
                           if not d.startswith(".") and not SKIP_DIR_RE.match(d)]
            for name in filenames:
                path = Path(dirpath) / name
                if path.suffix in SOURCE_SUFFIXES:
                    yield path


def scan(repo: Path) -> tuple[list[tuple[str, int, str]], int]:
    """Return (hits as (rel_path, line, token), number of files scanned)."""
    hits: list[tuple[str, int, str]] = []
    files = 0
    for path in iter_source_files(repo):
        files += 1
        rel = path.relative_to(repo).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        for token, pattern, exempt in PATTERNS:
            if rel in exempt:
                continue
            for m in pattern.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                hits.append((rel, line, token))
    hits.sort()
    return hits, files


def load_allowlist(path: Path) -> tuple[dict[str, tuple[str, str, int]], list[str]]:
    """Return ({'path:token': (owner, reason, lineno)}, malformed-line messages)."""
    allowed: dict[str, tuple[str, str, int]] = {}
    bad: list[str] = []
    if not path.is_file():
        return allowed, [f"allowlist missing: {path.name}"]
    for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "#" not in line:
            bad.append(f"line {lineno}: needs 'path:token  # owner-entry-id  reason': {line}")
            continue
        key, comment = (part.strip() for part in line.split("#", 1))
        if ":" not in key or key.split(":", 1)[1] == "":
            bad.append(f"line {lineno}: key must be 'path:token': {key}")
            continue
        fields = comment.split(None, 1)
        owner = fields[0] if fields else ""
        reason = fields[1].strip() if len(fields) > 1 else ""
        if not OWNER_RE.match(owner):
            bad.append(f"line {lineno}: owner must be an entry id (kebab-case): {key}")
            continue
        if len(reason) < MIN_REASON_CHARS:
            bad.append(f"line {lineno}: reason required after the owner id: {key}")
            continue
        if key in allowed:
            bad.append(f"line {lineno}: duplicate allowlist key: {key}")
            continue
        allowed[key] = (owner, reason, lineno)
    return allowed, bad


def run_check(repo: Path, emit=print) -> int:
    """Run the full guard over repo, reporting each line through emit. Return 0 clean, 1 violations."""
    hits, files = scan(repo)
    allow_path = repo / "tests" / "lint" / "placeholder_allowlist.txt"
    allowed, bad_lines = load_allowlist(allow_path)

    failures = 0
    allowlisted_hits = 0
    hit_keys: set[str] = set()
    emit(f"scanned {files} source file(s) under {', '.join(SCAN_ROOTS)}")
    for rel, line, token in hits:
        key = f"{rel}:{token}"
        hit_keys.add(key)
        if key in allowed:
            owner, reason, _ = allowed[key]
            allowlisted_hits += 1
            emit(f"ALLOWED  {rel}:{line}:{token}  ({owner}: {reason})")
        else:
            emit(f"FAIL     {rel}:{line}:{token}: placeholder not in placeholder_allowlist.txt")
            failures += 1
    for key in sorted(set(allowed) - hit_keys):
        emit(f"FAIL     stale allowlist entry (line {allowed[key][2]}, no hit any more): {key}")
        failures += 1
    for msg in bad_lines:
        emit(f"FAIL     {msg}")
        failures += 1
    emit(f"placeholder_guard: {failures} failure(s), {len(hits)} hit(s), "
         f"{allowlisted_hits} allowlisted hit(s) over {len(allowed)} allowlist key(s)")
    return 1 if failures else 0


SELFTEST_ALLOW_HEADER = "# selftest allowlist\n"


def _selftest() -> int:
    """Build throwaway repos in a temp dir and check the guard's own verdicts on them."""
    cases = [
        ("new StubPredictor in src/ fails",
         {"src/model.cpp": "class StubPredictor {};\n"},
         SELFTEST_ALLOW_HEADER,
         1, ["FAIL     src/model.cpp:1:StubPredictor"]),
        ("same token under tests/ is ignored",
         {"src/clean.cpp": "int x = 0;\n", "tests/fixture.cpp": "class StubPredictor {};\n"},
         SELFTEST_ALLOW_HEADER,
         0, ["scanned 1 source file(s)", "placeholder_guard: 0 failure(s), 0 hit(s)"]),
        ("allowlisted path:token passes",
         {"src/model.cpp": "class StubPredictor {};\n"},
         SELFTEST_ALLOW_HEADER
         + "src/model.cpp:StubPredictor  # placeholder-elimination-guard  selftest fixture (allowlist pass case)\n",
         0, ["ALLOWED  src/model.cpp:1:StubPredictor"]),
        ("stale allowlist line fails",
         {"src/clean.cpp": "int x = 0;\n"},
         SELFTEST_ALLOW_HEADER
         + "src/gone.cpp:StubPredictor  # placeholder-elimination-guard  selftest stale entry (no hit)\n",
         1, ["FAIL     stale allowlist entry (line 2, no hit any more): src/gone.cpp:StubPredictor"]),
        ("malformed allowlist line fails",
         {"src/clean.cpp": "int x = 0;\n"},
         SELFTEST_ALLOW_HEADER + "src/clean.cpp:StubPredictor\n",
         1, ["FAIL     line 2: needs 'path:token  # owner-entry-id  reason'"]),
    ]

    all_ok = True
    for name, files, allow_text, want_rc, want_lines in cases:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            for rel, text in files.items():
                target = repo / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text, encoding="utf-8")
            allow = repo / "tests" / "lint" / "placeholder_allowlist.txt"
            allow.parent.mkdir(parents=True, exist_ok=True)
            allow.write_text(allow_text, encoding="utf-8")

            captured: list[str] = []
            rc = run_check(repo, emit=captured.append)

        problems = []
        if rc != want_rc:
            problems.append(f"exit {rc}, expected {want_rc}")
        for needle in want_lines:
            if not any(needle in line for line in captured):
                problems.append(f"missing output: {needle!r}")
        if problems:
            all_ok = False
            print(f"FAIL  {name}: " + "; ".join(problems))
        else:
            print(f"PASS  {name}")
    return 0 if all_ok else 1


def main() -> int:
    args = sys.argv[1:]
    if args and args[0] == "--selftest":
        return _selftest()
    repo = Path(args[0] if args else Path(__file__).resolve().parents[2]).resolve()
    return run_check(repo)


if __name__ == "__main__":
    raise SystemExit(main())
