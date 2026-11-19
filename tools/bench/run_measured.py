#!/usr/bin/env python3
"""Run a measured command under the hardware preflight, with load sampled during
the run (.ignore/HARDWARE_ENVIRONMENT_WARNING.md).

Python 3, STDLIB ONLY. Windows.

    python tools/bench/run_measured.py --record-dir DIR [--record-prefix NAME]
        [--baseline-machine ID] [--expect-gpu TEXT] [--max-cpu-load PCT]
        [--sample-interval S] [--sampler {powershell,ctypes}] [--allow-preflight-fail]
        [--record-only] [--no-gpu-samples] [--thermal-guard [--thermal-limit C] [--thermal-resume C]
        [--thermal-poll S]] [--pin-cores LIST] -- COMMAND ARGS...
    python tools/bench/run_measured.py [options] [--rerun-timed-only] --playground IDEA_DIR [run_all.bat args...]

1. Preflight (P1-P4, P6 of preflight.py) BEFORE launching. A FAIL writes
   DIR/NAME.PREFLIGHT_FAILED and exits 4 without launching.
2. The command runs; FOREIGN CPU load (everything outside this wrapper's own
   process tree) is sampled every --sample-interval seconds (default 120) and
   once after the command exits. --sampler powershell (default) spawns PowerShell per
   sample (~2.5 s of one core); --sampler ctypes (tools/bench/load_sampler.py) reads the
   same numbers through GetSystemTimes / Toolhelp in a few milliseconds.
3. Any sample above the machine's limit makes the run's numbers INVALID: the
   record says so, DIR/NAME.LOAD_INVALID is written, and the wrapper exits 6.
   A clean run returns the command's own exit code.
   A command that could not be launched measured nothing: the status says NOT MEASURED,
   DIR/NAME.LAUNCH_FAILED is written, and the wrapper exits 3 (with --record-only too).
Records: DIR/NAME.md and DIR/NAME.json (machine facts, checks before, load
samples during, the command, its exit code, NVIDIA state before / after and the
"P6 thermal (after run)" row, check_after).
The after-run NVIDIA reading is taken right after the command exits, before the
end load sample. The GPU may already be idle by then: an idle reading does not
judge the SW power cap bit, and the P6 (after run) row says "not judged" for it.
Other slowdown bits still WARN.
Marker files exist so a caller can detect a FAIL even when an exit code is lost
(cmd /c without call).

--record-only: never block and never change the exit code; FAILs are recorded
(and the markers written). This is the default for --playground: most playground
verdicts are deterministic counters that load cannot change, so the record is
evidence, not a gate; pass --enforce to gate a timing-based idea.

--playground IDEA_DIR runs IDEA_DIR\\run_all.bat with the remaining arguments and
records into playground/_output/<idea>/<quick|full>/hardware_run.{md,json}, next
to verdict.json. Nothing under playground/_shared/ or the idea's code changes,
so shared_sha256 / flow_sha256 and every recorded verdict stay valid.

Owner decision 61 (2026-11-16); every addition below is off or record-only by default:
- GPU per load sample: each load sample also carries one GPU reading (temperature, throttle reasons, SM clock), read
  in-process through NVML (ctypes on the driver's nvml.dll, no pip package; 2026-11-16) and, when NVML is
  unavailable, through nvidia-smi (playground/_shared/thermal.py); each reading says its "source" and the record's
  "gpu_readings" says which source was used. A sample under thermal slowdown (bits 0x20 / 0x40) marks the run in the record
  ("THERMAL SLOWDOWN seen"); it does not make the run INVALID and does not change the exit code. --no-gpu-samples
  turns the readings off.
- --thermal-guard [--thermal-limit C] [--thermal-resume C] [--thermal-poll S]: sets NOSP_THERMAL_GUARD and friends for
  the command, so the pipeline (and a flow, between meshes) pauses while the GPU is at or above the limit (default
  78 C) and resumes below the resume temperature (default 47 C). The pauses are logged to NAME.thermal.jsonl and
  copied into the record; a load sample taken during a pause is recorded but never counts as foreign load. A paused
  run is not INVALID by itself.
- Wall-clock boxes: start / end UTC and seconds of the preflight, each load sample, the command and the record write
  ("wallclock" in NAME.json; each sample has sample_start_utc / sample_end_utc / sample_s). NOSP_WAIT_COOLDOWN_S and
  NOSP_WAIT_QUIET_S, when the launcher sets them, are copied in ("launcher_waits").
- --pin-cores LIST (e.g. "2,3" or "2-5"), Windows: the command and every process it starts run in a job object with
  that CPU affinity and the HIGH priority class; this wrapper (and so the load sampler) moves to the other cores.
- --rerun-timed-only (with --playground): when the idea's last hardware record of that mode is INVALID, re-runs only
  the timed stages (run_flow.py --from <first timed stage>; the flow's --describe-gate names them; every untimed
  stage resumes) and replaces the record, which keeps the old status under "rerun_of".

Exit codes: the command's own code on a clean run (or with --record-only);
4 preflight FAIL (nothing launched); 6 the run was measured under foreign load;
3 bad usage / preflight could not run / the command could not be launched.
"""

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import preflight  # noqa: E402  (same folder; stdlib only)

