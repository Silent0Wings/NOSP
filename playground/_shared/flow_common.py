"""
Shared helpers for playground flows: repo paths, logged subprocess runs, and
the dataset-generation step every flow starts with.

A flow's scripts/run_flow.py imports this via:

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_shared"))
    import flow_common as fc
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path
from typing import List, Optional, Sequence

PLAYGROUND = Path(__file__).resolve().parents[1]
REPO = PLAYGROUND.parent
BIN = REPO / "build" / "bin"
TRAINING = REPO / "tools" / "training"
PY = Path(sys.executable)

if str(TRAINING) not in sys.path:
    sys.path.insert(0, str(TRAINING))


class StepFailed(RuntimeError):
    pass


def banner(text: str) -> None:
    print(f"\n==== {text} ====", flush=True)


def run(cmd: Sequence[str], *, cwd: Optional[Path] = None, log: Optional[Path] = None,
        ok_codes: Sequence[int] = (0,)) -> subprocess.CompletedProcess:
    """Run a command, echo it, tee its combined output to `log`, and raise
    StepFailed unless its exit code is in `ok_codes`."""
    cmd = [str(c) for c in cmd]
    print("$ " + " ".join(f'"{c}"' if " " in c else c for c in cmd), flush=True)
    t0 = time.time()
    proc = subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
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


def ensure_dataset(out: Path, *, views: int, radius_scales: Optional[str], rays: int,
                   seed: int, existing: Optional[Path] = None, log_dir: Path) -> Path:
    """Return a dataset path: `existing` if given, else `out`, generating it with
    nosp_datagen unless a complete one (dataset + provenance) is already there."""
    if existing is not None:
        existing = existing.resolve()
        if not existing.is_file():
            raise StepFailed(f"--dataset not found: {existing}")
        print(f"using existing dataset: {existing}")
        return existing
    prov = Path(str(out) + ".provenance.json")
    if out.is_file() and prov.is_file() and '"complete": true' in prov.read_text(encoding="utf-8"):
        print(f"dataset already generated, reusing: {out}")
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd: List[str] = [str(BIN / "nosp_datagen.exe"), "--out", str(out), "--views", str(views),
                      "--rays", str(rays), "--seed", str(seed)]
    if radius_scales:
        cmd += ["--radius-scales", radius_scales]
    run(cmd, log=log_dir / "datagen.log")
    return out
