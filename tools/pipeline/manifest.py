"""Pipeline manifest: sha256 helpers, stage records, atomic JSON write
(plan_pipeline_runner_orchestrator.md §4 stage 1).

The manifest is `<run dir>/pipeline_manifest.json`:

    {"version": 1, "created_utc": ..., "args": {...}, "exit_code": ..., "verdict": ...,
     "stages": {"<name>": StageRecord, ...}, "order": ["<name>", ...]}

A StageRecord holds the fully expanded command lines, start/end, exit codes,
the sha256 of every input artifact, every output artifact and every tool it
invoked, the resulting fingerprint, a status (ran | resumed | skipped | failed |
gate_fail) and a reason for anything that is not "ran".
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, Mapping, Optional

MANIFEST_NAME = "pipeline_manifest.json"
MANIFEST_VERSION = 1


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def sha256_files(paths: Iterable[Path]) -> Dict[str, str]:
    """{posix path: sha256} for every existing file (missing files map to "")."""
    out: Dict[str, str] = {}
    for p in paths:
        p = Path(p)
        out[p.as_posix()] = sha256_file(p) if p.is_file() else ""
    return out


def fingerprint(commands: Any, inputs: Mapping[str, str], tools: Mapping[str, str]) -> str:
    """Stage fingerprint: the expanded commands, input shas and tool shas."""
    blob = json.dumps({"commands": commands, "inputs": dict(sorted(inputs.items())),
                       "tools": dict(sorted(tools.items()))}, sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def atomic_write_json(path: Path, data: Any) -> None:
    """Write via a temp file in the same directory + os.replace, so a crash never
    leaves a partial file under `path` (and never leaves the temp as the manifest)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


class Manifest:
    def __init__(self, run_dir: Path, data: Optional[Dict[str, Any]] = None) -> None:
        self.run_dir = Path(run_dir)
        self.data: Dict[str, Any] = data or {"version": MANIFEST_VERSION, "created_utc": utc_now(),
                                             "stages": {}, "order": []}

    @property
    def path(self) -> Path:
        return self.run_dir / MANIFEST_NAME

    @classmethod
    def load(cls, run_dir: Path) -> "Manifest":
        p = Path(run_dir) / MANIFEST_NAME
        data = json.loads(p.read_text(encoding="utf-8"))
        if data.get("version") != MANIFEST_VERSION:
            raise ValueError(f"{p}: manifest version {data.get('version')} != {MANIFEST_VERSION}")
        return cls(run_dir, data)

    def stage(self, name: str) -> Optional[Dict[str, Any]]:
        return self.data["stages"].get(name)

    def set_stage(self, name: str, record: Dict[str, Any]) -> None:
        self.data["stages"][name] = record
        if name not in self.data["order"]:
            self.data["order"].append(name)
        self.save()

    def save(self) -> None:
        atomic_write_json(self.path, self.data)