_SHARED = preflight.REPO / "playground" / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))
import thermal  # noqa: E402  (playground/_shared/thermal.py; stdlib only)

EXIT_PREFLIGHT_FAIL = 4
EXIT_LOAD_INVALID = 6
EXIT_LAUNCH_FAILED = 3


def _utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _utc_of(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat(timespec="milliseconds")


def box(t0, t1):
    """One wall-clock box: start / end UTC and seconds."""
    return {"start_utc": _utc_of(t0), "end_utc": _utc_of(t1), "seconds": round(t1 - t0, 3)}


def playground_target(idea, rest):
    idea = Path(idea).resolve()
    bat = idea / "run_all.bat"
    if not bat.is_file():
        raise ValueError(f"{bat} not found")
    mode = "quick" if "--quick" in rest else "full"
    record_dir = preflight.REPO / "playground" / "_output" / idea.name / mode
    # `call` keeps run_all.bat's exit code through cmd /c.
    return ["cmd", "/c", "call", str(bat), *rest], record_dir


WAIT_ENV = {"cooldown_s": "NOSP_WAIT_COOLDOWN_S", "quiet_s": "NOSP_WAIT_QUIET_S"}


def launcher_waits(environ=os.environ):
    """The launcher's cooldown and quiet-wait seconds (NOSP_WAIT_COOLDOWN_S, NOSP_WAIT_QUIET_S), the ones set."""
    out = {}
    for key, name in WAIT_ENV.items():
        text = str(environ.get(name, "")).strip()
        if text:
            try:
                out[key] = float(text)
            except ValueError:
                out[key] = text
    return out


def instrument_monitor(monitor, gpu_read=None, clock=time.time):
    """Wraps the monitor's per-sample call so each sample also records its own wall-clock box and (gpu_read given)
    one GPU reading. A monitor without _take (a test stub) is left alone."""
    take = getattr(monitor, "_take", None)
    if take is None:
        return monitor

    def _take(label):
        n = len(monitor.samples)
        t0 = clock()
        take(label)
        t1 = clock()
        if len(monitor.samples) > n:
            s = monitor.samples[-1]
            s.update(sample_start_utc=_utc_of(t0), sample_end_utc=_utc_of(t1), sample_s=round(t1 - t0, 3))
            if gpu_read is not None:
                try:
                    s["gpu"] = gpu_read()
                except Exception as e:  # noqa: BLE001 -- a GPU reading must not lose the load sample
                    s["gpu"] = None
                    monitor.errors.append(f"{label}: GPU reading failed: {e}")

    monitor._take = _take
    return monitor


def mark_samples(samples, pauses, end_time=None):
    """Sets `paused` on every load sample that overlaps a thermal pause. Returns (counted samples, thermal-slowdown
    samples): the samples the foreign-load check reads (the ones not paused), and the samples whose GPU reading shows
    thermal slowdown (bits 0x20 / 0x40)."""
    counted, hot = [], []
    for s in samples:
        s["paused"] = thermal.sample_paused(s.get("utc"), pauses, default_end=end_time)
        if not s["paused"]:
            counted.append(s)
        gpu = s.get("gpu") or {}
        if gpu.get("thermal_slowdown"):
            hot.append(s)
    return counted, hot


def thermal_env(args, log_path, environ=os.environ):
    """The command's environment: the caller's, plus the thermal guard's variables."""
    env = dict(environ)
    env.update({thermal.ENV_GUARD: "1", thermal.ENV_LIMIT: f"{args.thermal_limit:g}",
                thermal.ENV_RESUME: f"{args.thermal_resume:g}", thermal.ENV_POLL: f"{args.thermal_poll:g}",
                thermal.ENV_LOG: str(log_path)})
    return env


# -- GPU readings per load sample: NVML in-process, nvidia-smi as the fallback ----------------------------------------

NVML_PATHS = (r"C:\Windows\System32\nvml.dll", r"C:\Program Files\NVIDIA Corporation\NVSMI\nvml.dll", "nvml.dll",
              "libnvidia-ml.so.1")
NVML_TEMPERATURE_GPU = 0
NVML_CLOCK_SM = 1


class Nvml:
    """The four NVML calls a load sample needs (temperature, SM clock, throttle / event reasons), through ctypes on the
    driver's own nvml.dll: no pip package, no process per reading (nvidia-smi costs a process start and ~0.1-0.3 s of a
    core each time; NVML takes well under a millisecond). The first GPU (index 0), as nvidia-smi's first line.
    OSError when the library cannot be loaded or initialised."""

    def __init__(self, lib):
        import ctypes
        self.ctypes, self.lib = ctypes, lib
        self._check(lib.nvmlInit_v2(), "nvmlInit_v2")
        handle = ctypes.c_void_p()
        self._check(lib.nvmlDeviceGetHandleByIndex_v2(ctypes.c_uint(0), ctypes.byref(handle)),
                    "nvmlDeviceGetHandleByIndex_v2")
        self.handle = handle
        # renamed in newer drivers (clocks event reasons); same bits
        self._reasons = getattr(lib, "nvmlDeviceGetCurrentClocksEventReasons", None) or \
            getattr(lib, "nvmlDeviceGetCurrentClocksThrottleReasons", None)

    def _check(self, rc, what):
        if rc != 0:
            raise OSError(f"{what} returned NVML error {rc}")

    def read(self):
        c = self.ctypes
        temp, sm, bits = c.c_uint(), c.c_uint(), c.c_ulonglong()
        t_ok = self.lib.nvmlDeviceGetTemperature(self.handle, c.c_int(NVML_TEMPERATURE_GPU), c.byref(temp)) == 0
        s_ok = self.lib.nvmlDeviceGetClockInfo(self.handle, c.c_int(NVML_CLOCK_SM), c.byref(sm)) == 0
        b_ok = self._reasons is not None and self._reasons(self.handle, c.byref(bits)) == 0
        if not (t_ok or s_ok or b_ok):
            raise OSError("every NVML reading failed")
        reason_bits = bits.value if b_ok else None
        th = [] if reason_bits is None else [v for k, v in thermal.THERMAL_BITS.items() if reason_bits & k]
        other = [] if reason_bits is None else [v for k, v in thermal.OTHER_BITS.items() if reason_bits & k]
        return {"temp_c": float(temp.value) if t_ok else None,
                "reasons": f"0x{reason_bits:016x}" if reason_bits is not None else "[N/A]",
                "reason_bits": reason_bits, "sm_mhz": float(sm.value) if s_ok else None,
                "thermal_slowdown": bool(th), "thermal_reasons": th, "other_reasons": other,
                "utc": thermal.utc_now(), "fields": "nvml", "source": "nvml"}

    def close(self):
        try:
            self.lib.nvmlShutdown()
        except Exception:  # noqa: BLE001 -- shutting down must never fail a run
            pass


def load_nvml(paths=NVML_PATHS):
    """An initialised Nvml from the first library that loads, else OSError with every attempt's error."""
    import ctypes
    errors = []
    for p in paths:
        if os.path.isabs(p) and not os.path.isfile(p):
            errors.append(f"{p}: not found")
            continue
        try:
            return Nvml(ctypes.CDLL(p))
        except (OSError, AttributeError) as e:
            errors.append(f"{p}: {e}")
    raise OSError("; ".join(errors) or "no NVML library path")


class GpuReader:
    """One GPU reading per call: NVML when it loads (tried once, on the first call, so a run that never samples the
    GPU never touches the driver), else nvidia-smi (thermal.read_gpu). A failed NVML reading falls back for that call
    and every later one. describe() says which source the record's readings came from."""

    def __init__(self, loader=None, fallback=None):
        self.loader, self.fallback = loader, fallback
        self.nvml, self.tried, self.nvml_error = None, False, None
        self.counts = {"nvml": 0, "nvidia-smi": 0, "none": 0}

    def __call__(self):
        if not self.tried:
            self.tried = True
            try:
                self.nvml = (self.loader or load_nvml)()
            except Exception as e:  # noqa: BLE001 -- no NVML: nvidia-smi as before
                self.nvml_error = str(e)
        if self.nvml is not None:
            try:
                r = self.nvml.read()
                self.counts["nvml"] += 1
                return r
            except Exception as e:  # noqa: BLE001
                self.nvml_error = f"reading failed: {e}"
                self.nvml.close()
                self.nvml = None
        r = (self.fallback or thermal.read_gpu)()
        if r is not None:
            r = dict(r, source="nvidia-smi")
            self.counts["nvidia-smi"] += 1
        else:
            self.counts["none"] += 1
        return r

    def describe(self):
        used = [k for k in ("nvml", "nvidia-smi") if self.counts[k]]
        out = {"source": "+".join(used) if used else ("none" if self.tried else "not read"),
               "readings": dict(self.counts)}
        if self.nvml_error:
            out["nvml_error"] = self.nvml_error
        return out

    def close(self):
        if self.nvml is not None:
            self.nvml.close()
            self.nvml = None


# -- --pin-cores: the timed command on its own cores, in a job object (Windows) -------------------------------------

CREATE_SUSPENDED = 0x00000004
HIGH_PRIORITY_CLASS = 0x00000080
JOB_OBJECT_LIMIT_AFFINITY = 0x00000010
JOB_OBJECT_LIMIT_PRIORITY_CLASS = 0x00000020
JOB_OBJECT_BASIC_LIMIT_INFORMATION = 2


def parse_cores(text, cpu_count):
    """'2,3' or '2-5' or '0,4-6' as an affinity bit mask. ValueError for an empty list, a core outside
    [0, cpu_count), or a list that leaves no core for this wrapper."""
    cores = set()
    for part in str(text).split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            lo, hi = (int(x) for x in part.split("-", 1))
            if hi < lo:
                raise ValueError(f"core range {part!r} is backwards")
            cores.update(range(lo, hi + 1))
        else:
            cores.add(int(part))
    if not cores:
        raise ValueError("--pin-cores names no core")
    bad = sorted(c for c in cores if c < 0 or c >= cpu_count)
    if bad:
        raise ValueError(f"cores {bad} are outside 0..{cpu_count - 1}")
    if len(cores) >= cpu_count:
        raise ValueError("--pin-cores must leave at least one core for the wrapper and the load sampler")
    return sum(1 << c for c in cores)


class _WinApi:
    """The few kernel32 / ntdll calls --pin-cores needs (ctypes). Built only when --pin-cores is given."""

    def __init__(self):
        import ctypes
        import ctypes.wintypes as wt
        self.ctypes = ctypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        nt = ctypes.WinDLL("ntdll")
        k.GetCurrentProcess.restype = wt.HANDLE
        k.GetProcessAffinityMask.argtypes = [wt.HANDLE, ctypes.POINTER(ctypes.c_size_t),
                                             ctypes.POINTER(ctypes.c_size_t)]
        k.GetProcessAffinityMask.restype = wt.BOOL
        k.SetProcessAffinityMask.argtypes = [wt.HANDLE, ctypes.c_size_t]
        k.SetProcessAffinityMask.restype = wt.BOOL
        k.CreateJobObjectW.argtypes = [ctypes.c_void_p, wt.LPCWSTR]
        k.CreateJobObjectW.restype = wt.HANDLE
        k.SetInformationJobObject.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD]
        k.SetInformationJobObject.restype = wt.BOOL
        k.AssignProcessToJobObject.argtypes = [wt.HANDLE, wt.HANDLE]
        k.AssignProcessToJobObject.restype = wt.BOOL
        k.CloseHandle.argtypes = [wt.HANDLE]
        k.CloseHandle.restype = wt.BOOL
        nt.NtResumeProcess.argtypes = [wt.HANDLE]
        nt.NtResumeProcess.restype = wt.LONG
        self.k, self.nt = k, nt

        class BASIC(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wt.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wt.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wt.DWORD), ("SchedulingClass", wt.DWORD)]
        self.BASIC = BASIC

    def _fail(self, what):
        raise OSError(f"{what} failed: {self.ctypes.WinError(self.ctypes.get_last_error())}")

    def own_affinity(self):
        proc, system = self.ctypes.c_size_t(), self.ctypes.c_size_t()
        if not self.k.GetProcessAffinityMask(self.k.GetCurrentProcess(), self.ctypes.byref(proc),
                                             self.ctypes.byref(system)):
            self._fail("GetProcessAffinityMask")
        return proc.value

    def set_own_affinity(self, mask):
        if not self.k.SetProcessAffinityMask(self.k.GetCurrentProcess(), mask):
            self._fail("SetProcessAffinityMask")

    def make_job(self, mask, priority_class):
        job = self.k.CreateJobObjectW(None, None)
        if not job:
            self._fail("CreateJobObjectW")
        info = self.BASIC()
        info.LimitFlags = JOB_OBJECT_LIMIT_AFFINITY
        info.Affinity = mask
        if priority_class is not None:
            # A priority limit above NORMAL needs SeIncreaseBasePriorityPrivilege (WinError 1314 without it).
            info.LimitFlags |= JOB_OBJECT_LIMIT_PRIORITY_CLASS
            info.PriorityClass = priority_class
        if not self.k.SetInformationJobObject(job, JOB_OBJECT_BASIC_LIMIT_INFORMATION, self.ctypes.byref(info),
                                              self.ctypes.sizeof(info)):
            self.k.CloseHandle(job)
            self._fail("SetInformationJobObject")
        return job

    def assign(self, job, handle):
        if not self.k.AssignProcessToJobObject(job, handle):
            self._fail("AssignProcessToJobObject")

    def resume(self, handle):
        status = self.nt.NtResumeProcess(handle)
        if status != 0:
            raise OSError(f"NtResumeProcess failed: NTSTATUS {status & 0xFFFFFFFF:#x}")

    def close(self, handle):
        self.k.CloseHandle(handle)


