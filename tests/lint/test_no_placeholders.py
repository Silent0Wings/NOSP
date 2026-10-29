"""
Placeholder-elimination ratchet (backlog `placeholder-elimination-guard`;
.ignore/implementation/plan_placeholder_elimination_guard.md).

    python tests/lint/test_no_placeholders.py <repo_root>
    python tests/lint/test_no_placeholders.py --selftest   (seeded-violation cases in a temp repo)

Three checks, one exit code:

1. Placeholder markers. Scans src/, include/, tools/ and scripts/ (skipping tests/,
   .venv, build dirs, external/) for placeholder markers and reports every hit as
   path:line:token:
     * identifiers      -- StubPredictor, SynthesizeData, GenerateSyntheticScene,
                           BuildSyntheticScene, LoadBunnyOrSyntheticScene, Dummy
     * dummy ONNX        -- dummy_onnx (case-insensitive)
     * phrases          -- not yet scaffolded, Synthetic Data Mode, placeholder,
                           TODO: real model (case-insensitive)
     * silent defaults  -- synthetic=args.synthetic or / synthetic or not dataset_path
     * private OBJ parser -- sscanf(..., "%f %f %f") outside src/render/MeshAsset.cpp
   Comments are scanned too (the plan wants them matched). Every hit must be covered
   by a line in tests/lint/placeholder_allowlist.txt:

       path:token  # owner-entry-id  reason

   The allowlist is matched on path and token, not line number, so edits do not
   break it.

2. ONNX provenance (`onnx-provenance-row`). Every assets/neural/**/*.onnx must carry
   the `nosp.checkpoint_sha256` and `nosp.dataset_sha256` metadata stamps (64 lower
   hex characters each). The stamps are read with a stdlib protobuf walk of
   ModelProto.metadata_props (field 14; StringStringEntryProto key = field 1,
   value = field 2), so the lint needs no onnx package. A file without both stamps
   must have a line in tests/lint/onnx_provenance_allowlist.txt whose reason names a
   deletion entry:

       assets/neural/x.onnx  # owner-entry-id  legacy ...; deletion entry: <entry>

3. Root-level Python (`root-script-retirement`). No *.py file may sit at the
   repository root unless it is named in ROOT_PY_ENTRY_POINTS below (documented
   entry points; none today).

Failures: an unlisted hit; an allowlist line whose hit is gone (stale); a malformed
line; a line without an owner entry id or a reason; a duplicate line; an unstamped
or malformed ONNX file without a legacy line; a root-level *.py not listed.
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
ALLOWLIST_PATH = "tests/lint/placeholder_allowlist.txt"
ONNX_ALLOWLIST_PATH = "tests/lint/onnx_provenance_allowlist.txt"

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

# ONNX provenance (onnx-provenance-row).
ONNX_ROOT = "assets/neural"
ONNX_STAMPS = ("nosp.checkpoint_sha256", "nosp.dataset_sha256")
SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")

# Root-level Python (root-script-retirement). Documented entry points only; none today.
ROOT_PY_ENTRY_POINTS: frozenset[str] = frozenset()


# ---------------------------------------------------------------------------
# Check 1: placeholder markers
# ---------------------------------------------------------------------------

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


def load_allowlist(path: Path, keyed_by_token: bool = True
                   ) -> tuple[dict[str, tuple[str, str, int]], list[str]]:
    """Return ({key: (owner, reason, lineno)}, malformed-line messages).

    keyed_by_token=True: key is 'path:token' (placeholder allowlist).
    keyed_by_token=False: key is an '.onnx' path and the reason must name a
    deletion entry (ONNX provenance allowlist).
    """
    allowed: dict[str, tuple[str, str, int]] = {}
    bad: list[str] = []
    if not path.is_file():
        return allowed, [f"allowlist missing: {path.as_posix()}"]
    for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "#" not in line:
            shape = "path:token  # owner-entry-id  reason" if keyed_by_token \
                else "path.onnx  # owner-entry-id  reason"
            bad.append(f"line {lineno}: needs '{shape}': {line}")
            continue
        key, comment = (part.strip() for part in line.split("#", 1))
        if keyed_by_token:
            if ":" not in key or key.split(":", 1)[1] == "":
                bad.append(f"line {lineno}: key must be 'path:token': {key}")
                continue
        elif not key.endswith(".onnx"):
            bad.append(f"line {lineno}: key must be an .onnx path: {key}")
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
        if not keyed_by_token and "deletion" not in reason.lower():
            bad.append(f"line {lineno}: reason must name a deletion entry: {key}")
            continue
        if key in allowed:
            bad.append(f"line {lineno}: duplicate allowlist key: {key}")
            continue
        allowed[key] = (owner, reason, lineno)
    return allowed, bad


def check_placeholders(repo: Path, emit) -> tuple[int, int]:
    """Return (failures, hits). Emits one line per hit and per problem."""
    hits, files = scan(repo)
    allowed, bad_lines = load_allowlist(repo / ALLOWLIST_PATH)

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
    return failures, len(hits)


# ---------------------------------------------------------------------------
# Check 2: ONNX provenance stamps
# ---------------------------------------------------------------------------

def _read_varint(buf: bytes, pos: int) -> tuple[int, int]:
    result = 0
    shift = 0
    while True:
        if pos >= len(buf):
            raise ValueError("truncated varint")
        byte = buf[pos]
        pos += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result, pos
        shift += 7
        if shift > 63:
            raise ValueError("varint too long")


def _iter_fields(buf: bytes):
    """Yield (field_number, wire_type, payload) for a protobuf message body.

    payload is bytes for length-delimited fields and None otherwise.
    """
    pos = 0
    while pos < len(buf):
        key, pos = _read_varint(buf, pos)
        field, wire = key >> 3, key & 0x7
        if wire == 0:
            _, pos = _read_varint(buf, pos)
            yield field, wire, None
        elif wire == 1:
            pos += 8
            yield field, wire, None
        elif wire == 2:
            length, pos = _read_varint(buf, pos)
            end = pos + length
            if end > len(buf):
                raise ValueError("truncated length-delimited field")
            yield field, wire, buf[pos:end]
            pos = end
        elif wire == 5:
            pos += 4
            yield field, wire, None
        else:
            raise ValueError(f"unsupported wire type {wire}")
        if pos > len(buf):
            raise ValueError("truncated fixed-width field")


def onnx_metadata_props(data: bytes) -> dict[str, str]:
    """ModelProto.metadata_props (field 14) as a dict. Raises ValueError on a non-protobuf body."""
    props: dict[str, str] = {}
    for field, wire, payload in _iter_fields(data):
        if field != 14 or wire != 2:
            continue
        key = None
        value = ""
        for f2, w2, p2 in _iter_fields(payload):
            if f2 == 1 and w2 == 2:
                key = p2.decode("utf-8")
            elif f2 == 2 and w2 == 2:
                value = p2.decode("utf-8")
        if key is not None:
            props[key] = value
    return props


def check_onnx_provenance(repo: Path, emit) -> tuple[int, int]:
    """Return (failures, files checked)."""
    root = repo / ONNX_ROOT
    files = sorted(root.rglob("*.onnx")) if root.is_dir() else []
    allowed, bad_lines = load_allowlist(repo / ONNX_ALLOWLIST_PATH, keyed_by_token=False)

    failures = 0
    stamped = 0
    legacy_hits: set[str] = set()
    for path in files:
        rel = path.relative_to(repo).as_posix()
        try:
            props = onnx_metadata_props(path.read_bytes())
        except (ValueError, UnicodeDecodeError) as exc:
            emit(f"FAIL     {rel}: not a parseable ONNX ModelProto ({exc})")
            failures += 1
            continue
        malformed = [k for k in ONNX_STAMPS if k in props and not SHA256_HEX_RE.match(props[k])]
        missing = [k for k in ONNX_STAMPS if not props.get(k)]
        if malformed:
            emit(f"FAIL     {rel}: malformed {malformed[0]} (want 64 lower hex characters)")
            failures += 1
            continue
        if not missing:
            if rel in allowed:
                emit(f"FAIL     {rel}: stamped now, remove its line from onnx_provenance_allowlist.txt")
                failures += 1
            else:
                stamped += 1
                emit(f"OK       {rel}: stamped")
            continue
        if rel in allowed:
            legacy_hits.add(rel)
            owner, reason, _ = allowed[rel]
            emit(f"ALLOWED  {rel}  ({owner}: {reason})")
        else:
            emit(f"FAIL     {rel}: missing {', '.join(missing)} and no legacy line in onnx_provenance_allowlist.txt")
            failures += 1
    for key in sorted(set(allowed) - legacy_hits):
        emit(f"FAIL     stale onnx allowlist entry (line {allowed[key][2]}, no unstamped file any more): {key}")
        failures += 1
    for msg in bad_lines:
        emit(f"FAIL     {msg}")
        failures += 1
    emit(f"onnx_provenance: {failures} failure(s), {len(files)} file(s) checked, "
         f"{stamped} stamped, {len(legacy_hits)} legacy allowlisted")
    return failures, len(files)


# ---------------------------------------------------------------------------
# Check 3: root-level Python
# ---------------------------------------------------------------------------

def check_root_python(repo: Path, emit) -> int:
    failures = 0
    for path in sorted(repo.iterdir()):
        if path.is_file() and path.suffix == ".py" and path.name not in ROOT_PY_ENTRY_POINTS:
            emit(f"FAIL     {path.name}: Python script at the repository root; move it under "
                 f"tools/ or scripts/, or name it in ROOT_PY_ENTRY_POINTS as a documented entry point")
            failures += 1
    emit(f"root_python: {failures} failure(s), {len(ROOT_PY_ENTRY_POINTS)} documented entry point(s)")
    return failures


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------

def run_check(repo: Path, emit=print) -> int:
    """Run all three checks over repo, reporting each line through emit. Return 0 clean, 1 violations."""
    placeholder_failures, _ = check_placeholders(repo, emit)
    onnx_failures, _ = check_onnx_provenance(repo, emit)
    root_failures = check_root_python(repo, emit)
    return 1 if (placeholder_failures or onnx_failures or root_failures) else 0


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------

SELFTEST_ALLOW_HEADER = "# selftest allowlist\n"
SELFTEST_ONNX_HEADER = "# selftest onnx allowlist\n"
SELFTEST_DELETION = "legacy file; deletion entry: retire-root-onnx-scripts"


def _varint(n: int) -> bytes:
    out = bytearray()
    while True:
        byte = n & 0x7F
        n >>= 7
        if n:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def _ld(field: int, payload: bytes) -> bytes:
    return _varint((field << 3) | 2) + _varint(len(payload)) + payload


def _build_onnx(props: dict[str, str]) -> bytes:
    """Minimal ModelProto bytes: ir_version = 8 plus metadata_props entries."""
    body = _varint(1 << 3) + _varint(8)
    for key, value in props.items():
        body += _ld(14, _ld(1, key.encode("utf-8")) + _ld(2, value.encode("utf-8")))
    return body


_GOOD_SHA = "a" * 64
_GOOD_STAMPS = {"nosp.checkpoint_sha256": _GOOD_SHA, "nosp.dataset_sha256": "b" * 64}


def _selftest() -> int:
    """Build throwaway repos in a temp dir and check the guard's own verdicts on them."""
    cases = [
        dict(name="new StubPredictor in src/ fails",
             files={"src/model.cpp": "class StubPredictor {};\n"},
             want_rc=1, want_lines=["FAIL     src/model.cpp:1:StubPredictor"]),
        dict(name="same token under tests/ is ignored",
             files={"src/clean.cpp": "int x = 0;\n", "tests/fixture.cpp": "class StubPredictor {};\n"},
             want_rc=0, want_lines=["scanned 1 source file(s)", "placeholder_guard: 0 failure(s), 0 hit(s)"]),
        dict(name="allowlisted path:token passes",
             files={"src/model.cpp": "class StubPredictor {};\n"},
             allow=SELFTEST_ALLOW_HEADER
             + "src/model.cpp:StubPredictor  # placeholder-elimination-guard  selftest fixture (allowlist pass case)\n",
             want_rc=0, want_lines=["ALLOWED  src/model.cpp:1:StubPredictor"]),
        dict(name="stale allowlist line fails",
             files={"src/clean.cpp": "int x = 0;\n"},
             allow=SELFTEST_ALLOW_HEADER
             + "src/gone.cpp:StubPredictor  # placeholder-elimination-guard  selftest stale entry (no hit)\n",
             want_rc=1, want_lines=["FAIL     stale allowlist entry (line 2, no hit any more): src/gone.cpp:StubPredictor"]),
        dict(name="malformed allowlist line fails",
             files={"src/clean.cpp": "int x = 0;\n"},
             allow=SELFTEST_ALLOW_HEADER + "src/clean.cpp:StubPredictor\n",
             want_rc=1, want_lines=["FAIL     line 2: needs 'path:token  # owner-entry-id  reason'"]),
        dict(name="root-level *.py fails",
             files={"test_onnx_validation.py": "print(1)\n", "src/clean.cpp": "int x = 0;\n"},
             want_rc=1, want_lines=["FAIL     test_onnx_validation.py: Python script at the repository root",
                                    "root_python: 1 failure(s)"]),
        dict(name="root-level *.py in tools/ is fine",
             files={"tools/tool.py": "print(1)\n", "src/clean.cpp": "int x = 0;\n"},
             want_rc=0, want_lines=["root_python: 0 failure(s)"]),
        dict(name="stamped ONNX passes",
             files={"assets/neural/ok.onnx": _build_onnx(_GOOD_STAMPS)},
             want_rc=0, want_lines=["OK       assets/neural/ok.onnx: stamped",
                                    "onnx_provenance: 0 failure(s), 1 file(s) checked, 1 stamped"]),
        dict(name="unstamped ONNX without a legacy line fails",
             files={"assets/neural/legacy.onnx": _build_onnx({})},
             want_rc=1, want_lines=["FAIL     assets/neural/legacy.onnx: missing nosp.checkpoint_sha256, "
                                    "nosp.dataset_sha256 and no legacy line"]),
        dict(name="unstamped ONNX with a deletion-pointing legacy line passes",
             files={"assets/neural/legacy.onnx": _build_onnx({})},
             onnx_allow=SELFTEST_ONNX_HEADER
             + f"assets/neural/legacy.onnx  # placeholder-elimination-guard  {SELFTEST_DELETION}\n",
             want_rc=0, want_lines=["ALLOWED  assets/neural/legacy.onnx",
                                    "onnx_provenance: 0 failure(s), 1 file(s) checked, 0 stamped, 1 legacy allowlisted"]),
        dict(name="legacy line without a deletion pointer fails",
             files={"assets/neural/legacy.onnx": _build_onnx({})},
             onnx_allow=SELFTEST_ONNX_HEADER
             + "assets/neural/legacy.onnx  # placeholder-elimination-guard  legacy file kept for now\n",
             want_rc=1, want_lines=["FAIL     line 2: reason must name a deletion entry: assets/neural/legacy.onnx"]),
        dict(name="stale ONNX legacy line fails",
             files={"src/clean.cpp": "int x = 0;\n"},
             onnx_allow=SELFTEST_ONNX_HEADER
             + f"assets/neural/gone.onnx  # placeholder-elimination-guard  {SELFTEST_DELETION}\n",
             want_rc=1, want_lines=["FAIL     stale onnx allowlist entry (line 2, no unstamped file any more): "
                                    "assets/neural/gone.onnx"]),
        dict(name="stamped ONNX with a legacy line fails",
             files={"assets/neural/ok.onnx": _build_onnx(_GOOD_STAMPS)},
             onnx_allow=SELFTEST_ONNX_HEADER
             + f"assets/neural/ok.onnx  # placeholder-elimination-guard  {SELFTEST_DELETION}\n",
             want_rc=1, want_lines=["FAIL     assets/neural/ok.onnx: stamped now, remove its line"]),
        dict(name="malformed checkpoint stamp fails",
             files={"assets/neural/bad.onnx": _build_onnx({"nosp.checkpoint_sha256": "XYZ",
                                                            "nosp.dataset_sha256": "b" * 64})},
             want_rc=1, want_lines=["FAIL     assets/neural/bad.onnx: malformed nosp.checkpoint_sha256"]),
        dict(name="non-protobuf .onnx fails",
             files={"assets/neural/junk.onnx": b"\xff\xff\xff"},
             want_rc=1, want_lines=["FAIL     assets/neural/junk.onnx: not a parseable ONNX ModelProto"]),
    ]

    all_ok = True
    for case in cases:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            for rel, content in case["files"].items():
                target = repo / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                if isinstance(content, bytes):
                    target.write_bytes(content)
                else:
                    target.write_text(content, encoding="utf-8")
            allow = repo / ALLOWLIST_PATH
            allow.parent.mkdir(parents=True, exist_ok=True)
            allow.write_text(case.get("allow", SELFTEST_ALLOW_HEADER), encoding="utf-8")
            onnx_allow = repo / ONNX_ALLOWLIST_PATH
            onnx_allow.write_text(case.get("onnx_allow", SELFTEST_ONNX_HEADER), encoding="utf-8")

            captured: list[str] = []
            rc = run_check(repo, emit=captured.append)

        problems = []
        if rc != case["want_rc"]:
            problems.append(f"exit {rc}, expected {case['want_rc']}")
        for needle in case["want_lines"]:
            if not any(needle in line for line in captured):
                problems.append(f"missing output: {needle!r}")
        if problems:
            all_ok = False
            print(f"FAIL  {case['name']}: " + "; ".join(problems))
        else:
            print(f"PASS  {case['name']}")
    return 0 if all_ok else 1


def main() -> int:
    args = sys.argv[1:]
    if args and args[0] == "--selftest":
        return _selftest()
    repo = Path(args[0] if args else Path(__file__).resolve().parents[2]).resolve()
    return run_check(repo)


if __name__ == "__main__":
    raise SystemExit(main())
