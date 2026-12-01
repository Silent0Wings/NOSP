"""
SANDBOXED session runner of the app's interactive mode: train one winning idea on the user's own mesh, outside the repository.

    tools/training/.venv/Scripts/python.exe -I tools/sessions_sandbox/train_session.py --sandbox-session \
        --idea 09 --mesh my.obj [--out <root>/<stamp>_09_my] [--seeds 1337] [--quick]

This is the copy of tools/sessions/train_session.py (and of its adapters, ideas/) that the app calls. It differs only in
the guard (sandbox_guard.py): it refuses to run without --sandbox-session; the sessions root <root> is fixed to
%LOCALAPPDATA%/NOSP/sessions (outside the repository); --out must be a folder directly inside that root, --base-session
and --sessions-dir must be inside it; every child tool runs with its working directory, TEMP and TMP inside the session
folder, and a child whose output argument points outside the session is not started; an audit hook refuses every write
into the repository (the recorded runs of winning_ideas/ and playground/ included) or into another session, and a refused
write ends the session as failed. No bytecode is written next to the winners' scripts. The adapters in ideas/ are kept
byte-identical to tools/sessions/ideas/ (tests/test_sessions.py checks it).

Ideas: 09, 59 (recursive split predictor), 47, 61 (hybrid root split), 56 (split classifier), 75 (root split index),
149 (GPU-resident visibility network), and the ideas that build on a session of another idea or on none:
160, 165 (149's network with the onion cache), 62 (56's classifier on re-jittered rays), 81 (75's pick timed), 14 (per-view
structure choice, no training). 160, 165, 62 and 81 copy the files of a finished session of their base idea on the same mesh
(newest, or --base-session); with none, the base idea's own stages run first inside the same session.

The session folder is the contract with the app:
    session.json   idea, mesh source + sha256, triangles, settings, device, start/end, per-stage seconds, status, files
    mesh.obj       copy of the chosen mesh
    progress.json  stage, index, count, percent, last log line (rewritten at every stage and every log change)
    log.txt        everything the stages and the tools printed
    <outputs>      the idea's files, in the same relative layout as winning_ideas/_output/<idea>/full/

Status: running | done | failed | cancelled. Cancel = CTRL_BREAK_EVENT / SIGBREAK / SIGTERM / Ctrl+C to this process: the
child tools are stopped (process tree), status becomes cancelled. A hard TerminateProcess cannot be caught: the Windows job
object below still ends the children, but session.json then stays "running" (the app marks it cancelled itself).

Time limits: a child tool is stopped when it passes its own limit (Session.run), and an in-process stage (the stages flagged
watch in ideas/common.py Stage: 180, 183, 212, 205) is watched by a StageWatchdog: twice its estimate, then the session is
written failed with "stage <name> exceeded its time limit" and the runner ends after stopping its children.

Training and every network stage run on the GPU (playground/_shared/gpu_train.py resolve_device, imported, never copied):
no CPU fallback. The winners' own scripts and tools are only read and called, never edited.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
BIN = REPO / "build" / "bin"
TRAINING = REPO / "tools" / "training"
SHARED = REPO / "playground" / "_shared"
WINNERS = REPO / "winning_ideas"
PYRUN = HERE / "pyrun.py"
SESSIONS: Path = Path()  # set by main(): G.sessions_root(), %LOCALAPPDATA%\\NOSP\\sessions
IDEAS = ("09", "59", "47", "61", "56", "75", "149", "160", "165", "62", "81", "14", "157", "146", "162", "145", "147", "125", "168", "174", "169", "171", "175", "164", "180", "183", "212", "205", "222", "223", "220", "232", "231", "238", "190", "191", "209", "211", "213")

EXIT_DONE, EXIT_FAILED, EXIT_USAGE, EXIT_CANCELLED = 0, 1, 2, 3

sys.dont_write_bytecode = True  # no __pycache__ next to the winners' scripts this runner imports
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import sandbox_guard as G  # noqa: E402
from ideas.common import Cancelled, Stage, StageFailed, mesh_name_of  # noqa: E402


def now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def count_triangles(path: Path) -> int:
    """Faces of an OBJ, fan-triangulated (a face with n corners is n - 2 triangles). A splat scene (.ksplat, idea 220)
    has no triangles and is binary: it is not read here."""
    if str(path).lower().endswith(".ksplat"):
        return 0
    total = 0
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("f ") or line.startswith("f\t"):
                total += max(0, len(line.split()) - 3)
    return total


def write_json_atomic(path: Path, obj: Any) -> None:
    # one temporary name per thread: the main thread and the watchdog's timer thread may write the same file
    tmp = path.with_name(f"{path.name}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(obj, indent=2, default=str), encoding="utf-8")
    for attempt in range(20):  # a reader (the app) may hold the file open for a moment on Windows
        try:
            os.replace(tmp, path)
            return
        except OSError:
            time.sleep(0.05)
    path.write_text(json.dumps(obj, indent=2, default=str), encoding="utf-8")
    tmp.unlink(missing_ok=True)  # the fallback wrote the file itself: the temporary name is not needed any more


# -- windows job object: the children die with the runner -----------------------------------------------

_JOB_HANDLE = None


def _bind_children_to_runner() -> bool:
    global _JOB_HANDLE
    if os.name != "nt":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        class _IoCounters(ctypes.Structure):
            _fields_ = [(n, ctypes.c_ulonglong) for n in ("a", "b", "c", "d", "e", "f")]

        class _Basic(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class _Extended(ctypes.Structure):
            _fields_ = [("Basic", _Basic), ("Io", _IoCounters), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        job = k32.CreateJobObjectW(None, None)
        if not job:
            return False
        info = _Extended()
        info.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):
            return False
        if not k32.AssignProcessToJobObject(job, k32.GetCurrentProcess()):
            return False
        _JOB_HANDLE = job
        return True
    except Exception:
        return False


# -- stage watchdog -----------------------------------------------------------------------------------------

def stage_fail_text(stage_name: str) -> str:
    """The session's error text when a stage passes its time limit (session.json: status failed)."""
    return f"stage {stage_name} exceeded its time limit"


