#!/usr/bin/env python3
"""Two-lane run scheduler: keeps the waiting off the critical path.

  python tools/runq/lanes.py <queue file> [--plan] [--log PATH] [options]

Lane A, the measured window, one idea at a time and nothing else heavy beside it:
    cooldown (ends when the GPU is below --temp-limit C, read with nvidia-smi every --poll-s seconds, or after
    --cooldown-max-min minutes since the last lane-A run) -> quiet check (watch_quiet_gpu.ps1, up to 4 tries)
    -> playground\\run_measured.bat <idea> [--quick]; the child gets NOSP_WAIT_COOLDOWN_S / NOSP_WAIT_QUIET_S and
    never NOSP_ORT_THREADS (the recorded default stays). After a full run: record_verdict.py <idea> --dry-run.
Lane B, everything else, CPU only, run while lane A is idle or cooling (never inside a lane-A window; a lane-B
box that is running when the cooldown ends finishes before the quiet check starts):
    build    playground\\<idea>\\cpp\\build_tool.bat; skipped when every config's tool exists and its sha256
             equals the config's pinned tool_sha256
    pins     every configs/*.json checked with .ignore/context/tools/pin_config.py's rules (--fill-pins writes)
    tests    pytest on playground/<idea>/tests; skipped when the hash of scripts/, tests/ and configs/ equals
             the hash of the last passing pass (state file)
    untimed  run_flow.py --only <stage> at NOSP_ORT_THREADS=3 for the stages named with --untimed= (these must not
             use the GPU; stage names that look timed are refused)
Lane-B heat (owner request 2026-11-16): every lane-B box runs at BELOW_NORMAL priority (Windows; the processes it
starts inherit it); a build started while lane A is cooling gets CMAKE_BUILD_PARALLEL_LEVEL=--cooling-build-jobs
(default 2; cmake --build passes it to Ninja as -j); in the first --heavy-slot-min minutes after a lane-A run ends
(the GPU is hot anyway, so the cooldown cannot end yet) the heavy lane-B boxes (build, untimed) of any idea go
first. A build lane A is waiting on (after the cooldown) is never capped.
Optional stable-temperature start, OFF by default (the owner's rule, below --temp-limit 47 C, stays the default):
--stable-start also ends the cooldown when the GPU is below --stable-max-c (50 C) and its least-squares slope over
the last --stable-window-min (5) minutes is within +-0.1 C/min (--stable-slope); logged when it ends a cooldown.
A quick run is skipped when the idea's code hash (scripts, configs, cpp, run_all.bat, playground/_shared/*.py,
the configs' tool binaries) equals the one of its last quick run.

CPU guard (owner rule 2026-11-18: no CPU training and no CPU network inference, ever), before any box of any idea:
the scanner of tests/lint/test_no_cpu_network_work.py (loaded by path) blocks an idea with a CPU network hit that no
cpu_network_work exemption in its configs covers, so none of its boxes start (BLOCKED line per hit, at most 10). The
lint's baseline excuses nothing here. NOSP_ALLOW_CPU_TRAIN set (non-empty, not 0) refuses to start at all.
--allow-cpu-network IDEA lets one named idea through, logged as OWNER OVERRIDE. A missing scanner blocks every idea.
--plan reports the same blocks as WOULD BLOCK lines.

Measured-window guards (owner, 2026-11-18):
    state/TIMED_RUN.lock (timed_lock.py) exists for exactly the measured window (try / finally); the main session
    checks it with `timed_lock.py --check` before a commit, a worker launch or a file change.
    After each measured run the hardware record is read: INVALID logs `HARDWARE INVALID <idea> <mode>: <reason>`,
    writes state/flags/<idea>__<mode>.HARDWARE_INVALID, and the end-of-queue SUMMARY lists it. Nothing is re-run.
    After a full-run PASS, graduate_if_clean.py <idea> is checked and logged (`GRADUATE CHECK <idea>: clean` or
    `not clean: <reasons>`); --auto-graduate lets it apply a clean one. The default applies nothing.

Pictures (owner rule 2026-11-21, tools/runq/pictures.py): after the window of every quick and full run of a rendering
idea, an untimed pass takes pictures of its tool (window grab, else RenderDoc back buffer, else none with a reason) and
logs `PICTURES <idea> <mode>: N taken, unchecked` plus the PNG paths. The main session opens them and runs
`pictures.py confirm`; record_verdict.py and graduate_if_clean.py refuse until then. --no-pictures turns the pass off.

Run limits (PLAYGROUND_RULES sections 16 and 17): a full run is estimated at most --max-full-min (180) minutes and
the estimate is known before it starts, else it is refused (REFUSE, the idea is blocked, exit 1). The estimate is the
queue line's --estimate-min N and nothing else; the quick run's estimate file is logged as information only (ESTIMATE
FILE, and WARN estimate mismatch when more than a factor of 2 apart). While
the full run runs, at --overrun-factor (1.5) times its estimate it is stopped (taskkill /T /F of its own process tree,
OVERRUN line) and recorded as stopped-on-overrun (exit 124), never as FAIL. --no-run-limits turns all of this off.

Queue file: one idea per line, '#' starts a comment. Flags per line:
    --no-quick  --no-full  --quick-only  --no-build  --no-tests  --force-quick  --untimed=source,tool,tree
    --estimate-min N   the full run's estimate in minutes (written by the main session)
--plan prints what would run and what would be skipped, and runs nothing. This tool never runs git.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import math
import os
import contextlib
import shlex
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional, Tuple

import pictures as PIC
import timed_lock as TL

REPO = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
VENV_PY = REPO / "tools" / "training" / ".venv" / "Scripts" / "python.exe"
PIN_TOOL = REPO / ".ignore" / "context" / "tools" / "pin_config.py"
QUIET_TOOL = REPO / ".ignore" / "context" / "tools" / "watch_quiet_gpu.ps1"
GRADUATE_TOOL = HERE / "graduate_if_clean.py"
HW_FLAG_SUFFIX = "HARDWARE_INVALID"   # flag file: state/flags/<idea>__<mode>.HARDWARE_INVALID
HW_SLACK_S = 60.0                     # a record started this much before the window counts as this window's

# stage names that time something or draw on the GPU are never run in lane B
TIMED_WORDS = ("draw", "tim", "score", "summary", "render", "gpu", "bench", "pick")
# lane-B boxes that heat the machine: first in line right after a lane-A run ends (owner request 2026-11-16)
HEAVY_KINDS = ("build", "untimed")
BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
BUILD_JOBS_ENV = "CMAKE_BUILD_PARALLEL_LEVEL"
OK_QUICK_EXITS = (0, 3, 4)       # PASS / INCOMPLETE / FAIL: the wiring ran; 1 ERROR and 2 env missing do not count
SKIP_DIRS = {"__pycache__", ".pytest_cache", "build", "out"}
CPU_SCANNER = REPO / "tests" / "lint" / "test_no_cpu_network_work.py"
ALLOW_CPU_TRAIN_ENV = "NOSP_ALLOW_CPU_TRAIN"   # unit tests only; the queue refuses to start with it set
CPU_BLOCK_LINES = 10                          # BLOCKED lines per idea before a count
# run limits (PLAYGROUND_RULES sections 16 and 17)
MAX_FULL_MIN = 180.0                          # a full run is estimated at 3 hours at most
OVERRUN_FACTOR = 1.5                          # a full run is stopped at 150 % of its estimate
OVERRUN_EXIT = 124                            # exit of a run stopped on overrun (not 0, 1, 2, 3 or 4)
# where a quick run's estimate may say the full run's minutes: (path in estimate.json, unit, extra seconds paths).
# Checked in this order; the first key with a positive number wins. Shapes: the real estimate.json files of ideas
# 149 (no minutes: refused), 155 (seconds), 157, 159 (hours), 163, 165.
FULL_ESTIMATE_KEYS = (
    (("full_minutes_estimate",), "min", ()),
    (("full_minutes",), "min", ()),
    (("estimate", "hours_known"), "h", ()),
    (("estimate", "full_planned_timing_seconds"), "s", (("estimate", "full_planned_pool_seconds"),)),
    (("timing", "minutes"), "min", ()),
    (("projection_from_this_quick_run", "full_minutes_one_seed"), "min", ()),
    (("estimate_full_run_minutes",), "min", ()),
    (("full_run_minutes_estimate",), "min", ()),
)
UNIT_TO_MIN = {"min": 1.0, "h": 60.0, "s": 1.0 / 60.0}


# ----------------------------------------------------------------------------------------------------------------
# queue

@dataclass
class QueueItem:
    idea: str
    quick: bool = True
    full: bool = True
    build: bool = True
    tests: bool = True
    force_quick: bool = False
    untimed: List[str] = field(default_factory=list)
    estimate_min: Optional[float] = None     # --estimate-min N: the full run's estimate, wins over the quick file
    line: int = 0


def parse_queue(text: str) -> List[QueueItem]:
    items: List[QueueItem] = []
    seen = set()
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        toks = shlex.split(line.replace("\\", "/"), posix=True)
        idea = Path(toks[0].replace("\\", "/")).name
        if idea.startswith("-"):
            raise ValueError(f"queue line {n}: the idea folder comes first, got {toks[0]!r}")
        if idea in seen:
            raise ValueError(f"queue line {n}: {idea} is queued twice")
        seen.add(idea)
        it = QueueItem(idea, line=n)
        k = 1
        while k < len(toks):
            t = toks[k]
            if t == "--no-quick":
                it.quick = False
            elif t == "--no-full":
                it.full = False
            elif t == "--quick-only":
                it.full, it.quick = False, True
            elif t == "--no-build":
                it.build = False
            elif t == "--no-tests":
                it.tests = False
            elif t == "--force-quick":
                it.force_quick = True
            elif t.startswith("--estimate-min"):
                if "=" in t:
                    val = t.split("=", 1)[1]
                elif k + 1 < len(toks):
                    k += 1
                    val = toks[k]
                else:
                    raise ValueError(f"queue line {n}: --estimate-min needs minutes")
                try:
                    it.estimate_min = float(val)
                except ValueError:
                    raise ValueError(f"queue line {n}: --estimate-min needs a number, got {val!r}") from None
                if not (math.isfinite(it.estimate_min) and it.estimate_min > 0):
                    raise ValueError(f"queue line {n}: --estimate-min must be a positive number, got {val!r}")
            elif t.startswith("--untimed"):
                if "=" in t:
                    val = t.split("=", 1)[1]
                elif k + 1 < len(toks):
                    k += 1
                    val = toks[k]
                else:
                    raise ValueError(f"queue line {n}: --untimed needs a stage list")
                it.untimed = [s.strip() for s in val.split(",") if s.strip()]
                bad = [s for s in it.untimed if any(w in s.lower() for w in TIMED_WORDS)]
                if bad:
                    raise ValueError(f"queue line {n}: stage(s) {bad} look timed or GPU; lane B never runs them")
            else:
                raise ValueError(f"queue line {n}: unknown flag {t!r}")
            k += 1
        if not it.quick and not it.full and not it.untimed and not it.build and not it.tests:
            raise ValueError(f"queue line {n}: nothing to do for {idea}")
        items.append(it)
    return items


# ----------------------------------------------------------------------------------------------------------------
# run limits (pure functions; the tests use them directly)

def _dig(data: dict, path: Tuple[str, ...]):
    cur = data
    for k in path:
        if not isinstance(cur, dict) or k not in cur:
            return None
        cur = cur[k]
    return cur


def _positive(v) -> Optional[float]:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    f = float(v)
    return f if math.isfinite(f) and f > 0 else None


def estimate_minutes_from(data) -> Optional[Tuple[float, str]]:
    """(full-run minutes, the key that gave them) from a parsed estimate.json, or None when no key of
    FULL_ESTIMATE_KEYS holds a positive number. Seconds keys may add their extra paths (the pool)."""
    if not isinstance(data, dict):
        return None
    for path, unit, extra in FULL_ESTIMATE_KEYS:
        v = _positive(_dig(data, path))
        if v is None:
            continue
        name = ".".join(path)
        for ex in extra:
            e = _positive(_dig(data, ex))
            if e is not None:
                v += e
                name += " + " + ".".join(ex)
        return v * UNIT_TO_MIN[unit], name
    return None


def newest_estimate_file(quick_dir: Path) -> Optional[Path]:
    """The newest quick/*estimate*/estimate.json of an idea, by modification time, or None."""
    if not quick_dir.is_dir():
        return None
    files = [p for p in quick_dir.glob("*estimate*/estimate.json") if p.is_file()]
    return max(files, key=lambda p: p.stat().st_mtime, default=None)


def queue_estimate(item: QueueItem) -> Optional[float]:
    """The full run's estimate in minutes: the queue line's --estimate-min, the ONLY source that allows a full run
    and drives its 150 % stop (the files of quick runs are too far off for that)."""
    return item.estimate_min


def file_figure(quick_dir: Path, repo: Path) -> Optional[Tuple[float, str, str, bool]]:
    """Information only, never allows a run or drives a stop: (minutes, path, key, quick_tag) from the newest quick
    estimate file, or None. quick_tag is True when the file says mode quick and its key does not say 'full': that
    figure is the quick run's own size, and the log says so."""
    path = newest_estimate_file(quick_dir)
    if path is None:
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    got = estimate_minutes_from(data)
    if got is None:
        return None
    minutes, key = got
    rel = path.relative_to(repo).as_posix() if path.is_relative_to(repo) else path.as_posix()
    mode = _dig(data, ("mode",)) or _dig(data, ("estimate", "mode"))     # top level (ideas 163, 165) or nested under estimate (idea 159)
    return minutes, rel, key, mode == "quick" and "full" not in key


