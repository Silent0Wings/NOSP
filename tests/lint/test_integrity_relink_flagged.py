"""
integrity-relink-not-flagged-observation, reproduce step (2026-10-28).

    python tests/lint/test_integrity_relink_flagged.py [repo_root]

Self-contained: copies the tiny well-formed fixture idea (tests/lint/fixtures/integrity/good)
into a temp dir, writes a fake full verdict whose provenance records a fake binary
(path + sha256), and drives playground/_shared/integrity.py's
`check_verdict_is_legitimate` with `integrity.OUTPUT` pointed at the temp tree (the same
hook the integrity self-test uses; nothing in playground/_shared is edited).

Expectations (the documented behaviour of the check):
  * recorded binary unchanged                  -> OK
  * binary rewritten with different bytes      -> BROKEN "was rebuilt after the run"
  * binary deleted                             -> BROKEN "is gone"
  * only the mtime touched, bytes identical    -> still OK (detection is by sha256, not mtime)
  * `flow_common.stale_binaries` agrees on the same ledger entry.
A verdict that records NO binaries cannot be flagged at all (the diagnosed gap 1/2 of the
backlog entry): asserted last as a documented limitation, so a future fix flips it visibly.
Exit 0 = all pass, 1 = any failure.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

# Under pytest, sys.argv is pytest's own command line, so only a script run reads it.
_POSITIONAL = [a for a in sys.argv[1:] if not a.startswith("--")] if __name__ == "__main__" else []
REPO = Path(_POSITIONAL[0]).resolve() if _POSITIONAL else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "playground" / "_shared"))

import integrity  # noqa: E402
from pipeline import code_hashes  # noqa: E402

FIX_GOOD = Path(__file__).resolve().parent / "fixtures" / "integrity" / "good"
FAILURES: list[str] = []


def expect(cond: bool, what: str) -> None:
    print(("  ok   " if cond else "  FAIL ") + what)
    if not cond:
        FAILURES.append(what)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_verdict(out_root: Path, idea: Path, binaries: list[dict]) -> None:
    now = code_hashes(idea)
    combined = hashlib.sha256((now["flow_sha256"] + now["shared_sha256"]).encode()).hexdigest()
    spec = integrity.describe_gate(FIX_GOOD)["gate_spec"]  # same scripts, so same spec
    target = out_root / idea.name / "full"
    target.mkdir(parents=True, exist_ok=True)
    (target / "verdict.json").write_text(json.dumps({
        "idea": idea.name, "verdict": "PASS", "exit_code": 0, "gate": "fixture",
        "passed": 6, "total": 6, "key_metrics": {}, "mode": "full",
        "finished_utc": "2026-10-28T00:00:00+00:00",
        "provenance": {
            **now, "git_commit": None, "git_dirty": None, "binaries": binaries,
            "stages": [{"name": "eval", "status": "ran", "code_sha256": combined, "finished_utc": None}],
            "gate_spec": spec, "units": {"views": 1000, "seeds": 3}, "predictions": []},
    }), encoding="utf-8")


def legit(idea: Path):
    return integrity.check_verdict_is_legitimate(idea)


def main() -> int:
    saved = integrity.OUTPUT
    with tempfile.TemporaryDirectory(prefix="nosp_relink_") as tmp:
        root = Path(tmp)
        idea = root / "idea" / "99_relink_fixture"
        shutil.copytree(FIX_GOOD / "scripts", idea / "scripts")
        exe = root / "fake_tool.exe"          # absolute path: REPO / abs == abs
        exe.write_bytes(b"MZ-fake-binary-v1")
        entry = {"path": str(exe), "sha256": sha(exe), "stage": "eval"}
        out = root / "out"
        integrity.OUTPUT = out
        try:
            print("relink detection (temp tree):")
            write_verdict(out, idea, [entry])
            r = legit(idea)
            expect(r.status == "OK", f"unchanged binary -> OK  [got {r.text()}]")
            expect(integrity.fc.stale_binaries([entry]) == [], "stale_binaries: unchanged -> []")

            st = exe.stat()
            os.utime(exe, (st.st_atime, st.st_mtime + 3600))
            r = legit(idea)
            expect(r.status == "OK", f"mtime-only change (same bytes) -> OK (sha-based)  [got {r.text()}]")

            exe.write_bytes(b"MZ-fake-binary-v2-relinked")
            r = legit(idea)
            expect(r.status == "BROKEN" and "rebuilt after the run" in r.reason,
                   f"relinked binary (new sha256) -> BROKEN  [got {r.text()}]")
            expect(integrity.fc.stale_binaries([entry]) == [str(exe)],
                   "stale_binaries: relinked -> lists it")

            exe.unlink()
            r = legit(idea)
            expect(r.status == "BROKEN" and "is gone" in r.reason,
                   f"deleted binary -> BROKEN  [got {r.text()}]")

            print("documented limitation (backlog gap 1/2):")
            write_verdict(out, idea, [])
            r = legit(idea)
            expect(r.status == "OK",
                   f"verdict that recorded NO binaries cannot be flagged (known gap)  [got {r.text()}]")
        finally:
            integrity.OUTPUT = saved
    print(f"test_integrity_relink_flagged: {len(FAILURES)} failure(s)")
    return 1 if FAILURES else 0


def test_relink_flagged() -> None:
    """pytest entry: the same run as the script with no arguments."""
    assert main() == 0


if __name__ == "__main__":
    raise SystemExit(main())