class StageWatchdog:
    """Calls `on_expire` once when `limit_s` seconds pass without `cancel()`. A timer thread: it fires even while the stage
    is inside a native call (a torch kernel), which a check in the stage's own loop cannot reach. Used for the stages that run
    in this process (a stage with a child tool is timed by that child's own limit, in Session.run)."""

    def __init__(self, limit_s: float, on_expire: Callable[[], None]):
        self.limit_s = float(limit_s)
        self._on_expire = on_expire
        self._lock = threading.Lock()
        self._done = False
        self._fired = False
        self._timer = threading.Timer(self.limit_s, self._fire)
        self._timer.daemon = True

    def start(self) -> "StageWatchdog":
        self._timer.start()
        return self

    def cancel(self) -> bool:
        """Stops the timer. Returns True when it had already fired (its expiry is then under way)."""
        with self._lock:
            fired = self._fired
            self._done = True
        self._timer.cancel()
        return fired

    def _fire(self) -> None:
        with self._lock:
            if self._done:
                return
            self._done = True
            self._fired = True
        self._on_expire()


# -- the session --------------------------------------------------------------------------------------------

class Session:
    """State of one run: the folder, the log, the progress file, the child processes and the cancel flag."""

    def __init__(self, idea: str, out: Path, mesh_src: Path, settings: Dict[str, Any], device: Dict[str, Any]):
        self.idea = idea
        self.out = out
        self.mesh_src = mesh_src
        self.mesh = out / "mesh.obj"
        self.settings = settings
        self.device = device
        self.stage_names: List[str] = []
        self.stage_index = 0
        self.stage_name = ""
        self.stage_fraction = 0.0
        self.last_line = ""
        self.stage_seconds: Dict[str, float] = {}
        self.status = "running"
        self.error: Optional[str] = None
        self.started = now_iso()
        self.ended: Optional[str] = None
        self.cancelled = False
        self.expired: Optional[str] = None  # the stage name when the watchdog expired it (kept as the failure reason)
        self.children: List[subprocess.Popen] = []
        self._log_lock = threading.Lock()
        self._progress_lock = threading.Lock()
        self._last_progress_write = 0.0
        self.log_file = open(out / "log.txt", "a", encoding="utf-8", errors="replace", buffering=1)
        self.info: Dict[str, Any] = {}
        self.expected: List[str] = []
        self._expiry_waited = False

    # logging -------------------------------------------------------------------------------------------------
    def log(self, text: str) -> None:
        with self._log_lock:
            self.log_file.write(text.rstrip("\n") + "\n")
        line = text.strip()
        if line:
            self.last_line = line[-300:]
            if time.time() - self._last_progress_write > 0.5:
                self.write_progress()

    def stage_dir(self, name: str) -> Path:
        d = self.out / name
        d.mkdir(parents=True, exist_ok=True)
        return d

    # progress ------------------------------------------------------------------------------------------------
    def percent(self) -> float:
        count = max(1, len(self.stage_names))
        if self.status == "done":
            return 100.0
        return round(100.0 * (self.stage_index + min(max(self.stage_fraction, 0.0), 1.0)) / count, 1)

    def write_progress(self) -> None:
        with self._progress_lock:
            self._last_progress_write = time.time()
            write_json_atomic(self.out / "progress.json", {
                "stage": self.stage_name, "index": self.stage_index, "count": len(self.stage_names),
                "percent": self.percent(), "last_line": self.last_line, "status": self.status,
                "updated": now_iso()})

    def set_fraction(self, fraction: float) -> None:
        """Position inside the running stage, 0..1 (a stage that knows its own loop calls this)."""
        self.stage_fraction = fraction
        if time.time() - self._last_progress_write > 0.5:
            self.write_progress()

    def check_cancel(self) -> None:
        if self.cancelled:
            raise Cancelled()

    # session.json --------------------------------------------------------------------------------------------
    def existing_files(self) -> List[str]:
        return [rel for rel in self.expected if (self.out / rel).is_file()]

    def write_session(self) -> None:
        write_json_atomic(self.out / "session.json", {
            "schema": 1, "idea": self.idea, "mesh_source": str(self.mesh_src), "mesh_name": mesh_name_of(self.mesh_src),
            "mesh_sha256": self.info.get("mesh_sha256"), "triangles": self.info.get("triangles"),
            "settings": self.settings, "device": self.device, "started": self.started, "ended": self.ended,
            "stage_seconds": self.stage_seconds, "stages": self.stage_names, "status": self.status,
            "error": self.error, "files": self.existing_files(), "files_expected": self.expected,
            "summary": self.info.get("summary", []),
            "runner": "tools/sessions/train_session.py"})

    # child processes -----------------------------------------------------------------------------------------
    def kill_children(self) -> None:
        for proc in list(self.children):
            if proc.poll() is None:
                if os.name == "nt":
                    try:
                        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=10)
                    except subprocess.TimeoutExpired:
                        pass  # a stuck taskkill must not hold the expiry: expire's last-resort timer ends the process
                else:
                    proc.kill()

    def expire(self, stage_name: str, limit_s: float) -> None:
        """The watchdog's timer thread calls this when an in-process stage passes its limit: the child tools are stopped, the
        session is written as failed, and the runner ends with EXIT_FAILED (os._exit: the stage may be inside a native call
        that no exception can reach). The state files are written here because the main thread's own `finally` does not run."""
        last_resort = threading.Timer(30.0, os._exit, [EXIT_FAILED])  # if the steps below hang, the process still ends
        last_resort.daemon = True
        last_resort.start()
        msg = stage_fail_text(stage_name)
        # the flag and the reason first: the main thread (whose child was just killed) keeps this reason
        self.expired = stage_name
        self.status, self.error, self.ended = "failed", msg, now_iso()
        try:
            self.kill_children()
            self.last_line = msg
            self.log(f"failed: {msg} (limit {limit_s:.0f} s, twice the stage's estimate)")
            self.write_progress()
            self.write_session()
            self.log_file.close()
            shutil.rmtree(self.out / G.TMP_NAME, ignore_errors=True)
            for leftover in self.out.glob("*.tmp"):  # temporary files of a write_json_atomic the kill cut short
                if leftover.is_file():
                    leftover.unlink(missing_ok=True)
        except BaseException:  # noqa: BLE001 - the state is written or the main thread has closed the log: exit anyway
            pass
        finally:
            last_resort.cancel()
            os._exit(EXIT_FAILED)

    def wait_for_expiry(self, seconds: float = 60.0) -> None:
        """The main thread's wait when the watchdog has expired the stage: its timer thread ends the process (os._exit) within
        moments, so the main thread writes nothing more and does not close the log under it. Waits once: the fired path and the
        run's finally both call it, and the second call returns at once."""
        if self._expiry_waited:
            return
        self._expiry_waited = True
        threading.Event().wait(seconds)

    def run(self, cmd: Sequence[Any], *, ok_codes: Sequence[int] = (0,), cwd: Optional[Path] = None,
            env: Optional[Dict[str, str]] = None, timeout: Optional[float] = None) -> str:
        """Run a tool, stream its output into log.txt and the progress line; returns the captured output."""
        cmd = [str(c) for c in cmd]
        self.log("$ " + " ".join(f'"{c}"' if " " in c else c for c in cmd))
        G.check_command(cmd, self.out)  # an output outside the session folder: the tool is not started
        if cwd is not None and not G.inside(cwd, self.out):
            raise G.SandboxRefused(f"refused to start {Path(cmd[0]).name} in {cwd}: outside the session folder")
        cwd = cwd or self.out
        sandbox = G.child_env(self.out, SESSIONS)
        child_env = dict(sandbox)
        child_env.update({"PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"})
        child_env.update(env or {})
        for key in ("TEMP", "TMP", "TMPDIR", G.ENV_SESSION, G.ENV_ROOT, "PYTHONDONTWRITEBYTECODE"):
            child_env[key] = sandbox[key]  # a stage cannot widen the sandbox through `env`
        flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
        t0 = time.time()
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=str(cwd) if cwd else None,
                                    env=child_env, creationflags=flags, text=True, encoding="utf-8", errors="replace", bufsize=1)
        except OSError as exc:
            raise StageFailed(f"cannot launch {cmd[0]}: {exc}") from exc
        self.children.append(proc)
        captured: List[str] = []

        def pump() -> None:
            assert proc.stdout is not None
            for line in proc.stdout:
                captured.append(line)
                self.log(line)

        reader = threading.Thread(target=pump, daemon=True)
        reader.start()
        try:
            while proc.poll() is None:
                self.check_cancel()
                if timeout is not None and time.time() - t0 > timeout:
                    self.kill_children()
                    raise StageFailed(f"{Path(cmd[0]).name} passed its time limit of {timeout:.0f} s (twice its estimate); "
                                      "it was stopped")
                time.sleep(0.2)
        finally:
            if proc.poll() is None:
                self.kill_children()
            reader.join(timeout=5)
            if proc in self.children:
                self.children.remove(proc)
        self.log(f"  -> exit {proc.returncode} ({time.time() - t0:.1f}s)")
        if proc.returncode not in ok_codes:
            tail = "".join(captured).strip().splitlines()[-3:]
            raise StageFailed(f"command failed with exit {proc.returncode}: {Path(cmd[0]).name} ... {' | '.join(tail)}")
        return "".join(captured)

    def run_python(self, script: Path, *args: Any, ok_codes: Sequence[int] = (0,)) -> str:
        """A repo script in this interpreter (-I), with its own folder on sys.path (pyrun.py does that: -I drops it)."""
        return self.run([sys.executable, "-I", PYRUN, script, *args], ok_codes=ok_codes)