def estimate_mismatch(a: float, b: float) -> bool:
    """True when the two figures are more than a factor of 2 apart."""
    return max(a, b) > 2.0 * min(a, b)


def refusal_reason(minutes: Optional[float], max_min: float) -> Optional[str]:
    """None when a full run may start; else the reason it is refused."""
    if minutes is None:
        return "no estimate in the queue file (write --estimate-min N)"
    if minutes > max_min:
        return f"estimate {minutes:.1f} min is over the limit {max_min:g} min"
    return None


def overrun_limit_s(minutes: float, factor: float) -> float:
    """Seconds after which a run with this estimate is stopped."""
    return minutes * factor * 60.0


def overrun_due(elapsed_s: float, limit_s: Optional[float]) -> bool:
    return limit_s is not None and elapsed_s >= limit_s


# ----------------------------------------------------------------------------------------------------------------
# hashes and the state file

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def tree_hash(paths: List[Path], base: Path) -> str:
    """sha256 over (relative path, content) of every file under the given files / folders, in sorted order;
    caches and compiled files are left out. A missing path counts as its name only."""
    h = hashlib.sha256()
    files: List[Path] = []
    for p in paths:
        if p.is_file():
            files.append(p)
        elif p.is_dir():
            for q in p.rglob("*"):
                if q.is_file() and not (set(q.relative_to(p).parts) & SKIP_DIRS) and q.suffix not in (".pyc", ".pyo"):
                    files.append(q)
        else:
            h.update(b"missing:" + str(p.relative_to(base) if p.is_relative_to(base) else p).encode())
    for q in sorted(set(files), key=lambda x: x.as_posix()):
        rel = q.relative_to(base).as_posix() if q.is_relative_to(base) else q.as_posix()
        h.update(rel.encode() + b"\0" + sha256_file(q).encode() + b"\n")
    return h.hexdigest()


def configs_of(idea_dir: Path) -> List[Tuple[Path, dict]]:
    out = []
    for c in sorted((idea_dir / "configs").glob("*.json")):
        try:
            out.append((c, json.loads(c.read_text(encoding="utf-8"))))
        except ValueError:
            out.append((c, {}))
    return out


def tools_of(idea_dir: Path, repo: Path) -> List[Tuple[Path, str]]:
    """(tool path, pinned tool_sha256) of every config that names a tool."""
    return [(repo / cfg["tool"], str(cfg.get("tool_sha256") or ""))
            for _, cfg in configs_of(idea_dir) if isinstance(cfg.get("tool"), str)]


def tests_hash(idea_dir: Path) -> str:
    return tree_hash([idea_dir / "scripts", idea_dir / "tests", idea_dir / "configs"], idea_dir)


def code_hash(idea_dir: Path, repo: Path) -> str:
    parts = [idea_dir / "scripts", idea_dir / "configs", idea_dir / "cpp", idea_dir / "run_all.bat"]
    parts += sorted((repo / "playground" / "_shared").glob("*.py"))
    h = hashlib.sha256(tree_hash(parts, repo).encode())
    for tool, _ in tools_of(idea_dir, repo):
        h.update((tool.as_posix() + ":" + (sha256_file(tool) if tool.is_file() else "missing")).encode())
    return h.hexdigest()


