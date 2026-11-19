#!/usr/bin/env python3
"""Hardware preflight for timing runs (.ignore/HARDWARE_ENVIRONMENT_WARNING.md).

Python 3, STDLIB ONLY. Windows (machine facts come from CIM through PowerShell).

Why: on 2026-10-11 a benchmark ran on the wrong GPU (the Radeon iGPU of a hybrid
laptop instead of its RTX 3080), on a different machine than the evidence it was
compared with, and the RTX run was CPU-starved, which invalidates GPU timestamp
intervals. Nothing stopped it. This module makes those checks mechanical; the
wrapper tools/bench/run_measured.py also samples load DURING a run.

Checks (each PASS / WARN / FAIL; any FAIL -> exit 4):
  P1 machine    the CPU is a known machine of .ignore/benchmark_results/machines.json;
                with --baseline-machine ID it must BE that machine (FAIL otherwise).
                Unknown machine: WARN (record it before citing numbers).
  P2 gpu        hybrid machine (> 1 physical GPU) without --expect-gpu: WARN.
                With --expect-gpu TEXT and a --report: the report's GL renderer
                must contain TEXT (FAIL otherwise).
  P3 power      on battery: FAIL. A machine whose registry row names a power plan
                must be on that plan (FAIL otherwise; "the same plan every time").
  P4 load       FOREIGN CPU load (every process outside this tool's own process
                tree, measured over 2 s) above the machine's max_cpu_load_pct
                (registry; default 8 %, PROVISIONAL; the Intel 155U row says 15): FAIL. The top foreign
                processes are recorded, so a FAIL names its cause.
  P5 bottleneck only with --report and --claim: for a nosp_neural_index_demo
                --bench-gpu timer report, GPU Bunnies <= CPU Draw Submit means the
                GPU waits for the CPU (GPU-STARVED). --claim gpu + starved: FAIL;
                --claim cpu + GPU-bound: WARN.
  P6 thermal    recorded: NVIDIA clocks / temperature / clock-event reasons
                (nvidia-smi, when present), the CPU "% Processor Performance"
                counter, CPU temperature when readable. An active power or
                thermal slowdown reason: WARN in any pstate, except the SW
                power cap, which is recorded but not judged at idle (P3 and
                deeper; NV_IDLE_NOISE). After a run, check_after_run() judges
                the wrapper's nvidia_after reading the same way.
The question "did the code that produced a compared number exist when it was
measured" is a git question; the warning file keeps it manual.

Usage:
    python tools/bench/preflight.py [--baseline-machine ID] [--expect-gpu TEXT]
        [--report FILE] [--claim gpu|cpu|frame] [--max-cpu-load PCT]
        [--json OUT] [--md OUT]
    python tools/bench/preflight.py --print        # machine facts only, no checks
    python tools/bench/preflight.py --self-test    # logic on recorded real data
Exit codes: 0 no FAIL, 4 at least one FAIL, 3 bad usage / facts unreadable.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
MACHINES = REPO / ".ignore" / "benchmark_results" / "machines.json"
DEFAULT_MAX_CPU_LOAD = 8.0  # percent; owner 2026-11-05: quiet runs measured 1.5-3.7, OneDrive syncing 11-13.5

# Win32_Battery.BatteryStatus values that mean "running on battery".
ON_BATTERY = {1, 4, 5}
# Display adapters that are not a GPU a benchmark can run on.
NON_GPU = re.compile(r"virtual|basic display|remote|mirage|parsec|meta ", re.IGNORECASE)
# nvidia-smi clocks_event_reasons bits that mean power or thermal limiting
# (0x1 idle, 0x2 application clocks and 0x20 sync boost are not throttling).
NV_SLOWDOWN = {0x4: "SW power cap", 0x8: "HW slowdown", 0x40: "SW thermal slowdown",
               0x80: "HW thermal slowdown", 0x100: "HW power brake"}
# pstates in which the GPU is running a load (P0 max performance, P2 balanced 3D).
NV_LOADED_PSTATES = {"P0", "P2"}
# Reasons that are noise at idle (P3 and deeper): the SW power cap bit reads set on
# the laptop RTX 3080 with nothing to cap (2026-10-11). Only this one is masked at idle;
# every other slowdown reason WARNs in any pstate.
NV_IDLE_NOISE = {"SW power cap"}

_PS_FACTS = r"""
$ErrorActionPreference = 'Stop'
$p = Get-CimInstance Win32_Processor | Select-Object -First 1
$bat = Get-CimInstance Win32_Battery | Select-Object -First 1
$plan = (powercfg /getactivescheme) -join ' '
$perf = $null
try { $perf = [math]::Round((Get-Counter '\Processor Information(_Total)\% Processor Performance' -ErrorAction Stop).CounterSamples[0].CookedValue, 1) } catch { }
$temp = $null
try { $temp = [math]::Round(((Get-CimInstance -Namespace root/wmi MSAcpi_ThermalZoneTemperature -ErrorAction Stop | Select-Object -First 1).CurrentTemperature / 10.0) - 273.15, 1) } catch { }
[pscustomobject]@{
  cpu = $p.Name.Trim()
  cores = $p.NumberOfCores
  threads = $p.NumberOfLogicalProcessors
  ram_gb = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1)
  os = ((Get-CimInstance Win32_OperatingSystem).Caption + ' ' + (Get-CimInstance Win32_OperatingSystem).Version)
  gpus = @(Get-CimInstance Win32_VideoController | ForEach-Object { [pscustomobject]@{ name = $_.Name; driver = $_.DriverVersion } })
  battery_status = if ($bat) { [int]$bat.BatteryStatus } else { $null }
  power_plan = $plan
  cpu_perf_pct = $perf
  cpu_temp_c = $temp
} | ConvertTo-Json -Depth 4
"""

# Foreign CPU load over a 2 s window: CPU-time deltas of every process outside
# the excluded roots' process trees (the tool itself, its children and this
# PowerShell). Process trees are read before AND after the window, so a child
# started inside the window still counts as own. Processes the user may not
# read (CPU = $null) are skipped. ROOTS is substituted by Python.
_PS_LOAD = r"""
$ErrorActionPreference = 'Stop'
function Own($procs, $roots) {
  $kids = @{}
  foreach ($p in $procs) { $pp = [int]$p.ParentProcessId; if (-not $kids.ContainsKey($pp)) { $kids[$pp] = New-Object System.Collections.ArrayList }; [void]$kids[$pp].Add([int]$p.ProcessId) }
  $own = @{}; $stack = New-Object System.Collections.Stack
  foreach ($r in $roots) { $stack.Push([int]$r) }
  while ($stack.Count -gt 0) { $x = $stack.Pop(); if ($own.ContainsKey($x)) { continue }; $own[$x] = $true; if ($kids.ContainsKey($x)) { foreach ($c in $kids[$x]) { $stack.Push($c) } } }
  return $own
}
$roots = @(ROOTS) + @($PID)
$before = @(Get-CimInstance Win32_Process | Select-Object ProcessId, ParentProcessId, CommandLine)
$t0 = @{}; foreach ($p in Get-Process) { if ($null -ne $p.CPU) { $t0[$p.Id] = $p.CPU } }
$sw = [Diagnostics.Stopwatch]::StartNew()
Start-Sleep -Milliseconds 2000
$snap = @(Get-Process)
$secs = $sw.Elapsed.TotalSeconds
$after = @(Get-CimInstance Win32_Process | Select-Object ProcessId, ParentProcessId, CommandLine)
$own = Own ($before + $after) $roots
$own[0] = $true
$cmd = @{}; foreach ($p in ($before + $after)) { if ($p.CommandLine) { $cmd[[int]$p.ProcessId] = $p.CommandLine } }
$rows = @(); $foreign = 0.0
foreach ($p in $snap) {
  if ($null -eq $p.CPU -or -not $t0.ContainsKey($p.Id) -or $own.ContainsKey($p.Id)) { continue }
  $d = $p.CPU - $t0[$p.Id]
  if ($d -le 0) { continue }
  $foreign += $d
  $c = $cmd[$p.Id]
  if ($c -and $c.Length -gt 160) { $c = $c.Substring(0, 160) }
  $rows += [pscustomobject]@{ name = $p.ProcessName; pid = $p.Id; core_pct = [math]::Round($d / $secs * 100, 1); cmd = $c }
}
[pscustomobject]@{
  utc = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
  foreign_pct = [math]::Min(100.0, [math]::Round($foreign / $secs / [Environment]::ProcessorCount * 100, 1))
  top = @($rows | Sort-Object core_pct -Descending | Select-Object -First 5)
} | ConvertTo-Json -Depth 3
"""


def _powershell(script, timeout=60):
    try:
        proc = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                              capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as e:
        raise RuntimeError(f"cannot run PowerShell: {e}")
    if proc.returncode != 0:
        raise RuntimeError(f"PowerShell failed: {proc.stderr.strip()}")
    return json.loads(proc.stdout)


def sample_load(exclude_pids=None):
    """Foreign CPU load (% of all logical CPUs) over 2 s, plus the top foreign
    processes. Excludes the trees of `exclude_pids` (default: this process)."""
    roots = [int(p) for p in (exclude_pids or [os.getpid()])]
    return _powershell(_PS_LOAD.replace("ROOTS", ",".join(str(r) for r in roots)))


def nvidia_state():
    """NVIDIA clocks / temperature / clock-event reasons, or None without nvidia-smi."""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    fields = "name,pstate,temperature.gpu,clocks.gr,clocks.max.gr,clocks_event_reasons.active"
    try:
        out = subprocess.run([exe, f"--query-gpu={fields}", "--format=csv,noheader"],
                             capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0 or not out.stdout.strip():
        return None
    name, pstate, temp, clk, clk_max, reasons = [x.strip() for x in out.stdout.strip().splitlines()[0].split(",")]
    try:
        bits = int(reasons, 16)
    except ValueError:
        bits = None
    return {"name": name, "pstate": pstate, "temp_c": temp, "clock_mhz": clk, "clock_max_mhz": clk_max,
            "event_reasons": reasons,
            "slowdown": None if bits is None else [v for k, v in NV_SLOWDOWN.items() if bits & k]}


def collect(exclude_pids=None, sampler=None):
    """Machine facts of THIS machine. Raises RuntimeError. `sampler` takes the load
    sample (default: sample_load, the PowerShell sampler)."""
    facts = _powershell(_PS_FACTS)
    m = re.search(r"\(([^)]*)\)\s*$", facts.get("power_plan") or "")
    facts["power_plan"] = m.group(1) if m else (facts.get("power_plan") or "").strip()
    facts["nvidia"] = nvidia_state()
    facts["load"] = (sampler or sample_load)(exclude_pids)
    facts["collected_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return facts


class LoadMonitor:
    """Samples foreign load every `interval` s while a measured command runs, and
    once more at stop(). Each sample spends ~2.5 s of one core in PowerShell
    (excluded from the measurement as own load, but it is real work on the
    machine), so keep the interval long for timing-sensitive runs."""

    def __init__(self, exclude_pids=None, interval=120.0):
        self.exclude = exclude_pids
        self.interval = interval
        self.samples, self.errors = [], []
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _take(self, label):
        try:
            s = sample_load(self.exclude)
            s["label"] = label
            self.samples.append(s)
        except (RuntimeError, ValueError) as e:
            self.errors.append(f"{label}: {e}")

    def _run(self):
        n = 0
        while not self._stop.wait(self.interval):
            n += 1
            self._take(f"during #{n}")

    def start(self):
        self._t0 = time.monotonic()
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        self._thread.join()
        self._take("end")
        self.duration_s = time.monotonic() - self._t0
        return self.samples


def load_machines(path=MACHINES):
    return json.loads(Path(path).read_text(encoding="utf-8"))["machines"]


def identify(facts, machines):
    for m in machines:
        if m["cpu"].strip().lower() == (facts.get("cpu") or "").strip().lower():
            return m
    return None


def load_limit(facts, machines, override=None):
    if override is not None:
        return float(override)
    known = identify(facts, machines)
    return float(known.get("max_cpu_load_pct") or DEFAULT_MAX_CPU_LOAD) if known else DEFAULT_MAX_CPU_LOAD


def _top(sample):
    return ", ".join(f"{t['name']} {t['core_pct']:g} % of a core" for t in (sample.get("top") or [])[:3]) or "none"


def check_during(samples, limit):
    """P4 during a run: one sample above the limit makes the run's numbers INVALID."""
    if not samples:
        return ("P4 load (during)", "WARN", "no load sample taken during the run")
    worst = max(samples, key=lambda s: s["foreign_pct"])
    seq = " / ".join(f"{s['label']} {s['foreign_pct']:g} %" for s in samples)
    if worst["foreign_pct"] > limit:
        return ("P4 load (during)", "FAIL", f"foreign load {seq} (limit {limit:g} %); worst at {worst['label']}: {_top(worst)}")
    return ("P4 load (during)", "PASS", f"foreign load {seq} (limit {limit:g} %)")