# -- runner -------------------------------------------------------------------------------------------------

def load_idea_module(idea: str):
    if idea in ("09", "59"):
        from ideas import x09 as mod
    elif idea in ("47", "61"):
        from ideas import x47 as mod
    elif idea == "56":
        from ideas import x56 as mod
    elif idea == "75":
        from ideas import x75 as mod
    elif idea == "149":
        from ideas import x149 as mod
    elif idea in ("160", "165"):
        from ideas import x160 as mod
    elif idea == "62":
        from ideas import x62 as mod
    elif idea in ("81", "191"):
        from ideas import x81 as mod   # 191 is 81 timed again in the fast power mode: the same adapter and base-session rule
    elif idea == "14":
        from ideas import x14 as mod
    elif idea == "157":
        from ideas import x157 as mod
    elif idea in ("146", "162"):
        from ideas import x146 as mod
    elif idea in ("145", "147"):
        from ideas import x145 as mod
    elif idea == "125":
        from ideas import x125 as mod
    elif idea in ("168", "174"):
        from ideas import x168 as mod
    elif idea == "169":
        from ideas import x169 as mod
    elif idea in ("171", "175"):
        from ideas import x171 as mod
    elif idea == "164":
        from ideas import x164 as mod
    elif idea == "180":
        from ideas import x160 as mod   # 180 is a mode of the 160 adapter (winner 180's two-layer rule on 160's cache)
    elif idea in ("183", "190"):
        from ideas import x183 as mod   # 190 is 183 timed again in the fast power mode: the same curved field
    elif idea in ("212", "209", "211"):
        from ideas import x212 as mod   # 209 and 211 are 212's training and batched call (timed, median frames)
    elif idea == "213":
        from ideas import x213 as mod   # 213: a mixed scene of finished 212 meshes (ideas/x213.py, written by another worker)
    elif idea == "205":
        from ideas import x205 as mod
    elif idea == "222":
        from ideas import x222 as mod
    elif idea == "223":
        from ideas import x223 as mod
    elif idea == "220":
        from ideas import x220 as mod
    elif idea == "232":
        from ideas import x232 as mod   # winner 232 on one splat scene (CPU renders by idea 230's tool)
    elif idea == "231":
        from ideas import x231 as mod   # winner 231 on one splat scene (its own tool and policy code; network on the GPU)
    elif idea == "238":
        from ideas import x238 as mod   # winner 238: winner 232's session at a 28 dB floor
    else:
        raise ValueError(f"idea {idea!r} is not trainable on one mesh here; choose one of {', '.join(IDEAS)}")
    return mod


