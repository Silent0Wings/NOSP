"""
GPU thermal guard for the shared run path (owner decision 61 item 5, backlog thermal-pause-resume).

Python 3, STDLIB ONLY (run_measured.py imports it too).

    read_gpu()            one nvidia-smi reading: temperature, throttle reasons, SM clock (None without nvidia-smi)
    parse_query(text)     the parser of that reading (pure)
    Guard                 pause when the GPU is at or above the limit (or shows thermal slowdown), wait until it is below
                          the resume temperature, log the pause; the reader, the sleep and the clock are injectable
    enabled(), guard(), between(where)
                          the process-wide guard, configured from the environment (off unless NOSP_THERMAL_GUARD=1)
    read_log(path), sample_paused(sample_utc, pauses)
                          the pause log as records, and whether a load sample fell inside a pause
    DoneList              a per-item done list in a stage folder, so a resumed stage skips finished meshes

Environment (run_measured.py --thermal-guard sets these for the child; a flow may also set them itself):
    NOSP_THERMAL_GUARD=1        turn the guard on (default off: no nvidia-smi call, nothing changes)
    NOSP_THERMAL_LIMIT_C        pause at or above this GPU temperature (default 78, below the thermal-slowdown point)
    NOSP_THERMAL_RESUME_C       resume below this temperature (default 47)
    NOSP_THERMAL_POLL_S         seconds between readings while paused (default 60)
    NOSP_THERMAL_MAX_WAIT_S     give up waiting after this long and continue, recorded as timed out (default 14400)
    NOSP_THERMAL_LOG            JSON-lines pause log (run_measured.py reads it into the hardware record)

A pause only ever happens between stages or between meshes (where the caller calls between()), never inside a timed
block, so paused time is never timed. Throttle-reason bits are NVML's: 0x20 SW thermal slowdown, 0x40 HW thermal
slowdown (thermal), 0x4 SW power cap, 0x8 HW slowdown, 0x80 HW power brake.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional

DEFAULT_LIMIT_C = 78.0
DEFAULT_RESUME_C = 47.0
DEFAULT_POLL_S = 60.0
DEFAULT_MAX_WAIT_S = 4 * 3600.0

# The fields the owner asked for; older drivers name the reasons clocks_throttle_reasons, newer ones also
# clocks_event_reasons. The second list is tried when the first is refused.
QUERY_FIELDS = ("temperature.gpu", "clocks_throttle_reasons.active", "clocks.sm")
FALLBACK_FIELDS = ("temperature.gpu", "clocks_event_reasons.active", "clocks.sm")

THERMAL_BITS = {0x20: "SW thermal slowdown", 0x40: "HW thermal slowdown"}
OTHER_BITS = {0x4: "SW power cap", 0x8: "HW slowdown", 0x80: "HW power brake"}
THERMAL_MASK = 0x20 | 0x40

ENV_GUARD = "NOSP_THERMAL_GUARD"
ENV_LIMIT = "NOSP_THERMAL_LIMIT_C"
ENV_RESUME = "NOSP_THERMAL_RESUME_C"
ENV_POLL = "NOSP_THERMAL_POLL_S"
ENV_MAX_WAIT = "NOSP_THERMAL_MAX_WAIT_S"
ENV_LOG = "NOSP_THERMAL_LOG"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _utc_of(seconds: float) -> str:
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat(timespec="seconds")


def _number(text: str) -> Optional[float]:
    t = text.strip().split()[0] if text.strip() else ""
    try:
        return float(t)
    except ValueError:
        return None


def parse_query(text: str) -> Optional[Dict[str, Any]]:
    """One `temperature.gpu, reasons, clocks.sm` CSV line (first GPU) as a dict, or None when it does not parse.
    Units may be present ("1800 MHz") or not (--format=csv,noheader,nounits); "[N/A]" reads as None."""
    lines = [ln for ln in (text or "").splitlines() if ln.strip()]
    if not lines:
        return None
    parts = [p.strip() for p in lines[0].split(",")]
    if len(parts) < 3:
        return None
    temp = _number(parts[0])
    try:
        bits: Optional[int] = int(parts[1], 16)
    except ValueError:
        bits = None
    sm = _number(parts[2])
    if temp is None and bits is None and sm is None:
        return None
    thermal = [] if bits is None else [v for k, v in THERMAL_BITS.items() if bits & k]
    other = [] if bits is None else [v for k, v in OTHER_BITS.items() if bits & k]
    return {"temp_c": temp, "reasons": parts[1], "reason_bits": bits, "sm_mhz": sm,
            "thermal_slowdown": bool(thermal), "thermal_reasons": thermal, "other_reasons": other}


def read_gpu(run: Callable[..., Any] = subprocess.run,
             which: Callable[[str], Optional[str]] = shutil.which) -> Optional[Dict[str, Any]]:
    """One nvidia-smi reading of the first GPU, or None (no nvidia-smi, it failed, or nothing parsed). Never raises."""
    exe = which("nvidia-smi")
    if not exe:
        return None
    for fields in (QUERY_FIELDS, FALLBACK_FIELDS):
        try:
            out = run([exe, "--query-gpu=" + ",".join(fields), "--format=csv,noheader,nounits"],
                      capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.SubprocessError):
            return None
        if getattr(out, "returncode", 1) == 0 and (getattr(out, "stdout", "") or "").strip():
            parsed = parse_query(out.stdout)
            if parsed is not None:
                parsed["utc"] = utc_now()
                parsed["fields"] = ",".join(fields)
                return parsed
    return None


class Guard:
    """Pause when hot, resume when cool. `check(where)` reads the GPU once; at or above `limit_c`, or under thermal
    slowdown, it pauses: logs a pause_start line, sleeps `poll_s` between readings until a reading is below `resume_c`
    (or `max_wait_s` passed: recorded as timed out), logs a pause_end line and returns the pause record. Otherwise it
    returns None. A failed reading never pauses (nothing is known); while paused, a failed reading keeps waiting."""

    def __init__(self, limit_c: float = DEFAULT_LIMIT_C, resume_c: float = DEFAULT_RESUME_C,
                 poll_s: float = DEFAULT_POLL_S, max_wait_s: float = DEFAULT_MAX_WAIT_S,
                 log_path: Optional[Path] = None, read: Optional[Callable[[], Optional[Dict[str, Any]]]] = None,
                 sleep: Callable[[float], None] = time.sleep, now: Callable[[], float] = time.time,
                 echo: Optional[Callable[[str], None]] = print):
        if not resume_c < limit_c:
            raise ValueError(f"resume temperature {resume_c} must be below the limit {limit_c}")
        if poll_s <= 0 or max_wait_s <= 0:
            raise ValueError("poll_s and max_wait_s must be positive")
        self.limit_c, self.resume_c = float(limit_c), float(resume_c)
        self.poll_s, self.max_wait_s = float(poll_s), float(max_wait_s)
        self.log_path = Path(log_path) if log_path else None
        self.read = read or read_gpu
        self.sleep, self.now, self.echo = sleep, now, echo
        self.pauses: List[Dict[str, Any]] = []
        self.paused_s = 0.0
        self.checks = 0
        self.last: Optional[Dict[str, Any]] = None

    def _log(self, line: Dict[str, Any]) -> None:
        if self.log_path is None:
            return
        try:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(line) + "\n")
        except OSError:
            pass  # a log that cannot be written must not stop the run

    def _say(self, text: str) -> None:
        if self.echo is not None:
            self.echo(f"[thermal] {text}")

    def hot(self, reading: Optional[Mapping[str, Any]]) -> bool:
        if not reading:
            return False
        temp = reading.get("temp_c")
        return bool(reading.get("thermal_slowdown")) or (temp is not None and float(temp) >= self.limit_c)

    def check(self, where: str) -> Optional[Dict[str, Any]]:
        reading = self.read()
        self.checks += 1
        self.last = reading
        if not self.hot(reading):
            return None
        assert reading is not None
        t0 = self.now()
        pid = f"{os.getpid()}-{len(self.pauses) + 1}-{int(t0)}"
        rec: Dict[str, Any] = {"id": pid, "where": where, "start_utc": _utc_of(t0), "limit_c": self.limit_c,
                               "resume_c": self.resume_c, "temp_start_c": reading.get("temp_c"),
                               "reasons_start": reading.get("reasons"), "sm_mhz_start": reading.get("sm_mhz"),
                               "thermal_slowdown_start": bool(reading.get("thermal_slowdown"))}
        self._log({"event": "pause_start", **rec})
        self._say(f"{where}: GPU {reading.get('temp_c')} C (reasons {reading.get('reasons')}), limit {self.limit_c:g} C; "
                  f"paused until below {self.resume_c:g} C")
        current, timed_out, readings = reading, False, 0
        while True:
            self.sleep(self.poll_s)
            r = self.read()
            readings += 1
            if r is not None and r.get("temp_c") is not None:
                current = r
                if float(r["temp_c"]) < self.resume_c and not r.get("thermal_slowdown"):
                    break
            if self.now() - t0 >= self.max_wait_s:
                timed_out = True
                break
        t1 = self.now()
        rec.update(end_utc=_utc_of(t1), seconds=round(t1 - t0, 1), temp_end_c=current.get("temp_c"),
                   reasons_end=current.get("reasons"), sm_mhz_end=current.get("sm_mhz"), readings=readings,
                   timed_out=timed_out)
        self._log({"event": "pause_end", **rec})
        self.pauses.append(rec)
        self.paused_s += t1 - t0
        self._say(f"{where}: resumed after {t1 - t0:.0f} s at {current.get('temp_c')} C"
                  + (" (max wait reached, continuing)" if timed_out else ""))
        return rec

    def describe(self) -> Dict[str, Any]:
        return {"limit_c": self.limit_c, "resume_c": self.resume_c, "poll_s": self.poll_s,
                "max_wait_s": self.max_wait_s, "checks": self.checks, "paused_s": round(self.paused_s, 1),
                "pauses": list(self.pauses)}


# -- the process-wide guard ------------------------------------------------------------------------------------------

def enabled(environ: Mapping[str, str] = os.environ) -> bool:
    return str(environ.get(ENV_GUARD, "")).strip().lower() in ("1", "true", "yes", "on")


def _float_env(environ: Mapping[str, str], key: str, default: float) -> float:
    text = str(environ.get(key, "")).strip()
    if not text:
        return default
    try:
        return float(text)
    except ValueError:
        raise ValueError(f"{key}={text!r} is not a number")


def from_env(environ: Mapping[str, str] = os.environ, default_log: Optional[Path] = None,
             **kw: Any) -> Optional[Guard]:
    """The guard the environment asks for, or None when NOSP_THERMAL_GUARD is not set."""
    if not enabled(environ):
        return None
    log = environ.get(ENV_LOG) or default_log
    return Guard(limit_c=_float_env(environ, ENV_LIMIT, DEFAULT_LIMIT_C),
                 resume_c=_float_env(environ, ENV_RESUME, DEFAULT_RESUME_C),
                 poll_s=_float_env(environ, ENV_POLL, DEFAULT_POLL_S),
                 max_wait_s=_float_env(environ, ENV_MAX_WAIT, DEFAULT_MAX_WAIT_S),
                 log_path=Path(log) if log else None, **kw)


_GUARD: Optional[Guard] = None
_RESOLVED = False


def guard(default_log: Optional[Path] = None) -> Optional[Guard]:
    """The process-wide guard (built once from the environment), or None when it is off."""
    global _GUARD, _RESOLVED
    if not _RESOLVED:
        _GUARD = from_env(default_log=default_log)
        _RESOLVED = True
    elif _GUARD is not None and _GUARD.log_path is None and default_log is not None:
        _GUARD.log_path = Path(default_log)
    return _GUARD


def set_guard(g: Optional[Guard]) -> None:
    """Install a guard (tests, or a flow that builds its own). None turns the guard off."""
    global _GUARD, _RESOLVED
    _GUARD, _RESOLVED = g, True


def reset() -> None:
    """Forget the process-wide guard; the next guard() call reads the environment again."""
    global _GUARD, _RESOLVED
    _GUARD, _RESOLVED = None, False


def between(where: str, default_log: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    """The call a flow makes between stages or between meshes: a no-op (no nvidia-smi call) when the guard is off;
    otherwise one reading, and a pause when it is hot. Returns the pause record or None. Never call it inside a timed
    block."""
    g = guard(default_log)
    return g.check(where) if g is not None else None


# -- the pause log, read back by run_measured.py ---------------------------------------------------------------------

def read_log(path: Optional[Path]) -> List[Dict[str, Any]]:
    """The pauses of a JSON-lines log, one record per pause id (a pause_end line completes its pause_start). A pause
    with no end (the run was stopped while paused) keeps end_utc None. Unreadable lines are skipped."""
    if path is None or not Path(path).is_file():
        return []
    by_id: Dict[str, Dict[str, Any]] = {}
    order: List[str] = []
    for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if not isinstance(ev, dict) or "id" not in ev:
            continue
        pid = str(ev["id"])
        if pid not in by_id:
            by_id[pid] = {"end_utc": None}
            order.append(pid)
        by_id[pid].update({k: v for k, v in ev.items() if k != "event"})
    return [by_id[p] for p in order]


def _parse_utc(text: Any) -> Optional[float]:
    if not text:
        return None
    t = str(text).strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(t)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def sample_paused(sample_utc: Any, pauses: Iterable[Mapping[str, Any]], window_s: float = 5.0,
                  default_end: Optional[float] = None) -> bool:
    """True when a load sample stamped `sample_utc` (its window ends then and lasts about 2 s) overlaps a pause, with
    `window_s` of slack before the stamp and 1 s after (the stamps are whole seconds). A pause with no end runs until
    `default_end` (default: forever)."""
    t = _parse_utc(sample_utc)
    if t is None:
        return False
    lo, hi = t - float(window_s), t + 1.0
    for p in pauses:
        s = _parse_utc(p.get("start_utc"))
        if s is None:
            continue
        e = _parse_utc(p.get("end_utc"))
        if e is None:
            e = default_end if default_end is not None else float("inf")
        if s <= hi and e >= lo:
            return True
    return False


# -- per-item done list inside a stage folder ------------------------------------------------------------------------

class DoneList:
    """`<stage_dir>/done_meshes.json`: the items (meshes) a stage finished, each with its outputs and the binaries that
    made them, under the run's fingerprint. A list from another fingerprint is ignored, and an item whose binaries
    changed since (`stale(binaries)` non-empty) is dropped, so a resumed stage only skips work the same code and the
    same build did. The pipeline clears the file when a stage is re-run on purpose (--from, --force, --only) or when
    the thermal guard is off."""

    FILE = "done_meshes.json"

    def __init__(self, stage_dir: Path, fingerprint: str,
                 stale: Optional[Callable[[Any], List[str]]] = None):
        self.path = Path(stage_dir) / self.FILE
        self.fingerprint = str(fingerprint)
        self.items: Dict[str, Dict[str, Any]] = {}
        self.dropped: List[str] = []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.is_file() else {}
        except (OSError, ValueError):
            data = {}
        if isinstance(data, dict) and data.get("fingerprint") == self.fingerprint:
            for key, entry in (data.get("items") or {}).items():
                if stale is not None and stale(entry.get("binaries") or []):
                    self.dropped.append(key)
                    continue
                self.items[key] = entry

    def get(self, key: str) -> Optional[Dict[str, Any]]:
        e = self.items.get(str(key))
        return None if e is None else e.get("outputs")

    def binaries(self, key: str) -> List[Dict[str, str]]:
        e = self.items.get(str(key)) or {}
        return list(e.get("binaries") or [])

    def mark(self, key: str, outputs: Any, binaries: Iterable[Mapping[str, str]] = ()) -> None:
        self.items[str(key)] = {"outputs": outputs, "binaries": [dict(b) for b in binaries], "finished_utc": utc_now()}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps({"fingerprint": self.fingerprint, "items": self.items}, indent=1, default=str),
                       encoding="utf-8")
        os.replace(tmp, self.path)

    @classmethod
    def clear(cls, stage_dir: Path) -> None:
        (Path(stage_dir) / cls.FILE).unlink(missing_ok=True)