def parse_report(text):
    """GL renderer and the timer rows of a nosp_neural_index_demo bench report."""
    out = {"renderer": None, "gpu_bunnies_ms": None, "draw_submit_ms": None}
    m = re.search(r"^renderer: (.+)$", text, re.MULTILINE) or \
        re.search(r"^gpu: vendor=.* renderer=(.+?) version=", text, re.MULTILINE)
    if m:
        out["renderer"] = m.group(1).strip()
    for key, row in (("gpu_bunnies_ms", "GPU Bunnies"), ("draw_submit_ms", "Draw Submit")):
        r = re.search(rf"^{row} +\| +([0-9.]+) \|", text, re.MULTILINE)
        if r:
            out[key] = float(r.group(1))
    return out


def thermal_check(nv, cpu_txt="", label="P6 thermal"):
    """P6 for one NVIDIA reading (`nvidia_state()`, None without nvidia-smi).
    Every slowdown reason WARNs in any pstate, except NV_IDLE_NOISE reasons
    (SW power cap) while the GPU is idle (not in NV_LOADED_PSTATES): those are
    recorded, not judged, and the PASS says so."""
    tail = f"; {cpu_txt}" if cpu_txt else ""
    if nv is None:
        return (label, "PASS", "no nvidia-smi" + tail)
    pstate = (nv.get("pstate") or "").strip().upper()
    loaded = pstate in NV_LOADED_PSTATES
    slowdown = nv.get("slowdown") or []
    judged = [r for r in slowdown if loaded or r not in NV_IDLE_NOISE]
    masked = [r for r in slowdown if r not in judged]
    if judged:
        return (label, "WARN", f"NVIDIA slowdown active: {', '.join(judged)} "
                f"({nv['temp_c']} C, {nv['clock_mhz']} of {nv['clock_max_mhz']}){tail}")
    nv_txt = f"NVIDIA {nv['pstate']} {nv['temp_c']} C {nv['clock_mhz']} of {nv['clock_max_mhz']}, reasons {nv['event_reasons']}"
    if masked:
        nv_txt += f" (pstate {nv['pstate']}, idle: {', '.join(masked)} not judged)"
    return (label, "PASS", nv_txt + tail)


