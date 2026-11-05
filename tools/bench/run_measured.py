#!/usr/bin/env python3
"""Run a measured command under the hardware preflight, with load sampled during
the run (.ignore/HARDWARE_ENVIRONMENT_WARNING.md).

Python 3, STDLIB ONLY. Windows.

    python tools/bench/run_measured.py --record-dir DIR [--record-prefix NAME]
        [--baseline-machine ID] [--expect-gpu TEXT] [--max-cpu-load PCT]
        [--sample-interval S] [--sampler {powershell,ctypes}] [--allow-preflight-fail]
        [--record-only] -- COMMAND ARGS...
    python tools/bench/run_measured.py --playground IDEA_DIR [run_all.bat args...]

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

Exit codes: the command's own code on a clean run (or with --record-only);
4 preflight FAIL (nothing launched); 6 the run was measured under foreign load;
3 bad usage / preflight could not run / the command could not be launched.
"""

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import preflight  # noqa: E402  (same folder; stdlib only)

EXIT_PREFLIGHT_FAIL = 4
EXIT_LOAD_INVALID = 6
EXIT_LAUNCH_FAILED = 3


def _utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def playground_target(idea, rest):
    idea = Path(idea).resolve()
    bat = idea / "run_all.bat"
    if not bat.is_file():
        raise ValueError(f"{bat} not found")
    mode = "quick" if "--quick" in rest else "full"
    record_dir = preflight.REPO / "playground" / "_output" / idea.name / mode
    # `call` keeps run_all.bat's exit code through cmd /c.
    return ["cmd", "/c", "call", str(bat), *rest], record_dir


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
    lines.append(preflight.markdown(data["facts_before"], [tuple(c) for c in data["checks_before"]],
                                    title="Before the run"))
    if data.get("check_during"):
        cid, st, msg = data["check_during"]
        lines += ["### During the run", "", "| Check | Status | Detail |", "|---|---|---|",
                  f"| {cid} | {st} | {msg} |", ""]
        lines += ["| Sample | UTC | Foreign load | Top foreign processes |", "|---|---|---|---|"]
        lines += [f"| {s['label']} | {s['utc']} | {s['foreign_pct']:g} % | {preflight._top(s)} |"
                  for s in data.get("samples", [])]
        if data.get("sample_errors"):
            lines.append(f"\nSampling errors: {'; '.join(data['sample_errors'])}")
    nv_a = data.get("nvidia_after")
    if nv_a:
        lines += ["", f"NVIDIA after the run: {nv_a['pstate']} {nv_a['temp_c']} C {nv_a['clock_mhz']} of "
                      f"{nv_a['clock_max_mhz']}, reasons {nv_a['event_reasons']}"
                      + (f" -- slowdown: {', '.join(nv_a['slowdown'])}" if nv_a.get("slowdown") else "")]
    if data.get("check_after"):
        cid, st, msg = data["check_after"]
        lines += ["", "| Check | Status | Detail |", "|---|---|---|", f"| {cid} | {st} | {msg} |"]
    path_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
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
    ap.add_argument("--max-cpu-load", type=float, default=None)
    ap.add_argument("--sample-interval", type=float, default=120.0)
    ap.add_argument("--sampler", choices=("powershell", "ctypes"), default="powershell",
                    help="foreign-load sampler: powershell (preflight.py) or ctypes (load_sampler.py)")
    ap.add_argument("--allow-preflight-fail", action="store_true")
    ap.add_argument("--record-only", action="store_true")
    ap.add_argument("--enforce", action="store_true", help="with --playground: gate instead of record-only")
    ap.add_argument("--playground", nargs=argparse.REMAINDER, metavar="IDEA_DIR [ARGS]")
    args = ap.parse_args(argv)

    record_only = args.record_only
    prefix = args.record_prefix
    if args.playground:
        if command:
            print("run_measured: --playground takes the run_all.bat arguments, not '-- COMMAND'", file=sys.stderr)
            return 3
        try:
            command, record_dir = playground_target(args.playground[0], args.playground[1:])
        except ValueError as e:
            print(f"run_measured: {e}", file=sys.stderr)
            return 3
        record_only = not args.enforce
        prefix = "hardware_run"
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
    for stale in (m_pre, m_load, m_launch):
        stale.unlink(missing_ok=True)

    # load_sampler loads kernel32/ntdll at import (Windows only): import it only for --sampler ctypes.
    sampler = None
    if args.sampler == "ctypes":
        import load_sampler  # noqa: E402  (same folder; stdlib only)
        sampler = load_sampler.sample_load

    machines = preflight.load_machines()
    try:
        facts = preflight.collect(sampler=sampler)
    except RuntimeError as e:
        print(f"run_measured: preflight could not run: {e}", file=sys.stderr)
        return 3
    checks = preflight.run_checks(facts, machines, baseline=args.baseline_machine, expect_gpu=args.expect_gpu,
                                  max_cpu_load=args.max_cpu_load)
    limit = preflight.load_limit(facts, machines, args.max_cpu_load)
    data = {"command": command, "started_utc": _utc(), "record_only": record_only, "load_limit_pct": limit,
            "load_sampler": args.sampler, "facts_before": facts, "checks_before": checks,
            "status": "RUNNING", "exit": None}
    pre_failed = [c for c, s, _ in checks if s == "FAIL"]
    print(preflight.markdown(facts, checks, title="Before the run"), end="")

    if pre_failed:
        m_pre.write_text(", ".join(pre_failed) + "\n", encoding="utf-8")
        if not (record_only or args.allow_preflight_fail):
            data.update(status=f"NOT RUN (preflight FAIL: {', '.join(pre_failed)})", exit=EXIT_PREFLIGHT_FAIL)
            write_record(md, js, data)
            print(f"PREFLIGHT FAIL: {', '.join(pre_failed)} -- nothing launched; record {md}", file=sys.stderr)
            return EXIT_PREFLIGHT_FAIL

    if sampler is not None:
        monitor = load_sampler.LoadMonitor([os.getpid()], args.sample_interval, sampler).start()
    else:
        monitor = preflight.LoadMonitor([os.getpid()], args.sample_interval).start()
    launch_error = None
    try:
        rc = subprocess.call(command)
    except OSError as e:
        launch_error = f"{command[0]}: {e}"
        print(f"run_measured: cannot launch {launch_error}", file=sys.stderr)
        rc = EXIT_LAUNCH_FAILED
    # NVIDIA state read right after the command exits, BEFORE the end load sample
    # (monitor.stop() takes ~2.5 s more); the GPU may already be idle by then.
    nv_after = preflight.nvidia_state()
    samples = monitor.stop()
    during = preflight.check_during(samples, limit)
    data.update(ended_utc=_utc(), duration_s=monitor.duration_s, command_exit=None if launch_error else rc,
                launch_error=launch_error, samples=samples,
                sample_errors=monitor.errors, check_during=during, nvidia_after=nv_after,
                check_after=list(preflight.check_after_run(nv_after)))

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
    write_record(md, js, data)
    if launch_error:
        print(f"run_measured: {state}; record {md}", file=sys.stderr)
        return exit_code
    print(f"run_measured: {state}; command exit {rc}; record {md}", file=sys.stderr if invalid else sys.stdout)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
