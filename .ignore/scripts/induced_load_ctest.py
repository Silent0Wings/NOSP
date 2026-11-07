#!/usr/bin/env python3
"""Clean-build a variant tree, then run ctest 3 times with every core saturated (`induced-load-rerun`).

    python .ignore/scripts/induced_load_ctest.py --build-dir build-variants/gcc --cmake-bin DIR --out DIR [--jobs 1]

Works in a variant tree on purpose: a clean build of build/ would relink the binaries behind
recorded verdicts. Busy-loop processes are always stopped before exit.
Exit code: 0 all 3 runs green, 1 any run red or the build failed.
"""

from __future__ import annotations

import argparse
import multiprocessing as mp
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path


def burn() -> None:
    while True:
        pass


def log(msg: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--build-dir", type=Path, required=True)
    ap.add_argument("--cmake-bin", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--timeout", type=int, default=900, help="ctest per-test timeout, seconds")
    ap.add_argument("--jobs", type=int, default=0,
                    help="ctest -j value; 0 = one per core (the 2026-11-05 procedure). The owner's 2026-11-07 rule is 1.")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    cores = os.cpu_count() or 1
    jobs = args.jobs or cores
    cmake, ctest = str(args.cmake_bin / "cmake.exe"), str(args.cmake_bin / "ctest.exe")

    log(f"clean build of {args.build_dir}")
    t0 = time.perf_counter()
    with (args.out / "build.log").open("w", encoding="utf-8", errors="replace") as fh:
        rc = subprocess.run([cmake, "--build", str(args.build_dir), "--clean-first"], stdout=fh, stderr=subprocess.STDOUT).returncode
    summary = [f"cores: {cores}, ctest -j{jobs}", f"clean build rc {rc}, {time.perf_counter() - t0:.0f} s"]
    log(summary[-1])
    if rc != 0:
        (args.out / "run_summary.txt").write_text("\n".join(summary) + "\n", encoding="utf-8")
        return 1

    hogs = [mp.Process(target=burn, daemon=True) for _ in range(cores)]
    for h in hogs:
        h.start()
    log(f"{cores} busy-loop processes started")
    green = True
    try:
        for run in range(1, args.runs + 1):
            t0 = time.perf_counter()
            log(f"ctest run {run} of {args.runs}")
            path = args.out / f"ctest_run{run}.log"
            with path.open("w", encoding="utf-8", errors="replace") as fh:
                rc = subprocess.run([ctest, "--test-dir", str(args.build_dir), f"-j{jobs}", "--timeout", str(args.timeout)],
                                    stdout=fh, stderr=subprocess.STDOUT).returncode
            temp = args.build_dir / "Testing" / "Temporary"
            for name in ("LastTest.log", "LastTestsFailed.log"):
                if (temp / name).is_file():
                    shutil.copy(temp / name, args.out / f"{Path(name).stem}_run{run}.log")
            tail = [l.strip() for l in path.read_text(encoding="utf-8", errors="replace").splitlines() if "tests passed" in l or "(Failed)" in l or "(Not Run)" in l or "(Timeout)" in l]
            summary.append(f"run {run}: rc {rc}, {time.perf_counter() - t0:.0f} s; " + "; ".join(tail))
            log(summary[-1][:400])
            green = green and rc == 0
    finally:
        for h in hogs:
            h.terminate()
        for h in hogs:
            h.join(5)
        left = sum(h.is_alive() for h in hogs)
        summary.append(f"busy-loop processes left: {left}")
        log(summary[-1])
        (args.out / "run_summary.txt").write_text("\n".join(summary) + "\n", encoding="utf-8")
    return 0 if green else 1


if __name__ == "__main__":
    sys.exit(main())