def build_skip_reason(idea_dir: Path, repo: Path) -> Optional[str]:
    """None when the build must run; else why it is skipped."""
    if not (idea_dir / "cpp" / "build_tool.bat").is_file():
        return "no cpp/build_tool.bat"
    tools = tools_of(idea_dir, repo)
    if not tools:
        return None
    for tool, pin in tools:
        if not pin or not tool.is_file() or sha256_file(tool) != pin:
            return None
    return "tool sha256 equals the pinned tool_sha256"


class State:
    """Hashes of the last passing tests and the last quick run, per idea (tools/runq/state/hashes.json)."""

    def __init__(self, path: Path):
        self.path = path
        try:
            self.data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.data = {}
        self.data.setdefault("tests", {})
        self.data.setdefault("quick", {})

    def get(self, kind: str, idea: str) -> Optional[str]:
        return self.data[kind].get(idea)

    def put(self, kind: str, idea: str, value: str) -> None:
        self.data[kind][idea] = value
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(tmp, self.path)


def pin_problems(cfg_path: Path, pin_tool: Path = PIN_TOOL) -> List[str]:
    """Runs pin_config.py's rules in this process, on a copy: every pin that is empty, stale or has no file."""
    spec = importlib.util.spec_from_file_location("runq_pin_config", pin_tool)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    out: list = []
    mod.walk(cfg, cfg, out)
    # "no rule": a pin key pin_config cannot map to a file (e.g. pins.tool_sha256 with the tool path elsewhere). The
    # idea's own flow verifies those pins at its source stage, so they are logged as warnings, never blocking
    # (main session 2026-11-16; they wrongly blocked ideas 128, 129, 133, 143, 144).
    return [f"{o[0]}: {o[3] if o[3] != 'ok' else 'pin is ' + ('empty' if not o[1] else 'stale')}"
            for o in out if o[3] != "no rule" and (o[3] != "ok" or o[1] != o[2])]


# ----------------------------------------------------------------------------------------------------------------
# boxes

@dataclass
class Box:
    lane: str            # "A" measured window, "B" everything else, "R" the record draft after a verdict
    idea: str
    kind: str            # build, pins, tests, untimed, quick, full, record
    cmd: List[str] = field(default_factory=list)
    env: Dict[str, str] = field(default_factory=dict)
    stage: str = ""
    done: bool = False
    exit: Optional[int] = None
    estimate_min: Optional[float] = None   # full runs: the estimate (None: unknown)
    limit_s: Optional[float] = None        # full runs: stopped after this many seconds (None: no stop)

    @property
    def name(self) -> str:
        return f"{self.kind}:{self.stage}" if self.stage else self.kind


@dataclass
class Config:
    repo: Path = REPO
    state: Path = HERE / "state" / "hashes.json"
    log: Path = HERE / "state" / "lanes.log"
    temp_limit: float = 47.0
    poll_s: float = 60.0
    cooldown_max_s: float = 50 * 60.0
    first_cooldown: bool = True
    ort_threads: int = 3
    quiet_tries: int = 4
    heartbeat_s: float = 300.0
    stall_s: float = 1800.0
    fill_pins: bool = False
    python: Path = VENV_PY
    # owner item 64 (2026-11-16): flags for every measured run, e.g. --thermal-guard --pin-cores 4,5
    measured_args: Tuple[str, ...] = ()
    # lane-B heat (owner request 2026-11-16)
    below_normal: bool = True          # lane-B boxes at BELOW_NORMAL priority (Windows)
    cooling_build_jobs: int = 2        # CMAKE_BUILD_PARALLEL_LEVEL of a build started while lane A cools; 0 = no cap
    heavy_slot_s: float = 10 * 60.0    # after a lane-A run ends: heavy lane-B boxes first for this long
    # optional stable-temperature start (OFF: the owner's below-temp_limit rule alone ends a cooldown)
    stable_start: bool = False
    stable_max_c: float = 50.0
    stable_slope_c_per_min: float = 0.1
    stable_window_s: float = 5 * 60.0
    # owner item 76 (2026-11-17): after a full run (or a quick run that blocks the idea), failure_audit.py writes its
    # report; a FAIL / INCOMPLETE / flagged result pauses lane A until the main session's read-only agent audit is
    # done and it deletes the pending file. Never during a timed run: the pause sits between runs.
    audit_pause: bool = True
    audit_pending: Path = HERE / "state" / "AUDIT_PENDING.json"
    audit_beat_s: float = 600.0
    # owner rule (2026-11-18): the CPU network guard; --allow-cpu-network IDEA lets one named idea through
    cpu_scanner: Path = CPU_SCANNER
    allow_cpu_network: Tuple[str, ...] = ()
    # owner items (2026-11-18): the timed-run lock while a measured window runs; automatic graduation (OFF: check only)
    timed_lock: Path = HERE / "state" / "TIMED_RUN.lock"
    auto_graduate: bool = False
    # run limits (PLAYGROUND_RULES 16 and 17); --no-run-limits sets run_limits False
    run_limits: bool = True
    max_full_min: float = MAX_FULL_MIN
    overrun_factor: float = OVERRUN_FACTOR
    box_tick_s: float = 5.0            # how often a running box is checked (heartbeat, stall, overrun)
    # owner rule 2026-11-21: screenshots of every run, an UNTIMED pass right after the measured window
    pictures: bool = True


def boxes_for(item: QueueItem, cfg: Config) -> Tuple[List[Box], List[Box]]:
    """(lane-B boxes, lane-A boxes) of one queued idea, in run order."""
    repo, py = cfg.repo, str(cfg.python)
    idea_dir = repo / "playground" / item.idea
    b: List[Box] = []
    if item.build and (idea_dir / "cpp").is_dir():
        b.append(Box("B", item.idea, "build", ["cmd", "/c", str(idea_dir / "cpp" / "build_tool.bat")]))
    b.append(Box("B", item.idea, "pins"))
    if item.tests:
        b.append(Box("B", item.idea, "tests", [py, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                                               str(idea_dir / "tests")], {"PYTHONDONTWRITEBYTECODE": "1"}))
    for st in item.untimed:
        b.append(Box("B", item.idea, "untimed", [py, str(idea_dir / "scripts" / "run_flow.py"), "--only", st],
                     {"NOSP_ORT_THREADS": str(cfg.ort_threads)}, stage=st))
    a: List[Box] = []
    measured = ["cmd", "/c", str(repo / "playground" / "run_measured.bat"), item.idea]
    # run_measured.bat hands everything after the idea to the flow, so run_measured's own flags travel in
    # NOSP_MEASURED_ARGS (owner item 64)
    menv = {"NOSP_MEASURED_ARGS": " ".join(cfg.measured_args)} if cfg.measured_args else {}
    if item.quick:
        a.append(Box("A", item.idea, "quick", measured + ["--quick"], dict(menv)))
    if item.full:
        a.append(Box("A", item.idea, "full", list(measured), dict(menv)))
    return b, a


def popen_flags(box: Box, cfg: Config, os_name: str = os.name) -> int:
    """Process creation flags of a box: BELOW_NORMAL_PRIORITY_CLASS for lane B on Windows (the children a
    BELOW_NORMAL process starts inherit the class: cmd, cmake, ninja, cl, python), else 0 (lane A keeps its own:
    run_measured's --pin-cores sets HIGH in a job object)."""
    if box.lane == "B" and cfg.below_normal and os_name == "nt":
        return BELOW_NORMAL_PRIORITY_CLASS
    return 0


def temp_slope(history: List[Tuple[float, float]], now: float, window_s: float) -> Optional[float]:
    """Least-squares slope in C per minute of the readings in the last window_s seconds, or None while the readings
    do not yet span the window (the first one must be at least window_s old, within 5 %) or are fewer than 3."""
    pts = [(t, c) for t, c in history if t >= now - window_s * 1.05]
    if len(pts) < 3 or pts[-1][0] - pts[0][0] < window_s * 0.95:
        return None
    n = len(pts)
    mt = sum(t for t, _ in pts) / n
    mc = sum(c for _, c in pts) / n
    var = sum((t - mt) ** 2 for t, _ in pts)
    if var <= 0:
        return None
    return sum((t - mt) * (c - mc) for t, c in pts) / var * 60.0


def started_epoch(text) -> Optional[float]:
    try:
        return dt.datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return None