def default_out(idea: str, mesh: Path) -> Path:
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    return SESSIONS / f"{stamp}_{idea}_{mesh_name_of(mesh)}"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Train a winning idea on your own mesh and keep it as a session (sandboxed).")
    p.add_argument(G.SANDBOX_FLAG, dest="sandbox_session", action="store_true",
                   help="required: confirms the run is a sandboxed interactive session (outputs only inside its own folder)")
    p.add_argument("--idea", required=True, choices=IDEAS + ("all",), help="an idea; all: only with --estimate, every idea at once")
    p.add_argument("--mesh", required=True, help="OBJ file (.obj or .obj.txt)")
    p.add_argument("--out", default=None,
                   help="session folder directly inside %%LOCALAPPDATA%%/NOSP/sessions (default <root>/<YYYYMMDD-HHMMSS>_<idea>_<mesh>)")
    p.add_argument("--seeds", default=None, help="comma-separated training seeds (default 1337; 56 uses its recorded 1337,7,42)")
    p.add_argument("--quick", action="store_true", help="the winners' smoke sizes: minutes, not a real model")
    p.add_argument("--base-session", default=None,
                   help="160, 165, 62, 81, 191: the finished session of the base idea to reuse (default: the newest on this mesh)")
    p.add_argument("--sessions-dir", default=None, help="where base sessions are looked for, inside the sessions root (default the root)")
    p.add_argument("--anchors", type=int, default=None, help="165: stored answers K of the onion cache, 1 to 64 (default 4)")
    p.add_argument("--zone-deg", type=float, default=None, help="165: zone of a stored answer in degrees, above 0 to 8 (default 4)")
    p.add_argument("--lights", type=int, default=None,
                   help="164: number of point lights (default 128; the app's table limit of 512 MB holds about 140)")
    p.add_argument("--estimate", action="store_true",
                   help='print {"stages": [{"name", "seconds"}], "total_seconds"} for this idea on this mesh and exit')
    p.add_argument("--triangles", type=int, default=None,
                   help="with --estimate: the mesh's triangle count when the caller already has it (the file is not read)")
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    global SESSIONS
    args = build_parser().parse_args(argv)
    if not args.sandbox_session:
        print(f"refused: this runner writes sessions only when called with {G.SANDBOX_FLAG} (the app passes it); "
              "use tools/sessions/train_session.py for a direct run", file=sys.stderr)
        return EXIT_USAGE
    try:
        SESSIONS = G.sessions_root()
        if args.base_session:
            args.base_session = str(G.check_inside_root(Path(args.base_session), SESSIONS, "--base-session"))
        sessions_dir = G.check_inside_root(Path(args.sessions_dir), SESSIONS, "--sessions-dir") if args.sessions_dir else SESSIONS
        out_arg = Path(args.out) if args.out else None
        if out_arg is not None and not out_arg.is_absolute():
            out_arg = SESSIONS / out_arg  # a relative --out is a folder name inside the root
        out_checked = G.check_out(out_arg, SESSIONS) if out_arg is not None else None
    except G.SandboxRefused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return EXIT_USAGE
    if args.idea == "all" and not args.estimate:
        print("--idea all is only for --estimate", file=sys.stderr)
        return EXIT_USAGE
    mesh_src = Path(args.mesh).resolve()
    if not mesh_src.is_file():
        print(f"mesh not found: {mesh_src}", file=sys.stderr)
        return EXIT_USAGE
    if args.estimate:
        G.install_hook(SESSIONS / "_estimate_writes_nothing", SESSIONS)  # an estimate only reads
        import estimate as est
        tris = args.triangles if args.triangles and args.triangles > 0 else count_triangles(mesh_src)
        if args.idea == "all":
            print(json.dumps(est.estimate_all(list(IDEAS), load_idea_module, args, mesh_src, tris, sessions_dir)))
            return EXIT_DONE
        mod = load_idea_module(args.idea)
        settings = mod.settings(args.idea, args.quick, None)
        try:
            if hasattr(mod, "configure"):
                mod.configure(settings, args.idea, args, mesh_src, sessions_dir)
        except StageFailed as exc:
            print(str(exc), file=sys.stderr)
            return EXIT_USAGE
        print(json.dumps(est.estimate(args.idea, args.quick, tris, settings, sessions_dir)))
        return EXIT_DONE
    out = out_checked if out_checked is not None else G.check_out(default_out(args.idea, mesh_src), SESSIONS)
    if out.exists() and any(out.iterdir()):
        print(f"{out} already exists and is not empty; refusing to write a session into it", file=sys.stderr)
        return EXIT_USAGE
    out.mkdir(parents=True, exist_ok=True)
    # From here on the runner and its children write only inside `out`: working directory, temp folder, audit hook.
    import tempfile

    tmp = out / G.TMP_NAME
    tmp.mkdir(exist_ok=True)
    for key in ("TEMP", "TMP", "TMPDIR"):
        os.environ[key] = str(tmp)
    tempfile.tempdir = str(tmp)
    os.chdir(out)
    G.install_hook(out, SESSIONS)

    mod = load_idea_module(args.idea)
    seeds = None
    if args.seeds:
        try:
            seeds = [int(s) for s in args.seeds.split(",") if s.strip()]
        except ValueError:
            print("--seeds must be comma-separated integers", file=sys.stderr)
            return EXIT_USAGE
    settings = mod.settings(args.idea, args.quick, seeds)
    try:
        if hasattr(mod, "configure"):
            mod.configure(settings, args.idea, args, mesh_src, sessions_dir)
    except StageFailed as exc:
        print(str(exc), file=sys.stderr)
        shutil.rmtree(out, ignore_errors=True)
        return EXIT_USAGE

    sess = Session(args.idea, out, mesh_src, settings, {})
    _bind_children_to_runner()

    def on_signal(signum, _frame):
        sess.cancelled = True
        sess.kill_children()
        raise Cancelled()

    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), on_signal)

    code = EXIT_FAILED
    try:
        shutil.copyfile(mesh_src, sess.mesh)
        sess.info["mesh_sha256"] = sha256_file(sess.mesh)
        sess.info["triangles"] = count_triangles(sess.mesh)
        stages = mod.stages(args.idea, settings)
        sess.stage_names = [s.name for s in stages]
        sess.expected = mod.expected_files(args.idea, sess)
        sess.stage_name = "device check"
        sess.write_session()
        sess.write_progress()
        sess.log(f"session {out.name}: idea {args.idea}, mesh {mesh_src.name} ({sess.info['triangles']} triangles), "
                 f"{'quick' if args.quick else 'full'} settings {json.dumps(settings)}")

        # GPU only, no CPU fallback: resolve_device raises without CUDA (and the env switch that allows the CPU is cleared).
        os.environ.pop("NOSP_ALLOW_CPU_TRAIN", None)
        sys.path.insert(0, str(SHARED))
        from gpu_train import resolve_device  # type: ignore

        sess.device = resolve_device("cuda")
        sess.log(f"device: {sess.device['device']} ({sess.device['device_name']}), {sess.device['torch_build']}")
        if sess.device["device"] != "cuda":
            raise StageFailed("training needs the GPU; no CPU fallback")
        sess.write_session()

        for index, stage in enumerate(stages):
            sess.stage_index, sess.stage_name, sess.stage_fraction = index, stage.name, 0.0
            sess.log(f"==== stage {index + 1}/{len(stages)}: {stage.name} ====")
            sess.write_progress()
            t0 = time.time()
            dog = None
            if getattr(stage, "watch", False):   # an in-process stage: its limit is the estimate's (twice), see StageWatchdog
                import estimate as est  # the runner's estimate module (HERE is on sys.path)
                limit = est.timeout_of(args.idea, stage.name, bool(settings.get("quick")),
                                       int(sess.info.get("triangles", 0)), settings)
                dog = StageWatchdog(limit, lambda n=stage.name, lim=limit: sess.expire(n, lim)).start()
            try:
                stage.fn(sess)
            finally:
                fired = dog.cancel() if dog is not None else False
                sess.stage_seconds[stage.name] = round(time.time() - t0, 2)
            if fired:  # the watchdog fired as the stage ended: its expiry ends the process; nothing more is written here
                sess.wait_for_expiry()
                return EXIT_FAILED
            sess.stage_fraction = 1.0
            sess.stage_index = index + 1
            sess.write_progress()
            sess.write_session()
        if G.REFUSED:
            raise StageFailed(f"{len(G.REFUSED)} write(s) outside the session folder were refused, e.g. {G.REFUSED[0]}")
        missing = [rel for rel in sess.expected if not (out / rel).is_file()]
        if missing:
            raise StageFailed("expected output files are missing: " + ", ".join(missing))
        sess.status, code = "done", EXIT_DONE
        sess.stage_index = len(stages)
        sess.stage_name = "done"
        sess.last_line = "done"
    except Cancelled:
        if sess.expired is None:  # an expiry in progress keeps its own reason and status
            sess.status, sess.error = "cancelled", "cancelled by the user"
        code = EXIT_CANCELLED
        sess.kill_children()
        sess.log("cancelled")
    except BaseException as exc:  # noqa: BLE001 - every failure must end in a written status
        sess.status, code = "failed", EXIT_FAILED
        if sess.expired is None:  # a watchdog expiry keeps its own reason (its child's failure is a consequence)
            sess.error = f"{type(exc).__name__}: {exc}"
            if G.REFUSED and "refused" not in sess.error:
                sess.error += f" (and {len(G.REFUSED)} write(s) outside the session were refused, e.g. {G.REFUSED[0]})"
        sess.kill_children()
        sess.log(traceback.format_exc())
    finally:
        if sess.expired is not None:
            sess.wait_for_expiry()  # the timer thread writes the state and ends the process; the log stays open for it
        sess.ended = now_iso()
        sess.kill_children()
        if sess.status == "running":
            sess.status, sess.error, code = "failed", sess.error or "ended without a result", EXIT_FAILED
        sess.last_line = sess.error if sess.status in ("failed", "cancelled") and sess.error else sess.last_line
        try:
            sess.write_progress()
            sess.write_session()
        finally:
            sess.log_file.close()
            shutil.rmtree(tmp, ignore_errors=True)  # the children's temp files
    return code


if __name__ == "__main__":
    sys.exit(main())
