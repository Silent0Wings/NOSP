"""
Shared helpers for playground flows: repo paths, logged subprocess runs, and
the dataset-generation step every flow starts with.

A flow's scripts/run_flow.py imports this via:

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_shared"))
    import flow_common as fc
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Sequence

PLAYGROUND = Path(__file__).resolve().parents[1]
REPO = PLAYGROUND.parent
BIN = REPO / "build" / "bin"
TRAINING = REPO / "tools" / "training"
PY = Path(sys.executable)

if str(TRAINING) not in sys.path:
    sys.path.insert(0, str(TRAINING))


OUTPUT = PLAYGROUND / "_output"


def output_root(idea_dir: Path, mode: str) -> Path:
    """playground/_output/<idea folder name>/<mode>/ -- every file a flow writes
    lives here (mirrors the idea folder's name; never inside the code folder)."""
    return OUTPUT / Path(idea_dir).name / mode


class StepFailed(RuntimeError):
    pass


# Exit codes / verdicts -- PLAYGROUND_RULES.md section 2. Exit 0 means PASS only.
EXIT_PASS, EXIT_ERROR, EXIT_ENV, EXIT_INCOMPLETE, EXIT_FAIL = 0, 1, 2, 3, 4
# 7 = NO_DIFFERENCE (opt-in tie outcome, gate_spec.GateSpec.tie_outcome). Not 0 (not a PASS), not 4 (not a FAIL).
EXIT_NO_DIFFERENCE = 7
VERDICT_EXIT = {"PASS": EXIT_PASS, "FAIL": EXIT_FAIL, "INCOMPLETE": EXIT_INCOMPLETE,
                "NOT_IMPLEMENTED": EXIT_INCOMPLETE, "ERROR": EXIT_ERROR,
                "NO_DIFFERENCE": EXIT_NO_DIFFERENCE}


def write_verdict(idea_dir: Path, verdict: str, *, gate: str, passed: Optional[int] = None,
                  total: Optional[int] = None, key_metrics: Optional[Dict[str, float]] = None,
                  mode: Optional[str] = None, dataset: Optional[Path] = None,
                  report: Optional[str] = None, detail: str = "",
                  reports_dir: Optional[Path] = None,
                  provenance: Optional[Dict] = None) -> int:
    """Write <reports_dir>/verdict.json (default _output/<idea>/<mode or full>/)
    per PLAYGROUND_RULES.md section 3, and return the exit code run_all.bat must
    return for this verdict. `provenance` (code/binary hashes, ran vs resumed
    stages) is what check_integrity.bat verifies; a verdict without it cannot be
    shown to be legitimate."""
    if verdict not in VERDICT_EXIT:
        raise ValueError(f"unknown verdict {verdict!r}")
    code = VERDICT_EXIT[verdict]
    out = Path(reports_dir or output_root(idea_dir, mode or "full")) / "verdict.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "idea": Path(idea_dir).name, "verdict": verdict, "exit_code": code, "gate": gate,
        "passed": passed, "total": total, "key_metrics": key_metrics or {}, "mode": mode,
        "dataset": str(dataset) if dataset else None, "report": report, "detail": detail,
        "finished_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        **({"provenance": provenance} if provenance is not None else {}),
    }, indent=2), encoding="utf-8")
    print(f"\nVERDICT: {verdict} (exit {code}) -> {out}", flush=True)
    return code




def banner(text: str) -> None:
    print(f"\n==== {text} ====", flush=True)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# Binary ledger (plan_playground_integrity_check.md Stage 1 Item 2): every
# executable that run() launches from inside the repository is recorded with its
# sha256 and the stage that ran it, so verdict.json can prove which build of a
# C++ tool produced its numbers. The pipeline sets CURRENT_STAGE.
CURRENT_STAGE: Optional[str] = None
BINARY_LEDGER: List[Dict[str, str]] = []
_HASH_CACHE: Dict[str, str] = {}


def _record_binary(exe: str) -> None:
    path = Path(exe)
    if path.suffix.lower() != ".exe" or not path.is_file():
        return
    try:
        rel = path.resolve().relative_to(REPO).as_posix()
    except ValueError:
        return  # outside the repository (system tools) -- not evidence
    if "/.venv/" in f"/{rel}":
        return  # the Python interpreter is not a measurement tool
    key = str(path.resolve())
    if key not in _HASH_CACHE:
        _HASH_CACHE[key] = sha256_file(path)
    entry = {"path": rel, "sha256": _HASH_CACHE[key], "stage": CURRENT_STAGE or ""}
    if entry not in BINARY_LEDGER:
        BINARY_LEDGER.append(entry)


# The dataset generator. A run that reuses or is given a dataset launches no
# nosp_datagen, so the ledger gets a dataset entry instead (gap 1 of
# integrity-relink-not-flagged-observation): the dataset's sha256 and the generator
# sha256 recorded in its `<dataset>.datagen_sha256` stamp ("unknown" without one).
GENERATOR = BIN / "nosp_datagen.exe"
GENERATOR_REL = GENERATOR.relative_to(REPO).as_posix()