def launch_pinned(command, pin_mask, env=None, popen=subprocess.Popen, api=None):
    """Runs the command pinned (Windows) and returns (exit code, pin record). This process first moves to the cores
    outside the mask (the load sampler and its PowerShell children follow); the command starts suspended, joins a job
    object whose limits are the mask and the HIGH priority class (every process it starts stays in the job, so the
    tool the flow launches is pinned too; a priority class alone is not inherited), then resumes. OSError when the
    command cannot start or the pinning fails (the suspended command is killed first)."""
    api = api or _WinApi()
    before = api.own_affinity()
    rest = before & ~pin_mask
    if not rest:
        raise OSError(f"the wrapper's cores {before:#x} lie inside --pin-cores {pin_mask:#x}")
    api.set_own_affinity(rest)
    proc = popen(command, env=env, creationflags=CREATE_SUSPENDED | HIGH_PRIORITY_CLASS)
    job = None
    priority = "HIGH (job object)"
    try:
        try:
            job = api.make_job(pin_mask, HIGH_PRIORITY_CLASS)
        except OSError as e:
            if "1314" not in str(e):
                raise
            # No privilege for a HIGH job limit: keep the core pinning; only the launched process itself is HIGH.
            job = api.make_job(pin_mask, None)
            priority = "HIGH on the launched process only (job priority limit refused: WinError 1314, no privilege)"
        api.assign(job, proc._handle)
        api.resume(proc._handle)
    except OSError:
        proc.kill()
        proc.wait()
        if job is not None:
            api.close(job)
        raise
    try:
        rc = proc.wait()
    finally:
        api.close(job)
    return rc, {"child_affinity_mask": hex(pin_mask), "child_priority": priority,
                "wrapper_affinity_mask": hex(rest), "wrapper_affinity_before": hex(before)}


