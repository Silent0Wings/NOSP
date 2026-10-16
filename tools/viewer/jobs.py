"""
Serial job queue (plan Stage 2 Item 4): one worker thread, every child in its
own process group, stdout+stderr to a ring buffer, the log file and the SSE
subscribers; `<log>.exit` records the exit code so results survive a restart.
Cancel / kill_all use `taskkill /T /F` so no child is left behind. Detached
"open live" windows are tracked separately and closable.
"""
from __future__ import annotations

import collections
import itertools
import os
import queue
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

UTF8_ENV = {"PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
_NEW_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)


def kill_tree(pid: int) -> None:
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True)
    else:  # pragma: no cover - the project runs on Windows
        try:
            os.killpg(pid, 9)
        except OSError:
            pass


@dataclass
class Job:
    id: int
    key: str
    action: str
    argv: List[str]
    cwd: Path
    log_path: Path
    env: Dict[str, str]
    state: str = "queued"           # queued | running | done | failed | cancelled
    exit_code: Optional[int] = None
    started: Optional[float] = None
    proc: Optional[subprocess.Popen] = None
    lines: collections.deque = field(default_factory=lambda: collections.deque(maxlen=5000))
    subscribers: List[queue.Queue] = field(default_factory=list)
    cancel_requested: bool = False

    def public(self) -> dict:
        return {"id": self.id, "key": self.key, "action": self.action, "state": self.state,
                "started": self.started, "exit_code": self.exit_code}


class JobQueue:
    def __init__(self):
        self._q: "queue.Queue[Job]" = queue.Queue()
        self._jobs: Dict[int, Job] = {}
        self._ids = itertools.count(1)
        self._lock = threading.Lock()
        self._live: Dict[int, dict] = {}
        self._stop = False
        self._worker = threading.Thread(target=self._run, name="viewer-jobs", daemon=True)
        self._worker.start()

    # -- API ------------------------------------------------------------------------
    def submit(self, key: str, action: str, spec) -> Job:
        spec.out_dir.mkdir(parents=True, exist_ok=True)
        job = Job(next(self._ids), key, action, [str(a) for a in spec.argv], Path(spec.cwd),
                  spec.out_dir / spec.log_name, {**spec.env})
        with self._lock:
            self._jobs[job.id] = job
        self._q.put(job)
        return job

    def launch_detached(self, key: str, spec) -> int:
        """"Open live": a real window, not queued; listed so it can be closed."""
        spec.out_dir.mkdir(parents=True, exist_ok=True)
        log = open(spec.out_dir / spec.log_name, "w", encoding="utf-8", errors="replace")
        p = subprocess.Popen([str(a) for a in spec.argv], cwd=str(spec.cwd), stdout=log, stderr=subprocess.STDOUT,
                             env={**os.environ, **UTF8_ENV, **spec.env}, creationflags=_NEW_GROUP)
        with self._lock:
            self._live[p.pid] = {"pid": p.pid, "key": key, "proc": p, "started": time.time()}
        return p.pid

    def get(self, job_id: int) -> Optional[Job]:
        return self._jobs.get(job_id)

    def list(self) -> List[dict]:
        with self._lock:
            jobs = [j.public() for j in self._jobs.values()]
            for pid, l in list(self._live.items()):
                if l["proc"].poll() is not None:
                    del self._live[pid]
                    continue
                jobs.append({"id": f"live-{pid}", "key": l["key"], "action": "open_live", "state": "live",
                             "started": l["started"], "exit_code": None, "pid": pid})
        return jobs

    def cancel(self, job_id) -> str:
        if isinstance(job_id, str) and job_id.startswith("live-"):
            pid = int(job_id[5:])
            kill_tree(pid)
            with self._lock:
                self._live.pop(pid, None)
            return "cancelled"
        job = self._jobs.get(int(job_id))
        if job is None:
            raise KeyError(job_id)
        job.cancel_requested = True
        if job.state == "queued":
            job.state = "cancelled"
            self._write_exit(job, "cancelled")
            self._broadcast(job, ("done", {"exit_code": None, "state": "cancelled"}))
        elif job.state == "running" and job.proc is not None:
            kill_tree(job.proc.pid)
        return job.state

    def subscribe(self, job: Job) -> "queue.Queue":
        q: queue.Queue = queue.Queue()
        with self._lock:
            for line in list(job.lines):
                q.put(("log", line))
            if job.state in ("done", "failed", "cancelled"):
                q.put(("done", {"exit_code": job.exit_code, "state": job.state}))
            else:
                job.subscribers.append(q)
        return q

    def kill_all(self) -> None:
        self._stop = True
        with self._lock:
            jobs = list(self._jobs.values())
            live = list(self._live.keys())
        for j in jobs:
            if j.state == "queued":
                j.state = "cancelled"
            elif j.state == "running" and j.proc is not None:
                j.cancel_requested = True
                kill_tree(j.proc.pid)
        for pid in live:
            kill_tree(pid)

    def wait_idle(self, timeout: float = 30.0) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            if all(j.state not in ("queued", "running") for j in self._jobs.values()):
                return True
            time.sleep(0.05)
        return False

    # -- worker ---------------------------------------------------------------------
    def _broadcast(self, job: Job, event) -> None:
        with self._lock:
            subs = list(job.subscribers)
            if event[0] == "done":
                job.subscribers.clear()
        for q in subs:
            q.put(event)

    @staticmethod
    def _write_exit(job: Job, value) -> None:
        Path(str(job.log_path) + ".exit").write_text(f"{value}\n", encoding="utf-8")

    def _run(self) -> None:
        while True:
            job = self._q.get()
            if job.state == "cancelled":
                continue
            if self._stop:
                job.state = "cancelled"
                continue
            job.state, job.started = "running", time.time()
            try:
                job.proc = subprocess.Popen(job.argv, cwd=str(job.cwd), stdout=subprocess.PIPE,
                                            stderr=subprocess.STDOUT, env={**os.environ, **UTF8_ENV, **job.env},
                                            creationflags=_NEW_GROUP)
            except OSError as exc:
                job.state, job.exit_code = "failed", None
                msg = f"cannot start {job.argv[0]}: {exc}"
                job.lines.append(msg)
                job.log_path.write_text(msg + "\n", encoding="utf-8")
                self._write_exit(job, "failed")
                self._broadcast(job, ("log", msg))
                self._broadcast(job, ("done", {"exit_code": None, "state": "failed"}))
                continue
            with open(job.log_path, "w", encoding="utf-8", errors="replace", newline="\n") as log:
                assert job.proc.stdout is not None
                for raw in job.proc.stdout:
                    line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                    job.lines.append(line)
                    log.write(line + "\n")
                    log.flush()
                    self._broadcast(job, ("log", line))
            code = job.proc.wait()
            if job.cancel_requested:
                job.state, job.exit_code = "cancelled", None
                self._write_exit(job, "cancelled")
            else:
                job.state, job.exit_code = "done", code
                self._write_exit(job, code)
            self._broadcast(job, ("done", {"exit_code": job.exit_code, "state": job.state}))
