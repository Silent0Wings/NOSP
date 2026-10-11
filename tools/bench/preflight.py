#!/usr/bin/env python3
"""Hardware preflight for timing runs (.ignore/HARDWARE_ENVIRONMENT_WARNING.md).

Python 3, STDLIB ONLY. Windows (machine facts come from CIM through PowerShell).

Why: on 2026-10-11 a benchmark ran on the wrong GPU (the Radeon iGPU of a hybrid
laptop instead of its RTX 3080), on a different machine than the evidence it was
compared with, and the RTX run was CPU-starved, which invalidates GPU timestamp
intervals. Nothing stopped it. This script makes those checks mechanical.

Checks (each PASS / WARN / FAIL; any FAIL -> exit 4):
  P1 machine    the CPU is a known machine of .ignore/benchmark_results/machines.json;
                with --baseline-machine ID it must BE that machine (FAIL otherwise).
                Unknown machine: WARN (record it before citing numbers).
  P2 gpu        hybrid machine (> 1 physical GPU) without --expect-gpu: WARN.
                With --expect-gpu TEXT and a --report: the report's GL renderer
                must contain TEXT (FAIL otherwise); without a report the
                expectation is checked later by the caller.
  P3 power      on battery: FAIL. No battery (desktop): PASS.
  P4 load       mean CPU load over 3 samples above --max-cpu-load (default 15 %,
                PROPOSED): FAIL. Another heavy job is running.
  P5 bottleneck only with --report and --claim: for a nosp_neural_index_demo
                --bench-gpu timer report, GPU Bunnies <= CPU Draw Submit means the
                GPU waits for the CPU (GPU-STARVED). --claim gpu + starved: FAIL;
                --claim cpu + GPU-bound: WARN.
P6 (the code that produced a compared number existed when it was measured) is a
git question this script cannot answer; the warning file keeps it manual.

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
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
MACHINES = REPO / ".ignore" / "benchmark_results" / "machines.json"
DEFAULT_MAX_CPU_LOAD = 15.0  # percent; PROPOSED in the warning file section 3

# Win32_Battery.BatteryStatus values that mean "running on battery".
ON_BATTERY = {1, 4, 5}
# Display adapters that are not a GPU a benchmark can run on.
NON_GPU = re.compile(r"virtual|basic display|remote|mirage|parsec|meta ", re.IGNORECASE)

_PS = r"""
$ErrorActionPreference = 'Stop'
$p = Get-CimInstance Win32_Processor | Select-Object -First 1
$load = @()
for ($i = 0; $i -lt 3; $i++) {
  $load += [double]((Get-CimInstance Win32_Processor | Measure-Object LoadPercentage -Average).Average)
  if ($i -lt 2) { Start-Sleep -Milliseconds 700 }
}
$bat = Get-CimInstance Win32_Battery | Select-Object -First 1
$plan = (powercfg /getactivescheme) -join ' '
[pscustomobject]@{
  cpu = $p.Name.Trim()
  cores = $p.NumberOfCores
  threads = $p.NumberOfLogicalProcessors
  ram_gb = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1)
  os = ((Get-CimInstance Win32_OperatingSystem).Caption + ' ' + (Get-CimInstance Win32_OperatingSystem).Version)
  gpus = @(Get-CimInstance Win32_VideoController | ForEach-Object { [pscustomobject]@{ name = $_.Name; driver = $_.DriverVersion } })
  battery_status = if ($bat) { [int]$bat.BatteryStatus } else { $null }
  power_plan = $plan
  cpu_load_samples = $load
} | ConvertTo-Json -Depth 4
"""


def collect():
    """Machine facts of THIS machine, read through CIM. Raises RuntimeError."""
    try:
        proc = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", _PS],
                              capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        raise RuntimeError(f"cannot run PowerShell: {e}")
    if proc.returncode != 0:
        raise RuntimeError(f"PowerShell failed: {proc.stderr.strip()}")
    facts = json.loads(proc.stdout)
    m = re.search(r"\(([^)]*)\)\s*$", facts.get("power_plan") or "")
    facts["power_plan"] = m.group(1) if m else (facts.get("power_plan") or "").strip()
    facts["collected_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return facts


def physical_gpus(facts):
    return [g for g in facts.get("gpus", []) if not NON_GPU.search(g.get("name") or "")]


def load_machines(path=MACHINES):
    return json.loads(Path(path).read_text(encoding="utf-8"))["machines"]


def identify(facts, machines):
    for m in machines:
        if m["cpu"].strip().lower() == (facts.get("cpu") or "").strip().lower():
            return m
    return None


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


def run_checks(facts, machines, *, baseline=None, expect_gpu=None, report=None, claim=None,
               max_cpu_load=DEFAULT_MAX_CPU_LOAD):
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

    gpus = physical_gpus(facts)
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

    bs = facts.get("battery_status")
    if bs is None:
        res.append(("P3 power", "PASS", f"no battery (mains); plan {facts.get('power_plan')}"))
    elif bs in ON_BATTERY:
        res.append(("P3 power", "FAIL", f"on battery (BatteryStatus {bs}): plug in, battery runs throttle"))
    else:
        res.append(("P3 power", "PASS", f"AC (BatteryStatus {bs}); plan {facts.get('power_plan')}"))

    samples = [float(x) for x in (facts.get("cpu_load_samples") or [])]
    if not samples:
        res.append(("P4 load", "WARN", "CPU load not readable"))
    else:
        mean = sum(samples) / len(samples)
        status = "FAIL" if mean > max_cpu_load else "PASS"
        res.append(("P4 load", status, f"mean CPU load {mean:.1f} % over {len(samples)} samples (limit {max_cpu_load:g} %)"))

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
    return res


def markdown(facts, checks):
    lines = ["### Hardware preflight (`tools/bench/preflight.py`)",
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

    pr, pt = parse_report(radeon), parse_report(rtx)
    expect(pr["renderer"] == "AMD Radeon(TM) Graphics", "Radeon report: renderer from the GPU timer header")
    expect(pt["renderer"] == "NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2", "RTX report: renderer from the renderer: line")
    expect(pr["gpu_bunnies_ms"] > pr["draw_submit_ms"], "Radeon cap 2000 is GPU-bound")
    expect(pt["gpu_bunnies_ms"] <= pt["draw_submit_ms"], "RTX cap 2000 is GPU-STARVED")

    def status(checks, cid):
        return next(st for c, st, _ in checks if c == cid)

    quiet = dict(facts, cpu_load_samples=[0.0])  # isolate from this machine's current load
    expect(status(run_checks(quiet, machines, expect_gpu="RTX 3080", report=rtx, claim="gpu"), "P5 bottleneck") == "FAIL",
           "claim gpu on a starved report -> FAIL")
    expect(status(run_checks(quiet, machines, expect_gpu="Radeon", report=radeon, claim="gpu"), "P5 bottleneck") == "PASS",
           "claim gpu on a GPU-bound report -> PASS")
    expect(status(run_checks(quiet, machines, expect_gpu="RTX 3080", report=radeon), "P2 gpu") == "FAIL",
           "expecting the RTX 3080 but the report rendered on the Radeon -> FAIL (the 2026-10-11 mistake)")
    expect(status(run_checks(quiet, machines, report=rtx.replace("renderer: ", "x: ").replace("renderer=", "x="),
                             expect_gpu="RTX"), "P2 gpu") == "FAIL",
           "a report without a renderer line -> FAIL")
    known = identify(facts, machines)
    if known is not None:
        other = next(m["id"] for m in machines if m["id"] != known["id"])
        expect(status(run_checks(quiet, machines, baseline=known["id"]), "P1 machine") == "PASS",
               f"this machine vs its own baseline ({known['id']}) -> PASS")
        expect(status(run_checks(quiet, machines, baseline=other), "P1 machine") == "FAIL",
               f"this machine vs baseline {other} -> FAIL (the 2026-10-11 machine mix-up)")
    else:
        print(f"skip P1 baseline cases: this machine ({facts.get('cpu')}) is not in machines.json")
    on_batt = dict(quiet, battery_status=1)
    expect(status(run_checks(on_batt, machines), "P3 power") == "FAIL", "BatteryStatus 1 (discharging) -> FAIL")
    busy = dict(facts, cpu_load_samples=[90.0, 95.0, 92.0])
    expect(status(run_checks(busy, machines), "P4 load") == "FAIL", "CPU load 92 % -> FAIL")
    print(f"self-test: {'FAILED ' + str(len(fails)) if fails else 'PASSED'}")
    return 1 if fails else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--baseline-machine", metavar="ID")
    ap.add_argument("--expect-gpu", metavar="TEXT")
    ap.add_argument("--report", type=Path, metavar="FILE")
    ap.add_argument("--claim", choices=["gpu", "cpu", "frame"])
    ap.add_argument("--max-cpu-load", type=float, default=DEFAULT_MAX_CPU_LOAD)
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