def hardware_record(run_dir: Path, since: Optional[float] = None) -> Tuple[str, str]:
    """(kind, status text) of the run's hardware record (hardware_run.json, written by run_measured.py):
    kind is INVALID, VALID, OTHER (any other status, e.g. PREFLIGHT FAIL ran anyway) or MISSING (no record, or a
    record of an earlier run: its started_utc is before the window's start, since)."""
    try:
        data = json.loads((run_dir / "hardware_run.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return "MISSING", "no hardware_run.json"
    except (OSError, ValueError) as e:
        return "MISSING", f"hardware_run.json unreadable: {e}"
    if not isinstance(data, dict):
        return "MISSING", "hardware_run.json is not an object"
    status = str(data.get("status") or "").strip() or "no status"
    if since is not None:
        t = started_epoch(data.get("started_utc"))
        if t is None or t < since - HW_SLACK_S:
            return "MISSING", f"the record is from an earlier run (started {data.get('started_utc')})"
    if status.startswith("INVALID"):
        return "INVALID", status
    if status == "VALID":
        return "VALID", status
    return "OTHER", status


def _failure_audit():
    """tools/runq/failure_audit.py, loaded by path (lanes.py runs as a script)."""
    spec = importlib.util.spec_from_file_location("failure_audit", HERE / "failure_audit.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


def env_refusal(environ: Optional[Dict[str, str]] = None) -> Optional[str]:
    """The refusal text when NOSP_ALLOW_CPU_TRAIN is set (non-empty, not "0") in the queue's environment, else None."""
    env = os.environ if environ is None else environ
    v = env.get(ALLOW_CPU_TRAIN_ENV, "")
    if v and v != "0":
        return (f"REFUSED: {ALLOW_CPU_TRAIN_ENV}={v!r} is set in the environment. That variable exists for unit tests "
                "only; the run queue does not start with it (owner rule 2026-11-18: no CPU training, no CPU network "
                "inference). Unset it and queue again.")
    return None


def load_cpu_scanner(path: Path):
    """tests/lint/test_no_cpu_network_work.py, loaded by path: the lint's own scanner functions, not a copy of them."""
    if not path.is_file():
        raise OSError("file not found")
    spec = importlib.util.spec_from_file_location("runq_cpu_scanner", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


# ----------------------------------------------------------------------------------------------------------------
# the system the scheduler talks to (replaced by a fake in the tests)

class System:
    def now(self) -> float:
        return time.time()

    def sleep(self, s: float) -> None:
        time.sleep(max(0.0, s))

    def gpu_temp(self) -> Optional[float]:
        try:
            out = subprocess.run(["nvidia-smi", "--query-gpu=name,temperature.gpu", "--format=csv,noheader,nounits"],
                                 capture_output=True, text=True, timeout=30).stdout
        except (OSError, subprocess.SubprocessError):
            return None
        rows = [r.rsplit(",", 1) for r in out.splitlines() if "," in r]
        rows.sort(key=lambda r: "RTX 3080" not in r[0])
        for _, t in rows:
            try:
                return float(t.strip())
            except ValueError:
                continue
        return None

    def on_ac(self) -> Optional[bool]:
        """True on AC, False on battery, None when no battery reading exists (Win32_Battery BatteryStatus 1 = on
        battery, discharging)."""
        try:
            out = subprocess.run(["powershell.exe", "-NoProfile", "-Command",
                                  "(Get-CimInstance Win32_Battery | Select-Object -First 1).BatteryStatus"],
                                 capture_output=True, text=True, timeout=30).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return None
        return None if not out.isdigit() else int(out) != 1

    def quiet_wait(self, log: Callable[[str], None]) -> bool:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(QUIET_TOOL),
                            "-Need", "6", "-Threshold", "1.5", "-LimitMinutes", "15"], capture_output=True, text=True)
        tail = (r.stdout or "").strip().splitlines()[-1:] or [""]
        log(f"quiet watcher exit {r.returncode}: {tail[0]}")
        return r.returncode == 0

    def run(self, box: Box, env: Dict[str, str], out_path: Path, cfg: Config, log: Callable[[str], None]) -> int:
        """Runs one box's command; heartbeat every cfg.heartbeat_s, a stall warning when its output does not grow
        for cfg.stall_s. Ctrl+C stops the whole child tree."""
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "ab") as out:
            p = subprocess.Popen(box.cmd, cwd=cfg.repo, env=env, stdout=out, stderr=subprocess.STDOUT,
                                 creationflags=popen_flags(box, cfg))
            t0 = last_beat = last_grow = time.time()
            size = 0
            try:
                while p.poll() is None:
                    time.sleep(cfg.box_tick_s)
                    now = time.time()
                    new = out_path.stat().st_size
                    if new != size:
                        size, last_grow = new, now
                    if now - last_beat >= cfg.heartbeat_s:
                        last_beat = now
                        log(f"HEARTBEAT {box.lane} {box.idea} {box.name} elapsed {now - t0:.0f} s, output {size} bytes")
                    if now - last_grow >= cfg.stall_s:
                        log(f"STALL? {box.lane} {box.idea} {box.name}: no new output for {now - last_grow:.0f} s")
                        last_grow = now
                    if overrun_due(now - t0, box.limit_s):
                        # the same tree stop as the Ctrl+C path: the box's own process tree, never lanes' parent
                        log(f"OVERRUN {box.idea} {box.kind}: {(now - t0) / 60:.1f} min against an estimate of "
                            f"{box.estimate_min:g} min: stopping")
                        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
                        try:
                            p.wait(timeout=60)
                        except subprocess.TimeoutExpired:
                            log(f"OVERRUN {box.idea} {box.kind}: the process did not end within 60 s after taskkill")
                        return OVERRUN_EXIT
            except KeyboardInterrupt:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
                raise
            return p.returncode

    def take_pictures(self, idea: str, mode: str, cfg: Config) -> "PIC.Outcome":
        """The untimed pictures pass of a finished run (tools/runq/pictures.py)."""
        return PIC.capture_for_run(cfg.repo, idea, mode)

    def capture(self, cmd: List[str], cfg: Config) -> Tuple[int, str]:
        # PYTHONIOENCODING: the child prints emoji (todo entries); the Windows console default cp1252 crashed
        # record_verdict.py --dry-run (idea 130, 2026-11-17).
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        r = subprocess.run(cmd, cwd=cfg.repo, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=env)
        return r.returncode, (r.stdout or "") + (r.stderr or "")


# ----------------------------------------------------------------------------------------------------------------
# the scheduler

class Lanes:
    def __init__(self, items: List[QueueItem], cfg: Config, system: Optional[System] = None, plan: bool = False):
        self.items, self.cfg, self.sys, self.plan = items, cfg, system or System(), plan
        self.state = State(cfg.state)
        self.lane_b: Dict[str, List[Box]] = {}
        self.lane_a: Dict[str, List[Box]] = {}
        for it in items:
            self.lane_b[it.idea], self.lane_a[it.idea] = boxes_for(it, cfg)
        self.blocked: Dict[str, str] = {}
        self.events: List[dict] = []     # (kind, lane, idea, box, t) for the tests and the log
        self.last_heavy_end: Optional[float] = None
        # start of the current lane-A cooling period (a window's end, or the first cooldown's start); None while lane
        # A is not cooling (before the first cooldown, while it waits on its own idea's lane B, after the last run)
        self.cool_clock: Optional[float] = None
        self.lines: List[str] = []
        self.hardware_invalid: List[Tuple[str, str, str]] = []   # (idea, mode, reason) for the end-of-queue SUMMARY
        self.overruns: List[Tuple[str, Optional[float]]] = []    # (idea, estimate) of full runs stopped on overrun
        self.unchecked: List[Tuple[str, str, str]] = []          # (idea, mode, run dir) pictures the main session must open

    # logging --------------------------------------------------------------------------------------------------
    def log(self, msg: str) -> None:
        stamp = dt.datetime.fromtimestamp(self.sys.now()).isoformat(timespec="seconds")
        line = f"{stamp} {msg}"
        self.lines.append(line)
        print(line, flush=True)
        if not self.plan:
            self.cfg.log.parent.mkdir(parents=True, exist_ok=True)
            with open(self.cfg.log, "a", encoding="utf-8") as f:
                f.write(line + "\n")

    def event(self, kind: str, box: Optional[Box] = None, **extra) -> None:
        e = {"kind": kind, "t": self.sys.now()}
        if box is not None:
            e.update(lane=box.lane, idea=box.idea, box=box.name)
        e.update(extra)
        self.events.append(e)

    def item(self, idea: str) -> QueueItem:
        return next(i for i in self.items if i.idea == idea)

    # skip rules (read at the moment the box would start, so a build changes the quick hash) --------------------
    def skip_reason(self, box: Box) -> Optional[str]:
        idea_dir = self.cfg.repo / "playground" / box.idea
        if box.kind == "build":
            return build_skip_reason(idea_dir, self.cfg.repo)
        if box.kind == "tests":
            if not (idea_dir / "tests").is_dir():
                return "no tests folder"
            if self.state.get("tests", box.idea) == tests_hash(idea_dir):
                return "scripts/tests/configs hash equals the last passing pass"
        if box.kind == "quick" and not self.item(box.idea).force_quick:
            if self.state.get("quick", box.idea) == code_hash(idea_dir, self.cfg.repo):
                return "code hash equals the last quick run's"
        return None

    # running one box ------------------------------------------------------------------------------------------
    def env_for(self, box: Box, waits: Optional[Tuple[float, float]] = None) -> Dict[str, str]:
        env = dict(os.environ)
        env.update({"NOSP_ROOT": str(self.cfg.repo), "NOSP_PY": str(self.cfg.python), "PYTHONIOENCODING": "utf-8",
                    "PYTHONUTF8": "1"})
        if box.lane == "A":
            env.pop("NOSP_ORT_THREADS", None)            # the recorded runs' default, never lane B's setting
            if waits is not None:
                env["NOSP_WAIT_COOLDOWN_S"] = f"{waits[0]:.0f}"
                env["NOSP_WAIT_QUIET_S"] = f"{waits[1]:.0f}"
        if box.kind == "build" and self.cool_clock is not None and self.cfg.cooling_build_jobs > 0:
            env[BUILD_JOBS_ENV] = str(self.cfg.cooling_build_jobs)   # lane A is cooling: a gentler build
        env.update(box.env)
        return env

    def in_heavy_slot(self) -> bool:
        """Lane A is cooling and its cooling started less than heavy_slot_s ago: heavy lane-B work goes first."""
        return self.cool_clock is not None and self.sys.now() - self.cool_clock < self.cfg.heavy_slot_s

    def run_note(self, box: Box, env: Dict[str, str]) -> str:
        notes = []
        if popen_flags(box, self.cfg) == BELOW_NORMAL_PRIORITY_CLASS:
            notes.append("below-normal priority")
        if box.kind == "build" and self.cool_clock is not None and self.cfg.cooling_build_jobs > 0:
            notes.append(f"{BUILD_JOBS_ENV}={env[BUILD_JOBS_ENV]} (lane A cooling)")
        if box.lane == "B" and box.kind in HEAVY_KINDS and self.in_heavy_slot():
            notes.append("heavy, right after a lane-A run")
        return f" ({', '.join(notes)})" if notes else ""

    def out_path(self, box: Box) -> Path:
        return self.cfg.log.parent / "boxes" / f"{box.idea}__{box.name.replace(':', '_')}.txt"

    def run_box(self, box: Box, waits: Optional[Tuple[float, float]] = None) -> int:
        skip = self.skip_reason(box)
        if skip:
            box.done, box.exit = True, 0
            self.log(f"SKIP {box.lane} {box.idea} {box.name}: {skip}")
            self.event("skip", box, reason=skip)
            return 0
        if self.plan:
            box.done, box.exit = True, 0
            extra = f" (env {box.env})" if box.env else ""
            what = "WOULD RUN (measured window)" if box.lane == "A" else "WOULD RUN"
            self.log(f"{what} {box.lane} {box.idea} {box.name}: {' '.join(box.cmd) or '(in-process check)'}{extra}")
            self.event("plan", box)
            return 0
        env = self.env_for(box, waits) if box.kind != "pins" else {}
        self.log(f"START {box.lane} {box.idea} {box.name}{self.run_note(box, env) if box.kind != 'pins' else ''}"
                 f"{self.limit_note(box)}")
        self.event("start", box, heavy_slot=self.in_heavy_slot(), build_jobs=env.get(BUILD_JOBS_ENV)
                   if box.kind == "build" else None)
        t0 = self.sys.now()
        if box.kind == "pins":
            rc = self.check_pins(box)
        else:
            rc = self.sys.run(box, env, self.out_path(box), self.cfg, self.log)
        box.done, box.exit = True, rc
        outcome = "stopped-on-overrun" if rc == OVERRUN_EXIT and box.kind == "full" else None
        self.event("end", box, exit=rc, **({"outcome": outcome} if outcome else {}))
        self.log(f"END {box.lane} {box.idea} {box.name} exit={rc} seconds={self.sys.now() - t0:.0f}"
                 + (f" {outcome}" if outcome else ""))
        self.after(box, rc)
        return rc

    # run limits (PLAYGROUND_RULES 16 and 17) ---------------------------------------------------------------------
    def full_allowed(self, item: QueueItem, box: Box) -> bool:
        """Before a full run's cooldown: reads its estimate, logs it, and refuses it when there is none or it is over
        --max-full-min (the idea is blocked, as the CPU guard blocks one). With --no-run-limits the run starts anyway.
        Sets the box's estimate and its overrun limit."""
        quick_dir = self.cfg.repo / "playground" / "_output" / item.idea / "quick"
        minutes = queue_estimate(item)
        box.estimate_min = minutes
        if minutes is None:
            self.log(f"ESTIMATE {item.idea} full: none in the queue file (no --estimate-min)")
        else:
            self.log(f"ESTIMATE {item.idea} full: {minutes:.1f} min, from queue file --estimate-min")
        fig = file_figure(quick_dir, self.cfg.repo)
        if fig is not None:
            f_min, rel, key, quick_tag = fig
            self.log(f"ESTIMATE FILE {item.idea}: {f_min:.1f} min from {rel} key {key}"
                     + (" (quick-run figure)" if quick_tag else ""))
            if minutes is not None and estimate_mismatch(minutes, f_min):
                self.log(f"WARN estimate mismatch {item.idea} full: queue file {minutes:.1f} min against the estimate "
                         f"file's {f_min:.1f} min (more than a factor of 2); the queue figure is used, nothing is refused")
        if not self.cfg.run_limits:
            if minutes is None or refusal_reason(minutes, self.cfg.max_full_min) is not None:
                self.log(f"RUN LIMITS OFF {item.idea} full: starting without the check "
                         f"({'no estimate' if minutes is None else 'over the limit'})")
            return True
        reason = refusal_reason(minutes, self.cfg.max_full_min)
        if reason is not None:
            word = "WOULD REFUSE" if self.plan else "REFUSE"
            self.log(f"{word} {item.idea} full: {reason}")
            if not self.plan:
                self.blocked[item.idea] = f"full run refused: {reason}"
                self.event("refuse", box, reason=reason)
            return False
        box.limit_s = overrun_limit_s(minutes, self.cfg.overrun_factor)
        return True

    def limit_note(self, box: Box) -> str:
        if box.kind != "full":
            return ""
        if box.estimate_min is None:
            return " (no estimate)" if self.cfg.run_limits else " (no estimate; run limits OFF)"
        if not self.cfg.run_limits:
            return f" (estimate {box.estimate_min:.1f} min; run limits OFF: no limit, no overrun stop)"
        return (f" (estimate {box.estimate_min:.1f} min, limit {self.cfg.max_full_min:g} min, "
                f"overrun stop at {box.limit_s / 60:.1f} min)")

    def check_pins(self, box: Box) -> int:
        idea_dir = self.cfg.repo / "playground" / box.idea
        bad = []
        for c, _ in configs_of(idea_dir):
            if self.cfg.fill_pins:
                rc, out = self.sys.capture([str(self.cfg.python), str(PIN_TOOL), str(c)], self.cfg)
                if rc != 0:
                    bad.append(f"{c.name}: pin_config.py exit {rc}: {out.strip().splitlines()[-1:]}")
                continue
            try:
                bad += [f"{c.name} {p}" for p in pin_problems(c)]
            except Exception as e:          # a broken config or pin tool blocks the idea, it does not stop the queue
                bad.append(f"{c.name}: {e}")
        for b in bad:
            self.log(f"PIN {box.idea} {b}")
        return 1 if bad else 0

    def after(self, box: Box, rc: int) -> None:
        idea_dir = self.cfg.repo / "playground" / box.idea
        if box.kind in ("build", "pins", "tests") and rc != 0:
            self.blocked[box.idea] = f"{box.name} failed (exit {rc})"
            self.log(f"BLOCKED {box.idea}: {self.blocked[box.idea]}; its lane-A runs are skipped")
        elif box.kind == "tests":
            self.state.put("tests", box.idea, tests_hash(idea_dir))
        elif box.kind == "untimed" and rc != 0:
            for b in self.lane_b[box.idea]:
                if b.kind == "untimed" and not b.done:
                    b.done, b.exit = True, None
            self.log(f"WARN {box.idea}: untimed stage {box.stage} failed (exit {rc}); its later untimed stages are "
                     "dropped and the timed run re-runs them")
        elif box.kind == "quick":
            if rc in OK_QUICK_EXITS:
                self.state.put("quick", box.idea, code_hash(idea_dir, self.cfg.repo))
            else:
                self.blocked[box.idea] = f"quick run exit {rc}"
                self.log(f"BLOCKED {box.idea}: quick run exit {rc}; its full run is skipped")

    # lane B ---------------------------------------------------------------------------------------------------
    def pending_b(self, first: Optional[str] = None, prefer_heavy: bool = False) -> Optional[Box]:
        """The next lane-B box: the given idea's first, then the queue order. With prefer_heavy, the first idea whose
        next box is heavy (build, untimed) goes first; an idea's own boxes always keep their order."""
        order = ([first] if first else []) + [i.idea for i in self.items if i.idea != first]
        nexts = []
        for idea in order:
            if idea in self.blocked:
                continue
            b = next((b for b in self.lane_b[idea] if not b.done), None)
            if b is not None:
                nexts.append(b)
        if prefer_heavy:
            heavy = next((b for b in nexts if b.kind in HEAVY_KINDS), None)
            if heavy is not None:
                return heavy
        return nexts[0] if nexts else None

    def drain_b(self, idea: str) -> None:
        for b in self.lane_b[idea]:
            if idea in self.blocked:
                return
            if not b.done:
                self.run_box(b)

    # lane A waits ---------------------------------------------------------------------------------------------
    def cooldown(self, idea: str) -> float:
        t0 = self.sys.now()
        if self.last_heavy_end is None and not self.cfg.first_cooldown:
            self.log("WAIT cooldown skipped (first run, --no-first-cooldown)")
            self.cool_clock = None
            return 0.0
        deadline = (self.last_heavy_end if self.last_heavy_end is not None else t0) + self.cfg.cooldown_max_s
        if self.plan:
            self.log(f"WOULD WAIT cooldown until the GPU is below {self.cfg.temp_limit:g} C (checked every "
                     f"{self.cfg.poll_s:g} s, at most {self.cfg.cooldown_max_s / 60:g} min); lane B meanwhile")
            while (b := self.pending_b()) is not None:
                self.run_box(b)
            return 0.0
        if self.cool_clock is None:
            self.cool_clock = t0                         # the first cooldown: lane A starts cooling now
        self.event("cool_start")
        cfg = self.cfg
        if cfg.stable_start:
            self.log(f"cooldown: stable-temperature start ON (opt-in): also ends below {cfg.stable_max_c:g} C with a "
                     f"slope within +-{cfg.stable_slope_c_per_min:g} C/min over {cfg.stable_window_s / 60:g} min")
        reason, how = "max time", "max_time"
        history: List[Tuple[float, float]] = []
        while True:
            temp = self.sys.gpu_temp()
            now = self.sys.now()
            slope = None
            if temp is not None:
                history.append((now, float(temp)))
                if cfg.stable_start:
                    slope = temp_slope(history, now, cfg.stable_window_s)
            self.log(f"cooldown check: GPU {temp if temp is not None else '?'} C, "
                     f"{max(0.0, deadline - now) / 60:.1f} min left"
                     + (f", slope {slope:+.3f} C/min" if slope is not None else ""))
            if temp is not None and temp < cfg.temp_limit:
                reason, how = f"GPU {temp:g} C below {cfg.temp_limit:g} C", "temp_limit"
                break
            if (cfg.stable_start and temp is not None and slope is not None and temp < cfg.stable_max_c
                    and abs(slope) <= cfg.stable_slope_c_per_min):
                reason, how = (f"STABLE START (opt-in --stable-start): GPU {temp:g} C below {cfg.stable_max_c:g} C, "
                               f"slope {slope:+.3f} C/min over {cfg.stable_window_s / 60:g} min; the default rule "
                               f"(below {cfg.temp_limit:g} C) was not met"), "stable"
                break
            if now >= deadline:
                break
            b = self.pending_b(prefer_heavy=self.in_heavy_slot())
            if b is not None:
                self.run_box(b)             # lane B uses the cooldown; the temperature is read again after it
                continue
            self.sys.sleep(min(cfg.poll_s, max(0.0, deadline - self.sys.now())))
        waited = self.sys.now() - t0
        self.cool_clock = None                           # lane A now waits on its own lane B / the quiet check
        self.event("cool_end", seconds=waited, ended_by=how)
        self.log(f"WAIT cooldown_s={waited:.0f} ({reason})")
        return waited

    def wait_ac(self) -> float:
        """Owner item 82: never start a timed window on battery (Windows Win32_Battery BatteryStatus 1). Waits,
        logging every 10 min, until the machine is on AC; None (no battery reading) counts as AC."""
        if self.plan:
            return 0.0
        t0 = last = self.sys.now()
        warned = False
        while self.sys.on_ac() is False:
            if not warned or self.sys.now() - last >= 600:
                last, warned = self.sys.now(), True
                self.log(f"WAIT battery: on battery for {self.sys.now() - t0:.0f} s; a timed run starts only on AC")
            self.sys.sleep(30.0)
        if warned:
            self.log(f"AC back after {self.sys.now() - t0:.0f} s")
        return self.sys.now() - t0

    def quiet(self) -> float:
        if self.plan:
            self.log(f"WOULD WAIT quiet check (watch_quiet_gpu.ps1, up to {self.cfg.quiet_tries} tries)")
            return 0.0
        t0 = self.sys.now()
        ok = False
        for i in range(1, self.cfg.quiet_tries + 1):
            self.log(f"quiet watcher try {i}")
            if self.sys.quiet_wait(self.log):
                ok = True
                break
        waited = self.sys.now() - t0
        self.log(f"WAIT quiet_s={waited:.0f} " + ("(quiet)" if ok else
                                                  f"(NOQUIET: limit reached {self.cfg.quiet_tries} times; running anyway)"))
        return waited

    def record(self, idea: str) -> None:
        box = Box("R", idea, "record", [str(self.cfg.python), str(HERE / "record_verdict.py"), idea, "--dry-run"])
        if self.plan:
            self.log(f"WOULD RUN R {idea} record: {' '.join(box.cmd)}")
            return
        if not (self.cfg.repo / "playground" / "_output" / idea / "full" / "verdict.json").is_file():
            self.log(f"RECORD {idea}: no full/verdict.json, nothing to draft")
            return
        rc, out = self.sys.capture(box.cmd, self.cfg)
        path = self.cfg.log.parent / "records" / f"{idea}.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(out, encoding="utf-8")
        self.event("record", box, exit=rc)
        self.log(f"RECORD {idea}: record_verdict.py --dry-run exit {rc}, draft in {path} (the main session applies "
                 "it without --dry-run and commits)")

    def audit_gate(self, idea: str, mode: str = "full") -> None:
        """failure_audit.py's report of the run just finished; pause lane A while an agent audit is pending."""
        if self.plan:
            self.log(f"WOULD AUDIT {idea} {mode}")
            return
        try:
            res = _failure_audit().write_audit(idea, mode, self.cfg.repo)
        except (OSError, ValueError) as e:
            self.log(f"AUDIT {idea} {mode}: no report ({e})")
            return
        self.log(f"AUDIT {idea} {mode}: {res['verdict']}, {len(res['flags'])} flag(s), first guess "
                 f"{','.join(res['cause_first_guess']) or '-'}, needs_agent_audit={res['needs_agent_audit']}")
        self.event("audit", None, idea=idea, mode=mode, needs=res["needs_agent_audit"])
        if not (res["needs_agent_audit"] and self.cfg.audit_pause):
            return
        pending = self.cfg.audit_pending
        pending.parent.mkdir(parents=True, exist_ok=True)
        pending.write_text(json.dumps({"idea": idea, "mode": mode, "verdict": res["verdict"],
                                       "flags": len(res["flags"]), "since": dt.datetime.now().isoformat()}),
                           encoding="utf-8")
        self.log(f"AUDIT PAUSE {idea} {mode}: lane A waits for the agent audit; delete {pending} to resume")
        t0 = last = self.sys.now()
        while pending.exists():
            self.sys.sleep(min(self.cfg.poll_s, 30.0))
            if self.sys.now() - last >= self.cfg.audit_beat_s:
                last = self.sys.now()
                self.log(f"AUDIT WAIT {idea}: {last - t0:.0f} s")
        self.log(f"AUDIT RESUME {idea} after {self.sys.now() - t0:.0f} s")
        self.cool_clock = self.sys.now()

    # CPU network guard (owner rule 2026-11-18) -----------------------------------------------------------------
    def cpu_hits(self, scanner, idea_dir: Path) -> Tuple[List[Tuple[str, str]], List[Tuple[str, str, str]]]:
        """(open hits, exempted hits) of one idea folder: open hits are (file, pattern); exempted ones add the reason.
        Uses the lint's own scan_idea, exemptions and covers; the lint's baseline is never read."""
        hits: List[Tuple[str, str]] = []
        exempt: List[Tuple[str, str, str]] = []
        entries, problems = scanner.exemptions(idea_dir)
        for p in problems:
            self.log(f"CPU GUARD {idea_dir.name}: malformed exemption ignored: {p}")
        for rel, names in sorted(scanner.scan_idea(idea_dir).items()):
            text = (idea_dir / rel).read_text(encoding="utf-8", errors="replace") if entries else ""
            cover = next((e for e in entries if scanner.covers(e["where"], rel, text)), None)
            for name in sorted(names):
                if cover:
                    exempt.append((rel, name, f"configs/{cover['config']}: {cover['why']}"))
                else:
                    hits.append((rel, name))
        return hits, exempt

    def cpu_guard(self) -> None:
        """Before any box of any idea: an idea with CPU network work that no written cpu_network_work exemption
        covers is blocked, so none of its boxes start. --allow-cpu-network IDEA lets one idea through (OWNER OVERRIDE).
        A missing or broken scanner blocks every idea, and an override does not reach that case."""
        word = "WOULD BLOCK" if self.plan else "BLOCKED"
        try:
            scanner = load_cpu_scanner(self.cfg.cpu_scanner)
        except Exception as e:   # the check cannot run, so nothing runs
            for it in self.items:
                if it.idea not in self.blocked:
                    self.blocked[it.idea] = f"CPU network scanner unusable: {e}"
                    self.log(f"{word} {it.idea}: CPU network scanner unusable ({self.cfg.cpu_scanner}: {e}); "
                             "nothing runs without it")
            return
        for it in self.items:
            if it.idea in self.blocked:
                continue
            try:
                hits, exempt = self.cpu_hits(scanner, self.cfg.repo / "playground" / it.idea)
            except Exception as e:
                self.blocked[it.idea] = f"CPU network scan failed: {e}"
                self.log(f"{word} {it.idea}: CPU network scan failed ({e}); its runs are skipped")
                continue
            for rel, name, why in exempt:
                self.log(f"CPU EXEMPT {it.idea}: {rel}: {name} exempted: {why}")
            if not hits:
                self.log(f"CPU guard {it.idea}: no CPU network work")
                continue
            if it.idea in self.cfg.allow_cpu_network:
                for rel, name in hits:
                    self.log(f"OWNER OVERRIDE {it.idea}: CPU network work let through by --allow-cpu-network: "
                             f"{rel}: {name}")
                continue
            for rel, name in hits[:CPU_BLOCK_LINES]:
                self.log(f"{word} {it.idea}: CPU network work: {rel}: {name}")
            if len(hits) > CPU_BLOCK_LINES:
                self.log(f"... and {len(hits) - CPU_BLOCK_LINES} more CPU network hit(s) in {it.idea}")
            self.blocked[it.idea] = f"CPU network work ({len(hits)} hit(s); first {hits[0][0]}: {hits[0][1]})"
            self.log(f"{word} {it.idea}: none of its boxes start (exempt a hit in its config with cpu_network_work, "
                     "or the owner can let it through with --allow-cpu-network)")

    # measured-window guards (owner, 2026-11-18) -----------------------------------------------------------------
    @contextlib.contextmanager
    def timed_window(self, idea: str, mode: str) -> Iterator[None]:
        """tools/runq/state/TIMED_RUN.lock for the measured window: created at its start, removed at its end (also on
        an error). A live lock of another run is waited for, never overwritten; a stale one is replaced and logged."""
        if self.plan:
            yield
            return
        reported = False
        while True:
            try:
                rec, stale = TL.acquire(idea, mode, self.cfg.timed_lock, now=self.sys.now())
                break
            except TL.LockHeld as e:
                if not reported:
                    self.log(f"WAIT timed lock held by {json.dumps(e.info, sort_keys=True)}; this window starts "
                             "when it is free")
                    reported = True
                self.sys.sleep(30.0)
        if stale is not None:
            self.log(f"TIMED LOCK stale lock ignored (pid {stale.get('pid')} is not alive): "
                     f"{stale.get('idea')} {stale.get('mode')}")
        try:
            yield
        finally:
            TL.release(self.cfg.timed_lock, rec["pid"])

    def hardware_check(self, idea: str, mode: str, since: float) -> None:
        """Reads the run's hardware record after its window. INVALID: logged, a flag file is written (a full run is then
        not clean for graduation: graduate_if_clean.py reads the flag), and the end-of-queue SUMMARY lists it. Nothing
        is deleted or re-run. A later VALID record of the same run mode clears that flag."""
        if self.plan:
            return
        flag = self.cfg.log.parent / "flags" / f"{idea}__{mode}.{HW_FLAG_SUFFIX}"
        kind, text = hardware_record(self.cfg.repo / "playground" / "_output" / idea / mode, since)
        if kind == "VALID":
            if flag.is_file():
                flag.unlink()
                self.log(f"HARDWARE VALID {idea} {mode} (an earlier HARDWARE_INVALID flag is cleared)")
            else:
                self.log(f"HARDWARE VALID {idea} {mode}")
            return
        if kind != "INVALID":
            self.log(f"HARDWARE NOT VALID {idea} {mode}: {text}")
            return
        self.log(f"HARDWARE INVALID {idea} {mode}: {text}")
        flag.parent.mkdir(parents=True, exist_ok=True)
        flag.write_text(text + "\n", encoding="utf-8")
        self.hardware_invalid.append((idea, mode, text))
        self.event("hardware_invalid", idea=idea, mode=mode)
        if mode == "full":
            self.log(f"NOT CLEAN {idea} full: its hardware record is INVALID, so it does not graduate")

    def pictures_pass(self, idea: str, mode: str) -> None:
        """Owner rule 2026-11-21: pictures of the run just measured. Called only AFTER the window ended (the timed
        lock is released) and while lane A is idle: it is untimed work and never runs inside a measured window."""
        if not self.cfg.pictures:
            return
        if self.plan:
            self.log(f"WOULD TAKE PICTURES {idea} {mode} (untimed, after the window, only for a rendering idea)")
            return
        self.event("pictures_start", idea=idea, mode=mode)
        try:
            out = self.sys.take_pictures(idea, mode, self.cfg)
        except Exception as e:      # a picture failure never stops the queue; the gate then refuses the record
            self.log(f"PICTURES {idea}: none (error: {e})")
            return
        finally:
            self.event("pictures_end", idea=idea, mode=mode)
        run_dir = self.cfg.repo / "playground" / "_output" / idea / mode
        if not out.renders:
            self.log(f"PICTURES {idea} {mode}: not a rendering idea ({out.rule})")
        elif out.files:
            self.log(f"PICTURES {idea} {out.mode}: {len(out.files)} taken, unchecked (open them, then: python "
                     f"tools/runq/pictures.py confirm {run_dir} --note \"what was seen\")")
            for f in out.files:
                self.log(f"PICTURES   {f}")
            self.unchecked.append((idea, mode, str(run_dir)))
        else:
            self.log(f"PICTURES {idea}: none ({out.reason or 'no reason'})")
            self.unchecked.append((idea, mode, str(run_dir)))

    def graduate_check(self, idea: str) -> None:
        """After a full-run PASS: tools/runq/graduate_if_clean.py decides from the files. It applies (graduates) only
        with --auto-graduate; by default it writes nothing and only logs the outcome."""
        verdict_path = self.cfg.repo / "playground" / "_output" / idea / "full" / "verdict.json"
        try:
            word = json.loads(verdict_path.read_text(encoding="utf-8")).get("verdict")
        except (OSError, ValueError, AttributeError):
            word = None
        if word != "PASS":
            return
        apply = self.cfg.auto_graduate
        if self.plan:
            self.log(f"WOULD CHECK graduation {idea}" + (" and graduate it when clean (--auto-graduate)" if apply else ""))
            return
        cmd = [str(self.cfg.python), str(GRADUATE_TOOL), idea] + (["--apply"] if apply else [])
        rc, out = self.sys.capture(cmd, self.cfg)
        lines = out.strip().splitlines()
        if rc == 0:
            self.log(f"GRADUATE CHECK {idea}: clean" + (" (graduated by --auto-graduate)" if apply else " (not applied)"))
        elif rc == 4:
            fails = [ln[len("FAIL "):] for ln in out.splitlines() if ln.startswith("FAIL ")]
            self.log(f"GRADUATE CHECK {idea}: not clean: {'; '.join(fails) or 'no reason printed'}")
        else:
            self.log(f"GRADUATE CHECK {idea}: could not run (exit {rc}): {lines[-1] if lines else 'no output'}")
        self.event("graduate_check", idea=idea, exit=rc)

    # main loop ------------------------------------------------------------------------------------------------
    def run(self) -> int:
        refusal = env_refusal()
        if refusal:
            self.log(refusal)
            return 2
        self.log(f"{'PLAN' if self.plan else 'RUN'} {len(self.items)} idea(s): {', '.join(i.idea for i in self.items)}")
        if not self.cfg.run_limits:
            self.log("RUN LIMITS OFF (--no-run-limits): no full-run estimate check, no refusal, no overrun stop")
        for it in self.items:
            if not (self.cfg.repo / "playground" / it.idea).is_dir():
                self.blocked[it.idea] = "no such playground folder"
                self.log(f"BLOCKED {it.idea}: no such playground folder")
        self.cpu_guard()
        for it in self.items:
            if it.idea in self.blocked:
                continue
            self.drain_b(it.idea)
            for a in self.lane_a[it.idea]:
                if it.idea in self.blocked:
                    self.log(f"SKIP A {it.idea} {a.name}: {self.blocked[it.idea]}")
                    break
                skip = self.skip_reason(a)
                if skip:
                    a.done = True
                    self.log(f"SKIP A {it.idea} {a.name}: {skip}")
                    self.event("skip", a, reason=skip)
                    continue
                if a.kind == "full" and not self.full_allowed(it, a):
                    continue                 # refused before any cooldown: the idea is blocked (not in a plan)
                cool = self.cooldown(it.idea)
                self.drain_b(it.idea)        # normally nothing left; lane A needs its own idea's lane B first
                if it.idea in self.blocked:
                    continue
                self.wait_ac()
                quiet = self.quiet()
                if self.plan:
                    self.run_box(a)
                    if a.kind == "full":
                        self.record(it.idea)
                    continue
                self.cool_clock = None
                self.event("window_start", a)
                self.log(f"WINDOW START {it.idea} {a.name} (NOSP_WAIT_COOLDOWN_S={cool:.0f} NOSP_WAIT_QUIET_S={quiet:.0f})")
                t_window = self.sys.now()
                with self.timed_window(it.idea, a.kind):
                    self.run_box(a, waits=(cool, quiet))
                self.event("window_end", a)
                self.log(f"WINDOW END {it.idea} {a.name}")
                self.hardware_check(it.idea, a.kind, t_window)
                if a.exit != OVERRUN_EXIT:
                    self.pictures_pass(it.idea, a.kind)
                self.last_heavy_end = self.sys.now()
                self.cool_clock = self.last_heavy_end     # lane A cools from here; heavy lane B goes first
                if a.kind == "full" and a.exit == OVERRUN_EXIT:
                    # stopped on overrun: its files are half-written, so no verdict record, no audit, no graduation
                    self.overruns.append((it.idea, a.estimate_min))
                    self.log(f"STOPPED ON OVERRUN {it.idea} full: no record, no audit, no graduation check")
                elif a.kind == "full":
                    self.record(it.idea)
                    self.audit_gate(it.idea, "full")
                    self.graduate_check(it.idea)
                elif a.kind == "quick" and it.idea in self.blocked:
                    self.audit_gate(it.idea, "quick")
        self.cool_clock = None                           # no lane-A run waits any more: nothing is capped
        left = [b for bs in self.lane_b.values() for b in bs if not b.done and b.idea not in self.blocked]
        for b in left:
            self.run_box(b)
        for idea, why in self.blocked.items():
            self.log(f"SUMMARY blocked {idea}: {why}")
        for idea, mode, rundir in self.unchecked:
            self.log(f"SUMMARY pictures unchecked {idea} {mode}: open them and run pictures.py confirm {rundir}")
        for idea, mode, why in self.hardware_invalid:
            self.log(f"SUMMARY hardware INVALID {idea} {mode}: {why}")
        for idea, est in self.overruns:
            self.log(f"SUMMARY stopped on overrun {idea} full (estimate {est:g} min)" if est is not None
                     else f"SUMMARY stopped on overrun {idea} full")
        self.log("DONE")
        return 1 if (self.blocked or self.overruns) else 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("queue", type=Path)
    ap.add_argument("--plan", action="store_true", help="print what would run; run nothing")
    ap.add_argument("--log", type=Path, default=Config.log)
    ap.add_argument("--state", type=Path, default=Config.state)
    ap.add_argument("--temp-limit", type=float, default=47.0)
    ap.add_argument("--poll-s", type=float, default=60.0)
    ap.add_argument("--cooldown-max-min", type=float, default=50.0)
    ap.add_argument("--no-first-cooldown", action="store_true", help="the first lane-A run does not wait to cool")
    ap.add_argument("--ort-threads", type=int, default=3, help="NOSP_ORT_THREADS of the untimed lane-B stages")
    ap.add_argument("--fill-pins", action="store_true", help="fill the pins (pin_config.py, writes configs)")
    ap.add_argument("--measured-args", default="", help="extra run_measured flags for every measured run, space-separated "
                    "(owner item 64: '--thermal-guard --pin-cores 4,5')")
    ap.add_argument("--normal-priority", action="store_true", help="lane-B boxes at normal priority (default: below)")
    ap.add_argument("--cooling-build-jobs", type=int, default=2,
                    help="CMAKE_BUILD_PARALLEL_LEVEL of a build started while lane A cools (0: no cap)")
    ap.add_argument("--heavy-slot-min", type=float, default=10.0,
                    help="minutes after a lane-A run in which heavy lane-B boxes (build, untimed) go first")
    ap.add_argument("--stable-start", action="store_true",
                    help="opt-in: also end a cooldown when the GPU is below --stable-max-c with a flat slope")
    ap.add_argument("--stable-max-c", type=float, default=50.0)
    ap.add_argument("--stable-slope", type=float, default=0.1, help="C per minute, either sign")
    ap.add_argument("--stable-window-min", type=float, default=5.0)
    ap.add_argument("--no-audit-pause", action="store_true",
                    help="write the failure audit report but never pause for the agent audit")
    ap.add_argument("--allow-cpu-network", action="append", default=[], metavar="IDEA",
                    help="let ONE named idea through the CPU network guard (logged as OWNER OVERRIDE); repeatable")
    ap.add_argument("--auto-graduate", action="store_true",
                    help="graduate a clean full-run PASS by itself (graduate_if_clean.py --apply); default: check and log only")
    ap.add_argument("--max-full-min", type=float, default=MAX_FULL_MIN,
                    help="a full run estimated over this many minutes is refused (default 180)")
    ap.add_argument("--overrun-factor", type=float, default=OVERRUN_FACTOR,
                    help="a full run is stopped at this multiple of its estimate (default 1.5)")
    ap.add_argument("--no-pictures", action="store_true",
                    help="skip the untimed pictures pass after each measured window (owner rule 2026-11-21: normally on)")
    ap.add_argument("--no-run-limits", action="store_true",
                    help="owner use only: no full-run estimate check, no refusal, no overrun stop (logged loudly)")
    a = ap.parse_args(argv)
    if not a.max_full_min > 0 or not a.overrun_factor >= 1.0:
        print("lanes: --max-full-min must be above 0 and --overrun-factor at least 1")
        return 2
    try:
        items = parse_queue(a.queue.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"lanes: {e}")
        return 2
    cfg = Config(state=a.state, log=a.log, temp_limit=a.temp_limit, poll_s=a.poll_s,
                 cooldown_max_s=a.cooldown_max_min * 60, first_cooldown=not a.no_first_cooldown,
                 ort_threads=a.ort_threads, fill_pins=a.fill_pins, measured_args=tuple(a.measured_args.split()),
                 below_normal=not a.normal_priority, cooling_build_jobs=a.cooling_build_jobs,
                 heavy_slot_s=a.heavy_slot_min * 60, stable_start=a.stable_start, stable_max_c=a.stable_max_c,
                 stable_slope_c_per_min=a.stable_slope, stable_window_s=a.stable_window_min * 60,
                 audit_pause=not a.no_audit_pause, audit_pending=a.log.parent / "AUDIT_PENDING.json",
                 allow_cpu_network=tuple(a.allow_cpu_network), auto_graduate=a.auto_graduate,
                 pictures=not a.no_pictures, run_limits=not a.no_run_limits, max_full_min=a.max_full_min, overrun_factor=a.overrun_factor)
    return Lanes(items, cfg, plan=a.plan).run()


if __name__ == "__main__":
    raise SystemExit(main())
