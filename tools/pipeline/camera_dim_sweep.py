#!/usr/bin/env python3
"""camera_dim_sweep.py -- command planner for the orbit target / FOV / roll sweeps.

Backlog entry `orbit-target-fov-roll-sweeps`, plan
.ignore/implementation/plan_orbit_target_fov_roll_sweeps.md (section 2.5, 4).

What it does: builds the exact `nosp_datagen` + `nosp_headroom_audit` command list
for one or all camera-dimension sweeps (one dimension varies, everything else is
the 1x-shell reference), estimates the cost from the measured per-view time, and
PRINTS THE ESTIMATE AND EXITS 3 unless --approved is passed (standing rule: no
long runs without the user's go). It NEVER executes a datagen or audit command:
with --approved it prints the commands and writes them to
<out-dir>/<DIM>_sweep_commands.txt for the user (or a later stage) to run.

Without --approved nothing is written.

Exit codes: 0 commands emitted (--approved) / check passed, 2 usage, 3 not
approved (plan printed, nothing written), 4 --check-provenance found a roll
dataset whose pose_quat_convention is not "basis" (the roll sweep would alias).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Sequence

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_NOT_APPROVED = 3
EXIT_ALIASING = 4

DEFAULT_OUT_DIR = Path(".ignore/benchmark_results/camera_dim_sweeps")
# Measured scale of the plan (250 views ~ 15 s per configuration at the 1x shell).
DEFAULT_MS_PER_VIEW = 50.0
ASPECT_16_9 = "1.7777778"

FOV_VALUES = (20, 30, 45, 60, 75, 90)
TARGET_DELTAS = (0.25, 0.5, 1.0)
TARGET_BEARINGS = tuple(range(0, 360, 45))
ROLL_SQUARE = (0, 15, 30, 45, 60, 75, 90, 180)
ROLL_WIDE = (0, 45, 90)

PHASE_VIEWS = {"A": 250, "B": 1000}
PHASE_SHELLS = {"A": 1, "B": 3}  # Phase B adds the 0.4x and 4x shells
PHASE_B_SCALES = "0.4,1,4"

DIMENSIONS = ("fov", "target", "roll")


class Config:
    """One dataset to collect: a name and the extra nosp_datagen flags."""

    def __init__(self, name: str, flags: Sequence[str], note: str = "") -> None:
        self.name = name
        self.flags = list(flags)
        self.note = note


def _fmt(v: float) -> str:
    return ("%g" % v)


def configs_for(dim: str) -> List[Config]:
    """The configurations of a sweep, known-answer rows first (they gate the rest)."""
    out: List[Config] = []
    if dim == "fov":
        # 45 deg / P1 is the reference. P1 = fixed_radius (AutoRadius at 45), P2 = refit.
        for f in FOV_VALUES:
            out.append(Config(f"fov_{f}_p1", ["--fovy", _fmt(f), "--fit-mode", "fixed_radius"],
                              "reference" if f == 45 else ""))
        for f in FOV_VALUES:
            out.append(Config(f"fov_{f}_p2", ["--fovy", _fmt(f), "--fit-mode", "refit"]))
    elif dim == "target":
        out.append(Config("target_ref", [], "reference (pan 0)"))
        for d in TARGET_DELTAS:
            for b in TARGET_BEARINGS:
                out.append(Config(f"target_d{_fmt(d)}_b{b}",
                                  ["--target-offset", _fmt(d), "--target-bearing-deg", str(b)]))
    elif dim == "roll":
        # Gate rows (aspect 1.0, 90-degree multiples must permute the ray grid) first.
        for r in (0, 90, 180):
            out.append(Config(f"roll_a1_{r}", ["--roll-deg", str(r)], "known-answer row"))
        for r in ROLL_SQUARE:
            if r in (0, 90, 180):
                continue
            out.append(Config(f"roll_a1_{r}", ["--roll-deg", str(r)]))
        for r in ROLL_WIDE:
            out.append(Config(f"roll_a16x9_{r}", ["--aspect", ASPECT_16_9, "--roll-deg", str(r)]))
    else:
        raise ValueError(f"unknown dimension {dim!r}")
    return out


def datagen_command(datagen: str, out_dir: Path, cfg: Config, phase: str, rays: int, seed: int,
                    threads: int, mesh: str) -> List[str]:
    cmd = [datagen, "--out", str(out_dir / f"{cfg.name}.nospds"),
           "--views", str(PHASE_VIEWS[phase]), "--rays", str(rays), "--seed", str(seed)]
    if threads:
        cmd += ["--threads", str(threads)]
    if mesh:
        cmd += ["--mesh", mesh]
    if phase == "B":
        cmd += ["--radius-scales", PHASE_B_SCALES]
    return cmd + cfg.flags


def reference_config(configs: Sequence[Config]) -> Config:
    """The config whose note starts with "reference" (fov: 45 deg / P1), else the first."""
    for c in configs:
        if c.note.startswith("reference"):
            return c
    return configs[0]


def audit_command(audit: str, out_dir: Path, dim: str, configs: Sequence[Config]) -> List[str]:
    # Every dataset, the reference FIRST, goes in --datasets: the audit's `file`
    # groups (and the regret matrix) are built from --datasets only, and without
    # --dataset the first entry becomes the primary. Passing the reference as
    # --dataset would leave it out of every group and every rho_ref,X.
    ref = reference_config(configs)
    ordered = [ref] + [c for c in configs if c is not ref]
    files = ",".join(str(out_dir / f"{c.name}.nospds") for c in ordered)
    cmd = [audit, "--datasets", files,
           "--group-by", "file", "--ci", "--transfer-regret", "--framing",
           "--out", str(out_dir / f"{dim.upper()}_sweep_audit")]
    return cmd


def estimate_seconds(n_configs: int, phase: str, ms_per_view: float) -> float:
    return n_configs * PHASE_VIEWS[phase] * PHASE_SHELLS[phase] * ms_per_view / 1000.0


def _human(seconds: float) -> str:
    if seconds < 90:
        return f"{seconds:.0f} s"
    return f"{seconds / 60.0:.1f} min"


def quote(cmd: Sequence[str]) -> str:
    return " ".join(f'"{c}"' if (" " in c or not c) else c for c in cmd)


def check_provenance(directory: Path) -> int:
    """A roll sweep refuses to be interpreted unless every rolled dataset records
    pose_quat_convention "basis" (plan 1.4.1: otherwise rolls alias in the 7D features)."""
    bad: List[str] = []
    seen = 0
    for p in sorted(directory.glob("roll_*.nospds.provenance.json")):
        prov: Dict[str, object] = json.loads(p.read_text(encoding="utf-8"))
        seen += 1
        roll = float(prov.get("orbit_roll_deg", 0.0))
        conv = prov.get("pose_quat_convention", "direction_yaw_pitch")
        if roll != 0.0 and conv != "basis":
            bad.append(f"{p.name}: roll {roll} but pose_quat_convention={conv!r}")
    if bad:
        print("REFUSED: roll datasets whose quaternion cannot represent roll:", file=sys.stderr)
        for b in bad:
            print("  " + b, file=sys.stderr)
        return EXIT_ALIASING
    print(f"provenance check: {seen} roll dataset(s) OK")
    return EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dim", choices=DIMENSIONS + ("all",), default="all")
    ap.add_argument("--phase", choices=("A", "B"), default="A",
                    help="A: N=250, 1x shell (default). B: N=1000 + 0.4x/4x shells; only for a "
                         "dimension whose Phase A pooled gain CI lower bound is >= 1 %%")
    ap.add_argument("--rays", type=int, default=64)
    ap.add_argument("--seed", type=int, default=1337)
    ap.add_argument("--threads", type=int, default=0, help="0 = datagen default (hardware)")
    ap.add_argument("--mesh", default="", help="mesh OBJ (default: canonical Stanford Bunny)")
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    ap.add_argument("--datagen", default="build/bin/nosp_datagen")
    ap.add_argument("--audit", default="build/bin/nosp_headroom_audit")
    ap.add_argument("--ms-per-view", type=float, default=DEFAULT_MS_PER_VIEW,
                    help="measured per-view time of the 1x shell (default %(default)s)")
    ap.add_argument("--approved", action="store_true",
                    help="the user approved this phase: print and write the commands "
                         "(they are still never run by this script)")
    ap.add_argument("--check-provenance", type=Path, metavar="DIR",
                    help="verify the roll datasets in DIR record the basis quaternion, then exit")
    args = ap.parse_args(argv)

    if args.check_provenance is not None:
        return check_provenance(args.check_provenance)
    if args.rays < 1 or args.ms_per_view <= 0:
        print("--rays must be >= 1 and --ms-per-view > 0", file=sys.stderr)
        return EXIT_USAGE

    dims = list(DIMENSIONS) if args.dim == "all" else [args.dim]
    plan: Dict[str, List[Config]] = {d: configs_for(d) for d in dims}

    total = 0.0
    print(f"camera_dim_sweep: phase {args.phase}, N={PHASE_VIEWS[args.phase]} directions"
          f"{' x 3 shells (' + PHASE_B_SCALES + ')' if args.phase == 'B' else ' (1x shell)'}, "
          f"{args.rays}x{args.rays} rays, seed {args.seed}")
    for d in dims:
        secs = estimate_seconds(len(plan[d]), args.phase, args.ms_per_view)
        total += secs
        print(f"  {d.upper():7s} {len(plan[d]):3d} configurations  ~{_human(secs)} "
              f"({len(plan[d]) * PHASE_VIEWS[args.phase] * PHASE_SHELLS[args.phase]} views at "
              f"{args.ms_per_view:g} ms)")
    print(f"  TOTAL   estimated {_human(total)} of datagen (audits not included)")

    if not args.approved:
        print("NOT APPROVED: nothing written, nothing run. Re-run with --approved once the user "
              "has approved this phase.", file=sys.stderr)
        return EXIT_NOT_APPROVED

    args.out_dir.mkdir(parents=True, exist_ok=True)
    for d in dims:
        lines: List[str] = [f"# {d.upper()} sweep, phase {args.phase}; run in order "
                            f"(known-answer rows first). Generated by camera_dim_sweep.py; not executed by it."]
        for cfg in plan[d]:
            if cfg.note:
                lines.append(f"# {cfg.name}: {cfg.note}")
            lines.append(quote(datagen_command(args.datagen, args.out_dir, cfg, args.phase, args.rays,
                                               args.seed, args.threads, args.mesh)))
        if d == "roll":
            lines.append(f"python tools/pipeline/camera_dim_sweep.py --check-provenance {args.out_dir}")
        lines.append(quote(audit_command(args.audit, args.out_dir, d, plan[d])))
        text = "\n".join(lines) + "\n"
        path = args.out_dir / f"{d.upper()}_sweep_commands.txt"
        path.write_text(text, encoding="utf-8")
        print(text)
        print(f"wrote {path}")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