def check_after_run(nv_after):
    """P6 after a run: the wrapper's `nvidia_after` reading (run_measured.py),
    judged the same way. Pass it straight from the record: None means no nvidia-smi."""
    return thermal_check(nv_after, label="P6 thermal (after run)")


def run_checks(facts, machines, *, baseline=None, expect_gpu=None, report=None, claim=None,
               max_cpu_load=None):
    """Returns [(id, status, message)]; pure function of its inputs."""
    res = []
    known = identify(facts, machines)
    if baseline:
        ids = {m["id"] for m in machines}
        if baseline not in ids:
            res.append(("P1 machine", "FAIL", f"--baseline-machine '{baseline}' is not in machines.json ({', '.join(sorted(ids))})"))
        elif known is None or known["id"] != baseline:
            res.append(("P1 machine", "FAIL", f"this is {known['id'] if known else 'an UNKNOWN machine'} "
                        f"({facts.get('cpu')}), not the baseline '{baseline}': numbers are not comparable"))
        else:
            res.append(("P1 machine", "PASS", f"{known['id']} ({facts.get('cpu')}) = baseline"))
    elif known is None:
        res.append(("P1 machine", "WARN", f"unknown machine ({facts.get('cpu')}): add it to machines.json before citing numbers"))
    else:
        res.append(("P1 machine", "PASS", f"{known['id']} ({facts.get('cpu')})"))

    gpus = [g for g in facts.get("gpus", []) if not NON_GPU.search(g.get("name") or "")]
    names = ", ".join(g["name"] for g in gpus) or "none found"
    rep = parse_report(report) if report is not None else None
    if expect_gpu and rep is not None:
        r = rep["renderer"]
        if r is None:
            res.append(("P2 gpu", "FAIL", "the report has no renderer line: it cannot show which GPU it measured"))
        elif expect_gpu.lower() in r.lower():
            res.append(("P2 gpu", "PASS", f"rendered on '{r}' (expected '{expect_gpu}')"))
        else:
            res.append(("P2 gpu", "FAIL", f"rendered on '{r}', expected '{expect_gpu}' (GPUs here: {names})"))
    elif len(gpus) > 1 and not expect_gpu:
        res.append(("P2 gpu", "WARN", f"hybrid machine ({names}): pass --expect-gpu and check the report's renderer line"))
    else:
        res.append(("P2 gpu", "PASS", f"GPUs: {names}" + (f"; expecting '{expect_gpu}'" if expect_gpu else "")))

    bs, plan = facts.get("battery_status"), facts.get("power_plan")
    want_plan = known.get("power_plan") if known else None
    if bs is not None and bs in ON_BATTERY:
        res.append(("P3 power", "FAIL", f"on battery (BatteryStatus {bs}): plug in, battery runs throttle"))
    elif want_plan and (plan or "").lower() != want_plan.lower():
        res.append(("P3 power", "FAIL", f"power plan '{plan}', this machine's runs use '{want_plan}' (machines.json)"))
    else:
        res.append(("P3 power", "PASS", ("no battery (mains)" if bs is None else f"AC (BatteryStatus {bs})")
                    + f"; plan {plan}" + (" = registry" if want_plan else " (no plan pinned in machines.json)")))

    limit = load_limit(facts, machines, max_cpu_load)
    load = facts.get("load")
    if not load:
        res.append(("P4 load", "WARN", "CPU load not readable"))
    else:
        status = "FAIL" if load["foreign_pct"] > limit else "PASS"
        res.append(("P4 load", status, f"foreign CPU load {load['foreign_pct']:g} % (limit {limit:g} %, provisional); "
                    f"top: {_top(load)}"))

    if claim and rep is not None:
        g, c = rep["gpu_bunnies_ms"], rep["draw_submit_ms"]
        if g is None or c is None:
            res.append(("P5 bottleneck", "WARN", "report has no GPU Bunnies / Draw Submit rows (run with --bench-gpu timer)"))
        else:
            starved = g <= c
            what = f"GPU Bunnies {g:.4f} ms vs CPU Draw Submit {c:.4f} ms"
            if claim == "gpu" and starved:
                res.append(("P5 bottleneck", "FAIL", f"GPU-STARVED ({what}): the interval measures CPU submission, not GPU cost"))
            elif claim == "cpu" and not starved:
                res.append(("P5 bottleneck", "WARN", f"GPU-bound ({what}): frame times include GPU work"))
            else:
                res.append(("P5 bottleneck", "PASS", f"{'GPU-STARVED' if starved else 'GPU-bound'} ({what}), claim '{claim}'"))

    nv = facts.get("nvidia")
    perf = facts.get("cpu_perf_pct")
    temp = facts.get("cpu_temp_c")
    cpu_txt = (f"CPU performance {perf:g} % of base" if perf is not None else "CPU performance counter unreadable") + \
              (f", CPU {temp:g} C" if temp is not None else ", CPU temperature unreadable (needs admin)")
    res.append(thermal_check(nv, cpu_txt))
    return res


