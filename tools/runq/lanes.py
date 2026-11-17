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
A quick run is skipped when the idea's code hash (scripts, configs, cpp, run_all.bat, playground/_shared/*.py,
the configs' tool binaries) equals the one of its last quick run.

Queue file: one idea per line, '#' starts a comment. Flags per line:
    --no-quick  --no-full  --quick-only  --no-build  --no-tests  --force-quick  --untimed=source,tool,tree
--plan prints what would run and what would be skipped, and runs nothing. This tool never runs git.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
import shlex
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

REPO = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
VENV_PY = REPO / "tools" / "training" / ".venv" / "Scripts" / "python.exe"
PIN_TOOL = REPO / ".ignore" / "context" / "tools" / "pin_config.py"
QUIET_TOOL = REPO / ".ignore" / "context" / "tools" / "watch_quiet_gpu.ps1"

# stage names that time something or draw on the GPU are never run in lane B
TIMED_WORDS = ("draw", "tim", "score", "summary", "render", "gpu", "bench", "pick")
OK_QUICK_EXITS = (0, 3, 4)       # PASS / INCOMPLETE / FAIL: the wiring ran; 1 ERROR and 2 env missing do not count
SKIP_DIRS = {"__pycache__", ".pytest_cache", "build", "out"}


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
    return [f"{o[0]}: {o[3] if o[3] != 'ok' else 'pin is ' + ('empty' if not o[1] else 'stale')}"
            for o in out if o[3] != "ok" or o[1] != o[2]]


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
            p = subprocess.Popen(box.cmd, cwd=cfg.repo, env=env, stdout=out, stderr=subprocess.STDOUT)
            t0 = last_beat = last_grow = time.time()
            size = 0
            try:
                while p.poll() is None:
                    time.sleep(5)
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
            except KeyboardInterrupt:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
                raise
            return p.returncode

    def capture(self, cmd: List[str], cfg: Config) -> Tuple[int, str]:
        r = subprocess.run(cmd, cwd=cfg.repo, capture_output=True, text=True, encoding="utf-8", errors="replace")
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
        self.lines: List[str] = []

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
        env.update(box.env)
        return env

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
        self.log(f"START {box.lane} {box.idea} {box.name}")
        self.event("start", box)
        t0 = self.sys.now()
        if box.kind == "pins":
            rc = self.check_pins(box)
        else:
            rc = self.sys.run(box, self.env_for(box, waits), self.out_path(box), self.cfg, self.log)
        box.done, box.exit = True, rc
        self.event("end", box, exit=rc)
        self.log(f"END {box.lane} {box.idea} {box.name} exit={rc} seconds={self.sys.now() - t0:.0f}")
        self.after(box, rc)
        return rc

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
    def pending_b(self, first: Optional[str] = None) -> Optional[Box]:
        """The next lane-B box: the given idea's first, then the queue order."""
        order = ([first] if first else []) + [i.idea for i in self.items if i.idea != first]
        for idea in order:
            if idea in self.blocked:
                continue
            for b in self.lane_b[idea]:
                if not b.done:
                    return b
        return None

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
            return 0.0
        deadline = (self.last_heavy_end if self.last_heavy_end is not None else t0) + self.cfg.cooldown_max_s
        if self.plan:
            self.log(f"WOULD WAIT cooldown until the GPU is below {self.cfg.temp_limit:g} C (checked every "
                     f"{self.cfg.poll_s:g} s, at most {self.cfg.cooldown_max_s / 60:g} min); lane B meanwhile")
            while (b := self.pending_b()) is not None:
                self.run_box(b)
            return 0.0
        self.event("cool_start")
        reason = "max time"
        while True:
            temp = self.sys.gpu_temp()
            self.log(f"cooldown check: GPU {temp if temp is not None else '?'} C, "
                     f"{max(0.0, deadline - self.sys.now()) / 60:.1f} min left")
            if temp is not None and temp < self.cfg.temp_limit:
                reason = f"GPU {temp:g} C below {self.cfg.temp_limit:g} C"
                break
            if self.sys.now() >= deadline:
                break
            b = self.pending_b()
            if b is not None:
                self.run_box(b)             # lane B uses the cooldown; the temperature is read again after it
                continue
            self.sys.sleep(min(self.cfg.poll_s, max(0.0, deadline - self.sys.now())))
        waited = self.sys.now() - t0
        self.event("cool_end", seconds=waited)
        self.log(f"WAIT cooldown_s={waited:.0f} ({reason})")
        return waited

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

    # main loop ------------------------------------------------------------------------------------------------
    def run(self) -> int:
        self.log(f"{'PLAN' if self.plan else 'RUN'} {len(self.items)} idea(s): {', '.join(i.idea for i in self.items)}")
        for it in self.items:
            if not (self.cfg.repo / "playground" / it.idea).is_dir():
                self.blocked[it.idea] = "no such playground folder"
                self.log(f"BLOCKED {it.idea}: no such playground folder")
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
                cool = self.cooldown(it.idea)
                self.drain_b(it.idea)        # normally nothing left; lane A needs its own idea's lane B first
                if it.idea in self.blocked:
                    continue
                quiet = self.quiet()
                if self.plan:
                    self.run_box(a)
                    if a.kind == "full":
                        self.record(it.idea)
                    continue
                self.event("window_start", a)
                self.log(f"WINDOW START {it.idea} {a.name} (NOSP_WAIT_COOLDOWN_S={cool:.0f} NOSP_WAIT_QUIET_S={quiet:.0f})")
                self.run_box(a, waits=(cool, quiet))
                self.event("window_end", a)
                self.log(f"WINDOW END {it.idea} {a.name}")
                self.last_heavy_end = self.sys.now()
                if a.kind == "full":
                    self.record(it.idea)
        left = [b for bs in self.lane_b.values() for b in bs if not b.done and b.idea not in self.blocked]
        for b in left:
            self.run_box(b)
        for idea, why in self.blocked.items():
            self.log(f"SUMMARY blocked {idea}: {why}")
        self.log("DONE")
        return 1 if self.blocked else 0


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
    a = ap.parse_args(argv)
    try:
        items = parse_queue(a.queue.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"lanes: {e}")
        return 2
    cfg = Config(state=a.state, log=a.log, temp_limit=a.temp_limit, poll_s=a.poll_s,
                 cooldown_max_s=a.cooldown_max_min * 60, first_cooldown=not a.no_first_cooldown,
                 ort_threads=a.ort_threads, fill_pins=a.fill_pins, measured_args=tuple(a.measured_args.split()))
    return Lanes(items, cfg, plan=a.plan).run()


if __name__ == "__main__":
    raise SystemExit(main())