def _record_dataset(dataset: Path, source: str) -> None:
    """Ledger entry for a dataset this stage used: kind "dataset", its path (repo
    relative, or absolute outside the repo) and sha256, the generator recorded in
    its stamp, and how it was obtained (generated / cached / given). Hashed
    incrementally (sha256_file reads 1 MiB chunks)."""
    ds = Path(dataset).resolve()
    try:
        rel = ds.relative_to(REPO).as_posix()
    except ValueError:
        rel = ds.as_posix()
    stamp = Path(str(ds) + ".datagen_sha256")
    recorded = stamp.read_text(encoding="utf-8").strip() if stamp.is_file() else ""
    entry = {"kind": "dataset", "path": rel, "sha256": sha256_file(ds),
             "generator": GENERATOR_REL, "generator_sha256": recorded or "unknown",
             "source": source, "stage": CURRENT_STAGE or ""}
    if entry not in BINARY_LEDGER:
        BINARY_LEDGER.append(entry)


def run(cmd: Sequence[str], *, cwd: Optional[Path] = None, log: Optional[Path] = None,
        ok_codes: Sequence[int] = (0,)) -> subprocess.CompletedProcess:
    """Run a command, echo it, tee its combined output to `log`, and raise
    StepFailed unless its exit code is in `ok_codes`."""
    cmd = [str(c) for c in cmd]
    _record_binary(cmd[0])
    print("$ " + " ".join(f'"{c}"' if " " in c else c for c in cmd), flush=True)
    t0 = time.time()
    try:
        proc = subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True,
                              text=True, encoding="utf-8", errors="replace")
    except OSError as exc:
        # A binary that cannot be launched (missing, locked mid-relink, corrupt) is a
        # step failure with a verdict (rule 3), not a crash without one.
        raise StepFailed(f"cannot launch {cmd[0]}: {exc}") from exc
    out = (proc.stdout or "") + (proc.stderr or "")
    if log is not None:
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(out, encoding="utf-8")
    tail = "\n".join(out.strip().splitlines()[-15:])
    if tail:
        print(tail, flush=True)
    print(f"  -> exit {proc.returncode} ({time.time() - t0:.1f}s)", flush=True)
    if proc.returncode not in ok_codes:
        raise StepFailed(f"command failed with exit {proc.returncode}: {' '.join(cmd)}")
    return proc


def stale_binaries(entries: Optional[Sequence[Dict[str, str]]]) -> List[str]:
    """Recorded binaries (BINARY_LEDGER entries) that are gone or whose bytes changed.

    A stage output or cached dataset is only as current as the C++ build that made
    it; a rebuilt tool must never serve an older result (heuristic-cache-validity-audit,
    PLAYGROUND_RULES rule 9). Hashed fresh, never from _HASH_CACHE, because the
    binary may have been rebuilt since it was recorded.
    """
    stale = []
    for b in entries or []:
        if b.get("kind") == "dataset":
            if _dataset_stale(b):
                stale.append(b["path"])
            continue
        path = REPO / b["path"]
        if not path.is_file() or sha256_file(path) != b["sha256"]:
            stale.append(b["path"])
    return stale


def _dataset_stale(b: Dict[str, str]) -> bool:
    """A dataset entry is stale when the dataset file changed, or when its recorded
    generator is no longer the current nosp_datagen (an "unknown" generator cannot
    be compared, so it is not stale by that test)."""
    ds = REPO / b["path"]
    if not ds.is_file() or sha256_file(ds) != b["sha256"]:
        return True
    recorded = b.get("generator_sha256", "unknown")
    if recorded == "unknown":
        return False
    return not GENERATOR.is_file() or sha256_file(GENERATOR) != recorded


def ensure_dataset(out: Path, *, views: int, radius_scales: Optional[str], rays: int,
                   seed: int, existing: Optional[Path] = None, log_dir: Path,
                   families: Optional[str] = None, extra_args: Sequence[str] = ()) -> Path:
    """Return a dataset path: `existing` if given, else `out`, generating it with
    nosp_datagen unless a complete one (dataset + provenance) made by the CURRENT
    nosp_datagen build is already there. The generating binary's sha256 is kept
    in `<out>.datagen_sha256`; a cache entry without it, or from another build,
    is regenerated. `families` (e.g. "pca") is forwarded as --families and makes the
    PATH.nospfam sidecar part of what a complete cache entry needs."""
    if existing is not None:
        existing = existing.resolve()
        if not existing.is_file():
            raise StepFailed(f"--dataset not found: {existing}")
        print(f"using existing dataset: {existing}")
        _record_dataset(existing, "given")
        return existing
    exe = BIN / "nosp_datagen.exe"
    prov = Path(str(out) + ".provenance.json")
    stamp = Path(str(out) + ".datagen_sha256")
    fam = Path(str(out) + ".nospfam")
    complete = out.is_file() and prov.is_file() and '"complete": true' in prov.read_text(encoding="utf-8")
    if complete and (not families or fam.is_file()):
        current = sha256_file(exe) if exe.is_file() else None
        recorded = stamp.read_text(encoding="utf-8").strip() if stamp.is_file() else None
        if current is not None and recorded == current:
            print(f"dataset already generated by this nosp_datagen build, reusing: {out}")
            _record_dataset(out, "cached")
            return out
        why = "no generator hash recorded" if recorded is None else "nosp_datagen was rebuilt"
        print(f"dataset cache is stale ({why}), regenerating: {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd: List[str] = [str(exe), "--out", str(out), "--views", str(views),
                      "--rays", str(rays), "--seed", str(seed)]
    if radius_scales:
        cmd += ["--radius-scales", radius_scales]
    if families:
        cmd += ["--families", families]
    cmd += list(extra_args)
    run(cmd, log=log_dir / "datagen.log")
    stamp.write_text(sha256_file(exe) + "\n", encoding="utf-8")
    _record_dataset(out, "generated")
    return out