# -- --rerun-timed-only ---------------------------------------------------------------------------------------------

def rerun_allowed(previous):
    """(ok, why): a timed-only re-run replaces a record only when that record says INVALID."""
    if not previous:
        return False, "no earlier hardware record of this mode"
    status = str(previous.get("status", ""))
    if not status.startswith("INVALID"):
        return False, f"the last record is {status!r}, not INVALID"
    return True, status


def rerun_arguments(rest, first_timed):
    """run_all.bat arguments for a timed-only re-run: the caller's, without any --from / --only / --force (they would
    re-run or skip other stages), plus --from <first timed stage>."""
    if not first_timed:
        raise ValueError("the flow declares no timed stage")
    out, skip = [], False
    for a in rest:
        if skip:
            skip = False
            continue
        if a in ("--from", "--only"):
            skip = True
            continue
        if a.startswith("--from=") or a.startswith("--only=") or a == "--force":
            continue
        out.append(a)
    return out + ["--from", first_timed]


def describe_flow(idea, run=subprocess.run, python=None):
    """The flow's --describe-gate JSON (stages, timed_stages, first_timed_stage). RuntimeError when it fails."""
    flow = Path(idea) / "scripts" / "run_flow.py"
    if not flow.is_file():
        raise RuntimeError(f"{flow} not found")
    exe = python or os.environ.get("NOSP_PY") or sys.executable
    try:
        proc = run([exe, str(flow), "--describe-gate"], capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.SubprocessError) as e:
        raise RuntimeError(f"cannot describe {flow}: {e}")
    if proc.returncode != 0:
        raise RuntimeError(f"{flow} --describe-gate exit {proc.returncode}: {(proc.stderr or '').strip()[-400:]}")
    lines = [ln for ln in (proc.stdout or "").splitlines() if ln.strip().startswith("{")]
    if not lines:
        raise RuntimeError(f"{flow} --describe-gate printed no JSON")
    return json.loads(lines[-1])


