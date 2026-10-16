"""
Keep/omit store (plan Stage 1 Item 3 / Stage 2 Item 5): tools/viewer/decisions.json,
written atomically (temp file + os.replace) under a lock, keys sorted, 2-space
indent. A decision is tied to the fingerprint of the run reviewed; "stale" is
computed (fingerprint now != stored), never stored. Unknown keys are kept as
orphaned, never deleted.
"""
from __future__ import annotations

import csv
import datetime as _dt
import io
import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Dict, Iterable, Optional

SCHEMA = "nosp.viewer.decisions"
VERSION = 1


class DecisionsError(RuntimeError):
    """decisions.json exists but cannot be read; it is never overwritten."""


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()
        self._data: Dict[str, dict] = {}
        self.load()

    def load(self) -> None:
        if not self.path.is_file():
            self._data = {}
            return
        try:
            doc = json.loads(self.path.read_text(encoding="utf-8"))
        except ValueError as exc:
            raise DecisionsError(f"{self.path} is not valid JSON ({exc}); fix or move it -- it is never overwritten")
        if doc.get("schema") != SCHEMA:
            raise DecisionsError(f"{self.path}: unexpected schema {doc.get('schema')!r}")
        self._data = dict(doc.get("decisions") or {})

    def get(self, key: str) -> Optional[dict]:
        return self._data.get(key)

    def all(self) -> Dict[str, dict]:
        return dict(self._data)

    def _write(self) -> None:
        doc = {"schema": SCHEMA, "version": VERSION, "decisions": self._data}
        text = json.dumps(doc, indent=2, sort_keys=True) + "\n"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".decisions.", suffix=".tmp", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def set(self, key: str, decision: str, note: str, fingerprint: Optional[str], status_seen: str) -> dict:
        if decision not in ("keep", "omit"):
            raise ValueError(f"decision must be keep or omit, not {decision!r}")
        rec = {"decision": decision, "note": note or "", "fingerprint": fingerprint, "status_seen": status_seen,
               "reviewed_utc": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")}
        with self._lock:
            self._data[key] = rec
            self._write()
        return rec

    def clear(self, key: str) -> None:
        with self._lock:
            if key in self._data:
                del self._data[key]
                self._write()

    @staticmethod
    def stale(rec: Optional[dict], fingerprint_now: Optional[str]) -> bool:
        return rec is not None and rec.get("fingerprint") != fingerprint_now

    def export(self, fmt: str, items: Iterable[dict]) -> str:
        """items: [{key, title, stale}] for the known keys; orphaned keys follow."""
        rows = []
        known = set()
        for it in items:
            rec = self._data.get(it["key"])
            if rec is None:
                continue
            known.add(it["key"])
            rows.append([it["key"], it.get("title", ""), rec["decision"], "yes" if it.get("stale") else "no",
                         rec.get("status_seen", ""), rec.get("note", ""), rec.get("reviewed_utc", "")])
        for key, rec in sorted(self._data.items()):
            if key not in known:
                rows.append([key, "(orphaned)", rec["decision"], "orphaned", rec.get("status_seen", ""),
                             rec.get("note", ""), rec.get("reviewed_utc", "")])
        head = ["key", "title", "decision", "stale", "status_seen", "note", "reviewed_utc"]
        if fmt == "csv":
            buf = io.StringIO()
            w = csv.writer(buf, lineterminator="\n")
            w.writerow(head)
            w.writerows(rows)
            return buf.getvalue()
        esc = lambda s: str(s).replace("|", "\\|")  # noqa: E731
        lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
        lines += ["| " + " | ".join(esc(c) for c in r) + " |" for r in rows]
        return "\n".join(lines) + "\n"