def markdown(facts, checks, title="Hardware preflight (`tools/bench/preflight.py`)"):
    lines = [f"### {title}",
             f"- collected: {facts.get('collected_utc')}",
             f"- CPU: {facts.get('cpu')} ({facts.get('cores')} cores / {facts.get('threads')} threads); RAM {facts.get('ram_gb')} GB",
             f"- OS: {facts.get('os')}",
             "- GPUs: " + "; ".join(f"{g['name']} (driver {g['driver']})" for g in facts.get("gpus", [])),
             f"- power: BatteryStatus {facts.get('battery_status')}; plan {facts.get('power_plan')}",
             "", "| Check | Status | Detail |", "|---|---|---|"]
    lines += [f"| {cid} | {st} | {msg} |" for cid, st, msg in checks]
    return "\n".join(lines) + "\n"


def self_test():
    """Logic checks on recorded real data: the live machine's facts, the machines
    registry, and two real demo reports from 2026-10-11 (Radeon and RTX 3080)."""
    br = REPO / ".ignore" / "benchmark_results"
    radeon = (br / "gpu_timer_a6" / "10k_cap2000_r1.txt").read_text(encoding="utf-8")
    rtx = (br / "gpu_timer_a6_rtx3080" / "10k_cap2000_r1.txt").read_text(encoding="utf-8")
    machines = load_machines()
    facts = collect()
    fails = []

    def expect(cond, what):
        print(("ok   " if cond else "FAIL ") + what)
        if not cond:
            fails.append(what)

    def status(checks, cid):
        return next(st for c, st, _ in checks if c == cid)

    pr, pt = parse_report(radeon), parse_report(rtx)
    expect(pr["renderer"] == "AMD Radeon(TM) Graphics", "Radeon report: renderer from the GPU timer header")
    expect(pt["renderer"] == "NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2", "RTX report: renderer from the renderer: line")
    expect(pr["gpu_bunnies_ms"] > pr["draw_submit_ms"], "Radeon cap 2000 is GPU-bound")
    expect(pt["gpu_bunnies_ms"] <= pt["draw_submit_ms"], "RTX cap 2000 is GPU-STARVED")

    # Isolate the logic cases from this machine's current load and plan.
    known = identify(facts, machines)
    quiet = dict(facts, load={"foreign_pct": 0.0, "top": []},
                 power_plan=(known or {}).get("power_plan") or facts.get("power_plan"))
    expect(status(run_checks(quiet, machines, expect_gpu="RTX 3080", report=rtx, claim="gpu"), "P5 bottleneck") == "FAIL",
           "claim gpu on a starved report -> FAIL")
    expect(status(run_checks(quiet, machines, expect_gpu="Radeon", report=radeon, claim="gpu"), "P5 bottleneck") == "PASS",
           "claim gpu on a GPU-bound report -> PASS")
    expect(status(run_checks(quiet, machines, expect_gpu="RTX 3080", report=radeon), "P2 gpu") == "FAIL",
           "expecting the RTX 3080 but the report rendered on the Radeon -> FAIL (the 2026-10-11 mistake)")
    expect(status(run_checks(quiet, machines, report=rtx.replace("renderer: ", "x: ").replace("renderer=", "x="),
                             expect_gpu="RTX"), "P2 gpu") == "FAIL",
           "a report without a renderer line -> FAIL")
    if known is not None:
        other = next(m["id"] for m in machines if m["id"] != known["id"])
        expect(status(run_checks(quiet, machines, baseline=known["id"]), "P1 machine") == "PASS",
               f"this machine vs its own baseline ({known['id']}) -> PASS")
        expect(status(run_checks(quiet, machines, baseline=other), "P1 machine") == "FAIL",
               f"this machine vs baseline {other} -> FAIL (the 2026-10-11 machine mix-up)")
        if known.get("power_plan"):
            expect(status(run_checks(dict(quiet, power_plan="Balanced-not-" + known["power_plan"]), machines),
                          "P3 power") == "FAIL", "a power plan other than the registry's -> FAIL")
    else:
        print(f"skip P1 / P3-plan cases: this machine ({facts.get('cpu')}) is not in machines.json")
    expect(status(run_checks(dict(quiet, battery_status=1), machines), "P3 power") == "FAIL",
           "BatteryStatus 1 (discharging) -> FAIL")
    busy = dict(quiet, load={"foreign_pct": 32.0, "top": [{"name": "python3.9", "core_pct": 803.0}]})
    p4 = next(m for c, s, m in run_checks(busy, machines) if c == "P4 load")
    expect(status(run_checks(busy, machines), "P4 load") == "FAIL" and "python3.9" in p4,
           "foreign load 32 % -> FAIL naming the busiest process (the 07:23 model1_tune job)")
    expect(check_during([{"label": "end", "foreign_pct": 3.0, "top": []},
                         {"label": "during #1", "foreign_pct": 40.0, "top": [{"name": "x", "core_pct": 600}]}], 15.0)[1] == "FAIL",
           "a load spike in the middle of a run -> FAIL (run INVALID)")
    hot = dict(quiet, nvidia={"name": "n", "pstate": "P0", "temp_c": "87", "clock_mhz": "900 MHz",
                              "clock_max_mhz": "2100 MHz", "event_reasons": "0x40", "slowdown": ["SW thermal slowdown"]})
    expect(status(run_checks(hot, machines), "P6 thermal") == "WARN", "NVIDIA thermal slowdown -> WARN")
    idle = dict(hot, nvidia=dict(hot["nvidia"], pstate="P3", clock_mhz="1245 MHz", event_reasons="0x4",
                                 slowdown=["SW power cap"]))
    expect(status(run_checks(idle, machines), "P6 thermal") == "PASS", "SW power cap at idle (P3) -> PASS, not judged")
    idle_thermal = dict(hot, nvidia=dict(hot["nvidia"], pstate="P3", clock_mhz="1245 MHz"))
    expect(status(run_checks(idle_thermal, machines), "P6 thermal") == "WARN",
           "SW thermal slowdown at idle (P3) -> WARN (only SW power cap is masked at idle)")
    live = facts["load"]
    expect(isinstance(live.get("foreign_pct"), (int, float)) and 0 <= live["foreign_pct"] <= 100,
           f"live foreign-load sample is a percentage ({live.get('foreign_pct')} %)")
    print(f"self-test: {'FAILED ' + str(len(fails)) if fails else 'PASSED'}")
    return 1 if fails else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--baseline-machine", metavar="ID")
    ap.add_argument("--expect-gpu", metavar="TEXT")
    ap.add_argument("--report", type=Path, metavar="FILE")
    ap.add_argument("--claim", choices=["gpu", "cpu", "frame"])
    ap.add_argument("--max-cpu-load", type=float, default=None,
                    help="override the machine's max_cpu_load_pct (default 8 %%, provisional)")
    ap.add_argument("--json", type=Path, metavar="OUT")
    ap.add_argument("--md", type=Path, metavar="OUT")
    ap.add_argument("--print", action="store_true", help="print the machine facts and exit")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)

    try:
        if args.self_test:
            return self_test()
        facts = collect()
    except (RuntimeError, OSError, ValueError, KeyError) as e:
        print(f"preflight: {e}", file=sys.stderr)
        return 3
    if args.print:
        print(json.dumps(facts, indent=2))
        return 0
    if args.claim and not args.report:
        print("preflight: --claim needs --report", file=sys.stderr)
        return 3
    report = args.report.read_text(encoding="utf-8") if args.report else None
    checks = run_checks(facts, load_machines(), baseline=args.baseline_machine, expect_gpu=args.expect_gpu,
                        report=report, claim=args.claim, max_cpu_load=args.max_cpu_load)
    md = markdown(facts, checks)
    print(md, end="")
    if args.json:
        args.json.write_text(json.dumps({"facts": facts, "checks": [
            {"id": c, "status": s, "detail": d} for c, s, d in checks]}, indent=2), encoding="utf-8")
    if args.md:
        args.md.write_text(md, encoding="utf-8")
    failed = [c for c, s, _ in checks if s == "FAIL"]
    if failed:
        print(f"PREFLIGHT FAIL: {', '.join(failed)} -- see .ignore/HARDWARE_ENVIRONMENT_WARNING.md", file=sys.stderr)
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main())