# -- the record -----------------------------------------------------------------------------------------------------

def write_record(path_md, path_json, data):
    ran = data.get("ended_utc") is not None
    launch_error = data.get("launch_error")
    lines = [f"# Measured run: {data['status']}", "",
             f"- command: `{' '.join(data['command'])}`",
             f"- started {data['started_utc']}; the command could NOT be launched: {launch_error}" if launch_error else
             (f"- started {data['started_utc']}, ended {data['ended_utc']}, {data['duration_s']:.0f} s; "
              f"command exit code {data['command_exit']}") if ran else
             f"- checked {data['started_utc']}; the command was NOT launched",
             f"- mode: {'record-only' if data['record_only'] else 'enforced'}; wrapper exit code {data['exit']}", ""]
    if data.get("thermal_slowdown_samples"):
        lines += [f"**THERMAL SLOWDOWN seen** at load samples {', '.join(data['thermal_slowdown_samples'])} "
                  "(throttle bits 0x20 / 0x40): timings taken then may be slowed; the run is marked, not INVALID.", ""]
    if data.get("rerun_of"):
        r = data["rerun_of"]
        lines += [f"- timed-only re-run (--from {r.get('from_stage')}) replacing the record of "
                  f"{r.get('started_utc')}, which was: {r.get('status')}", ""]
    lines.append(preflight.markdown(data["facts_before"], [tuple(c) for c in data["checks_before"]],
                                    title="Before the run"))
    if data.get("check_during"):
        cid, st, msg = data["check_during"]
        lines += ["### During the run", "", "| Check | Status | Detail |", "|---|---|---|",
                  f"| {cid} | {st} | {msg} |", ""]
        samples = data.get("samples", [])
        gpu_cols = any("gpu" in s for s in samples)
        if gpu_cols:
            lines += ["| Sample | UTC | Foreign load | Top foreign processes | GPU C | SM MHz | Reasons |",
                      "|---|---|---|---|---|---|---|"]
        else:
            lines += ["| Sample | UTC | Foreign load | Top foreign processes |", "|---|---|---|---|"]
        for s in samples:
            label = s["label"] + (" (paused, not counted)" if s.get("paused") else "")
            row = f"| {label} | {s['utc']} | {s['foreign_pct']:g} % | {preflight._top(s)} |"
            if gpu_cols:
                g = s.get("gpu") or {}
                why = ", ".join((g.get("thermal_reasons") or []) + (g.get("other_reasons") or []))
                row += (f" {g.get('temp_c', 'n/a')} | {g.get('sm_mhz', 'n/a')} | {g.get('reasons', 'n/a')}"
                        f"{' (' + why + ')' if why else ''} |")
            lines.append(row)
        if data.get("sample_errors"):
            lines.append(f"\nSampling errors: {'; '.join(data['sample_errors'])}")
        gr = data.get("gpu_readings")
        if gr:
            lines.append(f"\nGPU readings from: {gr.get('source')} ({gr.get('readings')})"
                         + (f"; NVML unavailable: {gr['nvml_error']}" if gr.get("nvml_error") else ""))
    nv_a = data.get("nvidia_after")
    if nv_a:
        lines += ["", f"NVIDIA after the run: {nv_a['pstate']} {nv_a['temp_c']} C {nv_a['clock_mhz']} of "
                      f"{nv_a['clock_max_mhz']}, reasons {nv_a['event_reasons']}"
                      + (f" -- slowdown: {', '.join(nv_a['slowdown'])}" if nv_a.get("slowdown") else "")]
    if data.get("check_after"):
        cid, st, msg = data["check_after"]
        lines += ["", "| Check | Status | Detail |", "|---|---|---|", f"| {cid} | {st} | {msg} |"]
    th = data.get("thermal")
    if th:
        pauses = th.get("pauses") or []
        lines += ["", "### Thermal pauses", "",
                  f"Guard on: pause at or above {th.get('limit_c'):g} C, resume below {th.get('resume_c'):g} C; "
                  f"{len(pauses)} pause(s), {th.get('paused_s', 0):g} s paused (never timed; a paused run is not "
                  "INVALID by itself)."]
        if pauses:
            lines += ["", "| Where | Start | End | Seconds | C start | C end | Reasons start | Reasons end | Timed out |",
                      "|---|---|---|---|---|---|---|---|---|"]
            lines += [f"| {p.get('where')} | {p.get('start_utc')} | {p.get('end_utc') or 'not ended'} | "
                      f"{p.get('seconds', 'n/a')} | {p.get('temp_start_c')} | {p.get('temp_end_c', 'n/a')} | "
                      f"{p.get('reasons_start')} | {p.get('reasons_end', 'n/a')} | {p.get('timed_out', 'n/a')} |"
                      for p in pauses]
    if data.get("pin"):
        lines += ["", "Pinned: " + ", ".join(f"{k} {v}" for k, v in data["pin"].items())]
    if data.get("launcher_waits"):
        lines += ["", "Launcher waits before this run: "
                  + ", ".join(f"{k} {v}" for k, v in data["launcher_waits"].items())]
    wc = data.get("wallclock") or {}
    if wc:
        lines += ["", "| Box | Start UTC | End UTC | Seconds |", "|---|---|---|---|"]
        lines += [f"| {k} | {v['start_utc']} | {v['end_utc']} | {v['seconds']:g} |" for k, v in wc.items()]
    path_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    path_json.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _write_timed(path_md, path_json, data):
    """write_record, then the write's own wall-clock box into the JSON (the .md already lists the other boxes)."""
    t0 = time.time()
    write_record(path_md, path_json, data)
    data.setdefault("wallclock", {})["record_write"] = box(t0, time.time())
    path_json.write_text(json.dumps(data, indent=2), encoding="utf-8")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    command = []
    if "--" in argv:
        i = argv.index("--")
        argv, command = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--record-dir", type=Path)
    ap.add_argument("--record-prefix", default="measured_run")
    ap.add_argument("--baseline-machine", metavar="ID")
    ap.add_argument("--expect-gpu", metavar="TEXT")
    ap.add_argument("--max-cpu-load", type=float, default=None,
                    help="foreign CPU load limit in %% of the machine: the registry's max_cpu_load_pct for a known "
                    "machine, else 8 %% (preflight.DEFAULT_MAX_CPU_LOAD)")
    ap.add_argument("--sample-interval", type=float, default=120.0)
    ap.add_argument("--sampler", choices=("powershell", "ctypes"), default="powershell",
                    help="foreign-load sampler: powershell (preflight.py) or ctypes (load_sampler.py)")
    ap.add_argument("--allow-preflight-fail", action="store_true")
    ap.add_argument("--record-only", action="store_true")
    ap.add_argument("--enforce", action="store_true", help="with --playground: gate instead of record-only")
    ap.add_argument("--no-gpu-samples", action="store_true", help="no nvidia-smi reading with each load sample")
    ap.add_argument("--thermal-guard", action="store_true",
                    help="the command pauses between stages / meshes while the GPU is hot (NOSP_THERMAL_GUARD)")
    ap.add_argument("--thermal-limit", type=float, default=thermal.DEFAULT_LIMIT_C, metavar="C")
    ap.add_argument("--thermal-resume", type=float, default=thermal.DEFAULT_RESUME_C, metavar="C")
    ap.add_argument("--thermal-poll", type=float, default=thermal.DEFAULT_POLL_S, metavar="S")
    ap.add_argument("--pin-cores", metavar="LIST", help='e.g. "2,3": the command on these cores, HIGH priority')
    ap.add_argument("--rerun-timed-only", action="store_true",
                    help="with --playground: re-run only the timed stages of an INVALID record")
    ap.add_argument("--playground", nargs=argparse.REMAINDER, metavar="IDEA_DIR [ARGS]")
    args = ap.parse_args(argv)

    if args.thermal_guard and not (args.thermal_resume < args.thermal_limit and args.thermal_poll > 0):
        print("run_measured: --thermal-resume must be below --thermal-limit and --thermal-poll positive",
              file=sys.stderr)
        return 3
    pin_mask = None
    if args.pin_cores is not None:
        if os.name != "nt":
            print("run_measured: --pin-cores is Windows only", file=sys.stderr)
            return 3
        try:
            pin_mask = parse_cores(args.pin_cores, os.cpu_count() or 1)
        except ValueError as e:
            print(f"run_measured: {e}", file=sys.stderr)
            return 3

    record_only = args.record_only
    prefix = args.record_prefix
    rerun_of = None
    if args.playground:
        if command:
            print("run_measured: --playground takes the run_all.bat arguments, not '-- COMMAND'", file=sys.stderr)
            return 3
        rest = list(args.playground[1:])
        try:
            command, record_dir = playground_target(args.playground[0], rest)
        except ValueError as e:
            print(f"run_measured: {e}", file=sys.stderr)
            return 3
        record_only = not args.enforce
        prefix = "hardware_run"
        if args.rerun_timed_only:
            prev_path = record_dir / f"{prefix}.json"
            try:
                previous = json.loads(prev_path.read_text(encoding="utf-8")) if prev_path.is_file() else None
            except (OSError, ValueError):
                previous = None
            ok, why = rerun_allowed(previous)
            if not ok:
                print(f"run_measured: --rerun-timed-only: {why}; nothing launched", file=sys.stderr)
                return 3
            try:
                first = describe_flow(Path(args.playground[0]).resolve()).get("first_timed_stage")
                rest = rerun_arguments(rest, first)
            except (RuntimeError, ValueError) as e:
                print(f"run_measured: --rerun-timed-only: {e}", file=sys.stderr)
                return 3
            command, record_dir = playground_target(args.playground[0], rest)
            rerun_of = {"status": previous.get("status"), "started_utc": previous.get("started_utc"),
                        "command": previous.get("command"), "from_stage": first}
    elif args.rerun_timed_only:
        print("run_measured: --rerun-timed-only needs --playground IDEA_DIR", file=sys.stderr)
        return 3
    else:
        record_dir = args.record_dir
    if not command or record_dir is None or args.sample_interval <= 0:
        ap.print_usage(sys.stderr)
        print("run_measured: needs --record-dir DIR -- COMMAND (or --playground IDEA_DIR)", file=sys.stderr)
        return 3

    record_dir.mkdir(parents=True, exist_ok=True)
    md, js = record_dir / f"{prefix}.md", record_dir / f"{prefix}.json"
    m_pre, m_load = record_dir / f"{prefix}.PREFLIGHT_FAILED", record_dir / f"{prefix}.LOAD_INVALID"
    m_launch = record_dir / f"{prefix}.LAUNCH_FAILED"
    thermal_log = record_dir / f"{prefix}.thermal.jsonl"
    for stale in (m_pre, m_load, m_launch, thermal_log):
        stale.unlink(missing_ok=True)

    # load_sampler loads kernel32/ntdll at import (Windows only): import it only for --sampler ctypes.
    sampler = None
    if args.sampler == "ctypes":
        import load_sampler  # noqa: E402  (same folder; stdlib only)
        sampler = load_sampler.sample_load

    t_pre = time.time()
    machines = preflight.load_machines()
    try:
        facts = preflight.collect(sampler=sampler)
    except RuntimeError as e:
        print(f"run_measured: preflight could not run: {e}", file=sys.stderr)
        return 3
    checks = preflight.run_checks(facts, machines, baseline=args.baseline_machine, expect_gpu=args.expect_gpu,
                                  max_cpu_load=args.max_cpu_load)
    limit = preflight.load_limit(facts, machines, args.max_cpu_load)
    wallclock = {"preflight": box(t_pre, time.time())}
    data = {"command": command, "started_utc": _utc(), "record_only": record_only, "load_limit_pct": limit,
            "load_sampler": args.sampler, "facts_before": facts, "checks_before": checks,
            "status": "RUNNING", "exit": None, "wallclock": wallclock}
    waits = launcher_waits()
    if waits:
        data["launcher_waits"] = waits
    if rerun_of:
        data["rerun_of"] = rerun_of
    pre_failed = [c for c, s, _ in checks if s == "FAIL"]
    print(preflight.markdown(facts, checks, title="Before the run"), end="")

    if pre_failed:
        m_pre.write_text(", ".join(pre_failed) + "\n", encoding="utf-8")
        if not (record_only or args.allow_preflight_fail):
            data.update(status=f"NOT RUN (preflight FAIL: {', '.join(pre_failed)})", exit=EXIT_PREFLIGHT_FAIL)
            _write_timed(md, js, data)
            print(f"PREFLIGHT FAIL: {', '.join(pre_failed)} -- nothing launched; record {md}", file=sys.stderr)
            return EXIT_PREFLIGHT_FAIL

    if sampler is not None:
        monitor = load_sampler.LoadMonitor([os.getpid()], args.sample_interval, sampler)
    else:
        monitor = preflight.LoadMonitor([os.getpid()], args.sample_interval)
    gpu_reader = None if args.no_gpu_samples else GpuReader()
    instrument_monitor(monitor, gpu_reader)
    env = thermal_env(args, thermal_log) if args.thermal_guard else None  # None: the caller's environment, as before
    launch_error, pin = None, None
    if pin_mask is not None:
        # launch_pinned moves this whole process (the sampler thread too, and the PowerShell samplers it starts
        # from then on) off the pinned cores before the command starts.
        try:
            api = _WinApi()
        except OSError as e:
            print(f"run_measured: --pin-cores unavailable: {e}", file=sys.stderr)
            return 3
    monitor.start()
    t_cmd = time.time()
    try:
        if pin_mask is None:
            rc = subprocess.call(command, env=env)
        else:
            rc, pin = launch_pinned(command, pin_mask, env=env, api=api)
    except OSError as e:
        launch_error = f"{command[0]}: {e}"
        print(f"run_measured: cannot launch {launch_error}", file=sys.stderr)
        rc = EXIT_LAUNCH_FAILED
    wallclock["command"] = box(t_cmd, time.time())
    # NVIDIA state read right after the command exits, BEFORE the end load sample
    # (monitor.stop() takes ~2.5 s more); the GPU may already be idle by then.
    nv_after = preflight.nvidia_state()
    samples = monitor.stop()
    if gpu_reader is not None:
        data["gpu_readings"] = gpu_reader.describe()
        gpu_reader.close()
    pauses =thermal.read_log(thermal_log) if args.thermal_guard else []
    counted, hot = mark_samples(samples, pauses, end_time=time.time())
    during = preflight.check_during(counted, limit)
    data.update(ended_utc=_utc(), duration_s=monitor.duration_s, command_exit=None if launch_error else rc,
                launch_error=launch_error, samples=samples,
                sample_errors=monitor.errors, check_during=during, nvidia_after=nv_after,
                check_after=list(preflight.check_after_run(nv_after)))
    if hot:
        data["thermal_slowdown_samples"] = [s["label"] for s in hot]
    if args.thermal_guard:
        data["thermal"] = {"guard": True, "limit_c": args.thermal_limit, "resume_c": args.thermal_resume,
                           "poll_s": args.thermal_poll, "log": str(thermal_log), "pauses": pauses,
                           "paused_s": round(sum(float(p.get("seconds") or 0.0) for p in pauses), 1),
                           "samples_paused": [s["label"] for s in samples if s.get("paused")]}
    if pin:
        data["pin"] = pin

    invalid = during[1] == "FAIL"
    if invalid:
        m_load.write_text(during[2] + "\n", encoding="utf-8")
    if pre_failed:
        state = f"PREFLIGHT FAIL ({', '.join(pre_failed)}), ran anyway"
    else:
        state = "VALID"
    if invalid:
        state = "INVALID: measured under foreign load" + ("" if not pre_failed else f"; {state}")
    exit_code = rc if (record_only or not invalid) else EXIT_LOAD_INVALID
    if launch_error:
        # Nothing ran, so no load or preflight state can make these numbers valid.
        m_launch.write_text(launch_error + "\n", encoding="utf-8")
        state = f"NOT MEASURED: command could not be launched ({launch_error})"
        exit_code = EXIT_LAUNCH_FAILED
    data.update(status=state, exit=exit_code)
    _write_timed(md, js, data)
    if launch_error:
        print(f"run_measured: {state}; record {md}", file=sys.stderr)
        return exit_code
    print(f"run_measured: {state}; command exit {rc}; record {md}", file=sys.stderr if invalid else sys.stdout)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
