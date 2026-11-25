"""
Idea 180 (build 2026-11-24): two-layer inference on a copy of the onion-cache winners' logic. Layer 1 answers the frame
as winners 160 and 165 do (zone test, the network on a miss). Layer 2 predicts the ZONE the camera is heading to and
runs the network for it ahead of time, into a spare list, so the frame that changes zone finds its answer ready.
Judged on whole frame time, prefetch work counted. Nothing is trained: the networks are idea 149's, read only.

The tool is this idea's build (cpp/, build-variants/x180, pinned): a copy of winner 165's tool plus the arms `two`,
`pf158` and `two_off`. The winners' own binaries (build-variants/x149 for 160, x165) are run for the same-as-winner
count check only.

Stages (the pipeline engine of playground/_shared):

    source     the pins (tools, weights, held lists, meshes, poses, idea 101's state, idea 163's path rules), then the
               meshes and held-out rows read from idea 101's recorded state; never re-run
    rule       the record of step 1 (scripts/rule_sim.py, CPU only): the early-stop checks of the plan must not trigger
    tool       the tool's self-check; the same-as-winner counts on one held view (V2 against winner 160's binary, the
               onion arm against winner 165's, layer 2 off against both); the tool's two-layer counts against the rule
               on 3 held views
    split      held-out views: idea 149's rows. Tuning views: 24 directions drawn at least 5 degrees from every
               held-out direction (idea 165's draw, seed 165), written as extra poses
    paths      the camera paths as path files: idea 163's six settings (its own rules, loaded by path), the momentum
               walk and the no-momentum walk; winner 160's own path is the tool's built-in path
    tune       TUNING views only: lead, split and confidence share of layer 2, by two160's whole frame time on both
               gate paths; one setting, frozen (sha256) before any held-out timing
    estimate   the full-run minutes scaled from the measured tuning rounds; stops a full run far over 3 hours, loudly
    timing     held-out views, per mesh, path and seed: whole, live, live_b (A/A), V2, two160, pf158 in one run of the
               tool; the onion (winner 165's setting) and two165 in a second run (reported). The two gate paths run
               every mesh and every seed; the reported paths run the first mesh of each tier, without the A/A pair
    profile    one GPU timer query per frame (the tool's frames mode) on the gate paths: p50, p95, p99 (reported)
    shots      screenshots: every arm on 3 views per tier, at a hit frame and at the frame after a zone change
    score      per tier: the gate's three ratios with bootstrap ranges, the A/A control, and the reported tables
    summary    gate_summary.md; the decision by GATE_SPEC per tier; a quick run never decides

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]

Plan: .ignore/implementation/plan_180_two_layer_prefetch_onion.md. Gate: configs/gate.yaml (option A, owner 2026-11-24).
"""
from __future__ import annotations

import csv
import functools
import glob
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402
import gate_math as G  # noqa: E402
import paths as PA  # noqa: E402
import tool_replay as TR  # noqa: E402
import tuning as TU  # noqa: E402
import two_layer_rule as R  # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "two_layer.json").read_text(encoding="utf-8"))
TOOL = fc.REPO / CFG["tool"]
REF_160 = fc.REPO / CFG["reference_tool_160"]
REF_165 = fc.REPO / CFG["reference_tool_165"]
SEEDS = [int(s) for s in CFG["seeds"]]
FRAMES = int(CFG["frames"])
GATE_PATHS: Tuple[str, str] = (CFG["gate_paths"][0], CFG["gate_paths"][1])  # winner 160's own path, the 0.5 degree path
OWN, FAST = GATE_PATHS
PATH_SEED = int(CFG["path_seed"])
TUNE_SEED = int(CFG["tuning"]["draw"]["seed"])
TUNE_N = int(CFG["tuning"]["draw"]["count"])
TUNE_SEP = float(CFG["tuning"]["draw"]["min_separation_deg"])
ESTIMATE_LIMIT_MIN = float(CFG["estimate_limit_minutes"])
ESTIMATE_STOP_FACTOR = float(CFG["estimate_stop_factor"])
STEP1_RECORD = fc.REPO / "playground" / "_output" / IDEA.name / "step1_rule_sim" / "rule_sim.json"
ARMS_A = ("whole", "live", "live_b", "v2", "two160", "pf158")   # one run of the tool: winner 160's cache setting
ARMS_GATE = ("whole", "live", "live_b", "v2", "two160")         # the gate paths' second and third seed: the gated arms
ARMS_REP = ("whole", "v2", "two160", "pf158")                   # the reported paths: no A/A pair
ARMS_B = ("onion", "two165")                                     # a second run: winner 165's cache setting

GATE = (
    "CONFIRMED by the owner 2026-11-24 (option A of the plan): for every size tier (T100k, T250k, T500k), on the 9 tier "
    "meshes and the held-out views of idea 149, each view walked as a camera path (cold pass then warm pass), taking each "
    "mesh's worst of 3 seeds: on winner 160's own path AND on idea 163's 0.5 degrees per frame path, the median over the "
    "tier's meshes of two160's average whole frame time (every cost counted, prefetch work included) is below V2 (winner "
    "160's setting) timed in the same tool and the same run; on winner 160's own path it is also below the plain "
    "whole-mesh draw; and the upper end of the 95 % bootstrap range (10000 resamples of the held-out views, seed 20261109, "
    "the same view indices for every mesh of the tier) is below 1 for each of the three. A/A control (the live baseline "
    "twice, adjacent, alternating) must be within 0.25 % of 1 with a half-width of at most 0.5 % on both paths, else "
    "INCOMPLETE; the RTX 3080 renderer is required, else INCOMPLETE. Holes, spikes (p95, p99), two165 against winner 165, "
    "the 2 degrees per frame path, the jump settings and the walks are reported only."
)
DECLARED = "Gate option A, confirmed by the owner 2026-11-24 (configs/gate.yaml)"

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("own_ratio_vs_v2", "<", 1.0), Criterion("own_ci_upper_vs_v2", "<", 1.0),
              Criterion("own_ratio_vs_whole", "<", 1.0), Criterion("own_ci_upper_vs_whole", "<", 1.0),
              Criterion("fast_ratio_vs_v2", "<", 1.0), Criterion("fast_ci_upper_vs_v2", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=3,
    model_scored=False,  # a cache with a prefetch rule: its numbers are timed frames, not a model's predictions
    baseline="winner 160's V2 setting and the plain whole-mesh draw, timed in the same tool and the same run",
    notes="one row per size tier; holes, spikes, two165, the fast and jump paths and the walks are reported, not gated",
)

_STATE: Dict[str, Any] = {}


def guarded(fn):
    """A ValueError or KeyError from a rule or a file ends the stage as StepFailed (a verdict, not a traceback)."""
    @functools.wraps(fn)
    def run(ctx: Context):
        try:
            return fn(ctx)
        except (ValueError, KeyError, PermissionError) as e:
            raise fc.StepFailed(f"{fn.__name__}: {e}") from e
    return run


# ---- inputs ----------------------------------------------------------------------------------------------

def _state() -> Dict[str, Any]:
    if "state" not in _STATE:
        _STATE["state"] = json.loads((fc.REPO / CFG["source_state"]["path"]).read_text(encoding="utf-8"))
    return _STATE["state"]


def _mesh(m: str) -> Dict[str, Any]:
    """Idea 101's recorded source for one mesh: rig, unit, tier, the held-out rows (ids of idea 95's poses)."""
    e = _state()["stages"]["source"]["outputs"]["meshes"][m]
    return {"tier": e["tier"], "rig": [float(v) for v in e["rig_centre"]], "unit": float(e["unit_radius"]),
            "held": [int(v) for v in e["cap_far_rows"]]}


def _obj(m: str) -> str:
    return str(fc.REPO / CFG["mesh_obj"][m]["path"])


def _poses_csv(m: str) -> str:
    return str(fc.REPO / CFG["poses"][m]["path"])


def _poses(m: str) -> List[List[float]]:
    """Idea 95's poses for one mesh: index, eye, target, up, fovy, azimuth, elevation, radius (the CSV's columns)."""
    rows = []
    for line in Path(_poses_csv(m)).read_text(encoding="utf-8").splitlines():
        if not line or line[0] in "#i":
            continue
        rows.append([float(v) for v in line.split(",")])
    return rows


def pin_entries() -> List[Tuple[Path, str]]:
    """Every pinned file of the config with its sha256."""
    entries = [(TOOL, CFG["tool_sha256"]), (fc.REPO / CFG["rule_check_tool"], CFG["rule_check_tool_sha256"]),
               (REF_160, CFG["reference_tool_160_sha256"]), (REF_165, CFG["reference_tool_165_sha256"]),
               (fc.REPO / CFG["jumpy_core"], CFG["jumpy_core_sha256"]),
               (fc.REPO / CFG["source_state"]["path"], CFG["source_state"]["sha256"])]
    for block in ("weights", "held_rows", "mesh_obj", "poses"):
        entries += [(fc.REPO / e["path"], e["sha256"]) for e in CFG[block].values()]
    return entries


def _check_pins() -> None:
    for path, want in pin_entries():
        if not path.is_file():
            raise fc.StepFailed(f"pinned file missing: {path}")
        if fc.sha256_file(path) != want:
            raise fc.StepFailed(f"pinned file changed: {path}")


def _net(mesh: str, seed: int) -> str:
    """Idea 149's network of one mesh and seed ('all' kind: the one the V2 arm runs)."""
    return str(fc.REPO / CFG["weights"][f"{mesh}_seed{seed}_all"]["path"])


# ---- tool arguments --------------------------------------------------------------------------------------

def cache_args(setting: Dict[str, Any]) -> List[str]:
    """Layer 1: the winners' cache setting (anchors, zone, store). Linear search and the per-view reset always."""
    if setting.get("search", "linear") != "linear" or setting.get("protocol", "per_view") != "per_view":
        raise ValueError("a two-layer arm needs linear search and the per-view protocol")
    return ["--anchors", str(int(setting["K"])), "--search", "linear", "--protocol", "view", "--store", str(setting.get("store", "ring")),
            "--zone-deg", f"{float(setting['zone_deg']):g}", "--shells-per-octave", f"{float(setting['shells_per_octave']):g}"]


def layer2_args(l2: Dict[str, Any]) -> List[str]:
    """Layer 2's settings as tool arguments (the same names as tool_replay.py)."""
    return ["--lead", str(int(l2["lead"])), "--split", str(int(l2["split"])), "--share", f"{float(l2['share']):g}",
            "--margin", f"{float(l2['margin']):g}", "--accel", "1" if l2["use_accel"] else "0",
            "--keep-retired", "1" if l2["keep_retired"] else "0", "--pf-ahead", str(int(CFG["pf158"]["ahead"])),
            "--sleep-window", str(int(l2["window"])), "--sleep-min", str(int(l2["min_outcomes"])),
            "--sleep-frames", str(int(l2["sleep_frames"]))]


def rule_config(setting: Dict[str, Any], l2: Dict[str, Any], mode: str) -> R.TwoLayerConfig:
    """The Python rule's config for a cache setting and layer-2 settings (the tool's arm of the same settings)."""
    return R.TwoLayerConfig(K=int(setting["K"]), zone_deg=float(setting["zone_deg"]),
                            shells_per_octave=float(setting["shells_per_octave"]), store=str(setting.get("store", "ring")),
                            mode=mode, lead=int(l2["lead"]), split=int(l2["split"]), share=float(l2["share"]),
                            margin=float(l2["margin"]), use_accel=bool(l2["use_accel"]), keep_retired=bool(l2["keep_retired"]),
                            ahead_158=int(CFG["pf158"]["ahead"]), window=int(l2["window"]),
                            min_outcomes=int(l2["min_outcomes"]), sleep_frames=int(l2["sleep_frames"]))


def layer2_setting(point: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """The config's layer-2 settings, with a tuning point's lead, split and share put in."""
    l2 = {k: v for k, v in CFG["layer2"].items() if not k.startswith("_") and k != "second_candidate"}
    if point:
        l2.update({"lead": int(point["lead"]), "split": int(point["split"]), "share": float(point["share"])})
    R.TwoLayerConfig(mode="arc", **{k: l2[k] for k in ("lead", "split", "share", "margin", "use_accel", "keep_retired",
                                                       "window", "min_outcomes", "sleep_frames")})  # validates
    return l2


def tuning_grid(quick: bool) -> List[Dict[str, Any]]:
    """The tuning points: lead x split x share, a split never above its lead."""
    if quick:
        return [dict(p) for p in CFG["tuning"]["quick_grid"]]
    g = CFG["tuning"]["grid"]
    return [{"lead": int(lead), "split": int(split), "share": float(share)}
            for lead in g["lead"] for split in g["split"] if int(split) <= int(lead) for share in g["share"]]


def arm_specs(names: Tuple[str, ...], net: str) -> List[str]:
    """The tool's --arm values for the named arms."""
    kinds = {"whole": "whole", "live": "live", "live_b": "live", "v2": f"v2:{net}", "two160": f"two:{net}",
             "pf158": f"pf158:{net}", "onion": f"onion:{net}", "two165": f"two:{net}", "two_off": f"two_off:{net}"}
    return [f"{n}={kinds[n]}" for n in names]


def _common(mode: str, mesh: str, rig: List[float], unit: float, poses_csv: str, rows_file: str, out: str, *,
            repeats: int, warmup: int, path_file: Optional[str]) -> List[str]:
    args = ["--mode", mode, "--mesh", _obj(mesh), "--max-group", "64",
            "--rig", ",".join(f"{v:.9g}" for v in rig), "--unit", f"{unit:.9g}", "--poses", poses_csv,
            "--rows", rows_file, "--out", out, "--width", "1024", "--height", "1024", "--hiz-base", "512",
            "--hiz-levels", "4", "--frames", str(FRAMES),
            "--warmup", str(warmup), "--repeats", str(repeats), "--order-seed", str(int(CFG["tuning"]["draw"]["seed"]) + 20261180),
            "--slots", "64", "--verify-every", "16", "--verify-mod", "8",
            "--fallback-limit", "64", "--warm-cycles", str(int(CFG["warm_cycles"])), "--audit-stride", "4"]
    if path_file is None:
        args += ["--path-amp", str(CFG["path_amp_deg"])]
    else:
        args += ["--path-file", path_file]
    return args


def _run_tool(exe: str, mode: str, mesh: str, rows: List[int], poses_csv: str, arms: List[str], args: List[str],
              out_dir: Path, tag: str, *, rig: List[float], unit: float, repeats: int, warmup: int,
              path_file: Optional[str] = None, prime: bool = True) -> Dict[str, Any]:
    """One tool process. Returns the output prefix and the seconds it took. `prime`: the first view is run twice (the
    first copy primes the process; the parsers keep the last copy of a view), as idea 165's flow does."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rows_file = out_dir / f"{tag}_rows.txt"
    rows_file.write_text("".join(f"{v}\n" for v in ([rows[0]] if prime else []) + list(rows)), encoding="utf-8")
    prefix = out_dir / tag
    cmd = [exe] + _common(mode, mesh, rig, unit, poses_csv, str(rows_file), str(prefix), repeats=repeats, warmup=warmup,
                          path_file=path_file)
    for spec in arms:
        cmd += ["--arm", spec]
    cmd += args
    t0 = time.perf_counter()
    proc = fc.run(cmd, log=out_dir / f"{tag}.log", ok_codes=(0, 3, 5))
    seconds = time.perf_counter() - t0
    if proc.returncode == 3:
        raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
    if proc.returncode == 5:
        raise Incomplete(f"{mesh}: BLOCKED: the GL context cannot run the compute passes")
    return {"prefix": str(prefix), "seconds": seconds}


def _run_time(exe: str, mesh: str, rows: List[int], poses_csv: str, arms: List[str], args: List[str], out_dir: Path,
              tag: str, **kw: Any) -> Dict[str, Any]:
    """Time mode: the parsed time CSV (rows per view and arm), with the renderer check."""
    res = _run_tool(exe, "time", mesh, rows, poses_csv, arms, args, out_dir, tag, **kw)
    parsed = parse_time(Path(res["prefix"] + "_time.csv"))
    if "RTX 3080" not in parsed["renderer"]:
        raise Incomplete(f"{mesh}: renderer is {parsed['renderer']!r}; the GPU must be the RTX 3080")
    return {"rows": parsed["rows"], "renderer": parsed["renderer"], "seconds": res["seconds"], "prefix": res["prefix"],
            "csv": res["prefix"] + "_time.csv"}


# ---- parsers and small rules -----------------------------------------------------------------------------

def parse_time(path: Path) -> Dict[str, Any]:
    """The tool's PREFIX_time.csv: the renderer line and {(view, arm): row}; the last copy of a view wins."""
    renderer, header, rows = "", None, {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("# renderer="):
            renderer = line.split("=", 1)[1]
        elif line.startswith("#") or not line.strip():
            continue
        elif header is None:
            header = line.split(",")
        else:
            rec = dict(zip(header, line.split(",")))
            rows[(int(rec["view"]), rec["arm"])] = rec
    if header is None:
        raise fc.StepFailed(f"no rows in {path}")
    return {"renderer": renderer, "rows": rows}


def parse_table(path: Path) -> Dict[Tuple[int, str], Dict[str, str]]:
    """A tool CSV keyed by (view, arm), '#' lines skipped; the last copy of a view wins (two.csv, frames.csv)."""
    body = [ln for ln in Path(path).read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]
    return {(int(r["view"]), r["arm"]): r for r in csv.DictReader(body)}


def _frame(rec: Dict[str, str]) -> float:
    """One view's whole frame time (ns per frame): idea 149's rule, as ideas 160 and 165 use it (gate_math.frame_ns)."""
    return G.frame_ns(float(rec["cold_ns"]), float(rec["warm_ns"]), float(rec["host_submit_ns"]), float(rec["host_decide_ns"]))


def _holes(rec: Dict[str, str]) -> float:
    vis = float(rec["visible_parts"])
    return (float(rec["holes_cold"]) + float(rec["holes_warm"])) / (2.0 * vis) if vis > 0 else 0.0


def _runs_per_frame(rec: Dict[str, str]) -> float:
    """Network runs per frame of one view (cold and warm pass averaged); a two-layer arm's prefetches are inside."""
    return 0.5 * (float(rec["net_runs_cold"]) + float(rec["net_runs_warm"])) / FRAMES


def wasted_pct(two_rows: Dict[Tuple[int, str], Dict[str, str]], views: List[int], arm: str) -> Optional[float]:
    """Wasted prefetches over prefetches started, in %, of one arm over the views (None when none started)."""
    started = sum(float(two_rows[(v, arm)]["cold_prefetch"]) + float(two_rows[(v, arm)]["warm_prefetch"]) for v in views)
    wasted = sum(float(two_rows[(v, arm)]["cold_wasted"]) + float(two_rows[(v, arm)]["warm_wasted"]) for v in views)
    return 100.0 * wasted / started if started > 0 else None


def path_names(mode_paths: List[str]) -> List[str]:
    """The paths of a run, gate paths first."""
    known = [OWN] + [s["name"] for s in CFG["settings_163"]] + ["mom", "nomom"]
    bad = [p for p in mode_paths if p not in known]
    if bad:
        raise ValueError(f"unknown paths {bad}")
    return [p for p in known if p in mode_paths]


def seeds_for(path: str, seeds: List[int], reported_seeds: List[int]) -> List[int]:
    """The gate paths run every seed; the reported paths run the reported seeds."""
    return list(seeds) if path in GATE_PATHS else list(reported_seeds)


def write_paths(folder: Path, mesh: str, rig: List[float], poses: List[List[float]], rows: List[int], names: List[str],
                tag: str) -> Dict[str, str]:
    """Path files of one mesh for the named paths (winner 160's own path needs none: the tool builds it). Idea 163's
    settings are written with its own rules (jumpy_core, loaded by path), keyed as its flow keys them."""
    J = PA.jumpy()
    out: Dict[str, str] = {}
    folder.mkdir(parents=True, exist_ok=True)
    mw, nm = CFG["momentum_walk"], CFG["no_momentum_walk"]
    for name in names:
        if name == OWN:
            continue
        paths: Dict[int, np.ndarray] = {}
        for row in rows:
            eye0, target, up = poses[row][1:4], poses[row][4:7], poses[row][7:10]
            if name == "mom":
                speed = float(mw["tool_speed_deg"])
                paths[row] = PA.split_momentum_walk(eye0, rig, speed, FRAMES, (int(mw["seed"]), row, int(round(1000 * speed))),
                                                    turn_accel_deg=float(mw["turn_accel_deg"]),
                                                    turn_rate_max_deg=float(mw["turn_rate_max_deg"]),
                                                    logdist_accel=float(mw["logdist_accel"]),
                                                    logdist_rate_max=float(mw["logdist_rate_max"]))
            elif name == "nomom":
                paths[row] = PA.split_no_momentum_walk(eye0, rig, float(nm["step_rad"]), FRAMES, (int(nm["seed"]), row),
                                                       logdist_step=float(nm["logdist_step"]))
            else:
                si = next(i for i, s in enumerate(CFG["settings_163"]) if s["name"] == name)
                st = CFG["settings_163"][si]
                axis = J.camera_axis(eye0, target, up)
                paths[row] = J.sweep_path(eye0, rig, axis, float(st["speed_deg"]), FRAMES, st["teleport_every"],
                                          (PATH_SEED, row, si))
        path = folder / f"{tag}_{name}.csv"
        PA.write_path_file(path, paths, FRAMES, f"idea 180 path: {name}, {FRAMES} frames, {tag} views of {mesh}")
        if sorted(PA.read_path_file(path, FRAMES)) != sorted(set(rows)):
            raise fc.StepFailed(f"{mesh} {name}: the path file lists other views than the run")
        out[name] = str(path)
    return out


def arms_for(path: str, first_seed: bool) -> Tuple[str, ...]:
    """Run A's arms: a gate path times every arm with its first seed and the gated arms with the other seeds; a
    reported path has no A/A pair."""
    if path in GATE_PATHS:
        return ARMS_A if first_seed else ARMS_GATE
    return ARMS_REP


def meshes_for(path: str, order: List[str], tier_of: Dict[str, str]) -> List[str]:
    """A gate path runs every mesh; a reported path runs the first mesh of each tier (the full run must fit 3 hours)."""
    if path in GATE_PATHS:
        return list(order)
    first: Dict[str, str] = {}
    for m in order:
        first.setdefault(tier_of[m], m)
    return [m for m in order if first[tier_of[m]] == m]


def estimate_minutes(sec_per_arm_view_round: float, views: int, rounds: int, meshes: int, tiers: int, paths: List[str],
                     gate_seeds: int, reported_seeds: int) -> float:
    """Minutes of the timing stage. A gate path: every mesh, run A with every arm once and with the gated arms for
    each further seed, run B once. A reported path: the first mesh of each tier, run A (reported arms) per seed, run B once."""
    total_arm_runs = 0
    for p in paths:
        if p in GATE_PATHS:
            total_arm_runs += meshes * (len(ARMS_A) + (gate_seeds - 1) * len(ARMS_GATE) + len(ARMS_B))
        else:
            total_arm_runs += tiers * (reported_seeds * len(ARMS_REP) + len(ARMS_B))
    return sec_per_arm_view_round * views * rounds * total_arm_runs / 60.0


# ---- stages ----------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    def fn(ctx: Context):
        _check_pins()
        meshes = {m: _mesh(m) for m in ctx.p["meshes"]}
        print(f"  idea 101 read: {len(meshes)} mesh(es), {ctx.p['views']} held-out views each")
        return {"meshes": meshes, "order": list(ctx.p["meshes"])}
    return Stage("source", guarded(fn), "the pins, then idea 101's recorded meshes and held-out rows, read, not re-run")


def rule_stage() -> Stage:
    def fn(ctx: Context):
        if not STEP1_RECORD.is_file():
            raise Incomplete(f"step 1's record is missing: {STEP1_RECORD} (run scripts/rule_sim.py; CPU only, about 3 minutes)")
        rec = json.loads(STEP1_RECORD.read_text(encoding="utf-8"))
        stop = rec["early_stop"]
        if stop["stop"]:
            raise Incomplete(f"step 1's early stop triggered ({stop}): the owner decides before anything is timed")
        print(f"  step 1: two160 cuts network runs by {stop['cut_own_pct']:.1f} % on 160's own path and "
              f"{stop['cut_s0.5_pct']:.1f} % on the 0.5 degree path; no early stop")
        return {"step1": {"cut_own_pct": stop["cut_own_pct"], "cut_fast_pct": stop["cut_s0.5_pct"],
                          "hit_rate_constant_turns_pct": stop["hit_rate_constant_turns_pct"]}}
    return Stage("rule", guarded(fn), "step 1's rule simulation record: the plan's early stops must not trigger")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"the tool is not built: {TOOL} (run cpp/build_tool.bat)")
        fc.run([str(TOOL), "--mode", "selfcheck"], log=ctx.stage_dir / "self_check.log")
        m = ctx.out["order"][0]
        info = ctx.out["meshes"][m]
        net = _net(m, SEEDS[0])
        kw = dict(rig=info["rig"], unit=info["unit"], repeats=1, warmup=0)
        v2, onion = CFG["v2_setting"], CFG["onion_setting"]
        one = [info["held"][0]]
        probe = ctx.stage_dir / "same_as_winner"
        pairs: Dict[str, Any] = {}

        def counts(res: Dict[str, Any], arm: str) -> Tuple[str, str]:
            rec = res["rows"][(one[0], arm)]
            return rec["net_runs_cold"], rec["net_runs_warm"]

        # winner 160: its own binary's V2 against this tool's V2 and this tool's two-layer code with layer 2 off
        ref = _run_time(str(REF_160), m, one, _poses_csv(m), arm_specs(("v2",), net), [], probe / "ref160", "ref160", **kw)
        mine = _run_time(str(TOOL), m, one, _poses_csv(m), arm_specs(("v2", "two_off"), net), cache_args(v2),
                         probe / "mine160", "mine160", **kw)
        for arm in ("v2", "two_off"):
            pairs[f"160_{arm}"] = {"mine": counts(mine, arm), "winner": counts(ref, "v2")}
            if counts(mine, arm) != counts(ref, "v2"):
                raise fc.StepFailed(f"same-as-winner-160 check failed for {arm}: {pairs[f'160_{arm}']}")
        # winner 165: its own binary's tuned onion against this tool's onion arm and layer 2 off
        ref = _run_time(str(REF_165), m, one, _poses_csv(m), arm_specs(("onion",), net), cache_args(onion), probe / "ref165",
                        "ref165", **kw)
        mine = _run_time(str(TOOL), m, one, _poses_csv(m), arm_specs(("onion", "two_off"), net), cache_args(onion),
                         probe / "mine165", "mine165", **kw)
        for arm in ("onion", "two_off"):
            pairs[f"165_{arm}"] = {"mine": counts(mine, arm), "winner": counts(ref, "onion")}
            if counts(mine, arm) != counts(ref, "onion"):
                raise fc.StepFailed(f"same-as-winner-165 check failed for {arm}: {pairs[f'165_{arm}']}")
        # the plan's step-3 stop: the tool's two-layer counts against the rule on 3 held views
        l2 = layer2_setting()
        three = info["held"][:3]
        res = _run_time(str(TOOL), m, three, _poses_csv(m), arm_specs(("two160", "pf158"), net), cache_args(v2) + layer2_args(l2),
                        ctx.stage_dir / "rule_vs_tool", "rule", **kw)
        rig, unit, views = PA.read_eyes(res["prefix"] + "_eyes.csv")
        rule_check: Dict[str, Any] = {}
        for arm, mode in (("two160", "arc"), ("pf158", "pf158")):
            tool_rows = TR.read_tool_counts(res["prefix"] + "_two.csv", arm)
            cfg = rule_config(v2, l2, mode)
            same, diffs = TR.compare(tool_rows, TR.replay(rig, unit, views, cfg, int(CFG["warm_cycles"]), "float32"))
            edge_views: List[int] = []
            if not same:
                # a difference that the double-precision zone test does not share is float32 rounding at a zone edge
                _, d64 = TR.compare(tool_rows, TR.replay(rig, unit, views, cfg, int(CFG["warm_cycles"]), "float64"))
                beyond = sorted({d[0] for d in diffs} & {d[0] for d in d64})
                if beyond:
                    raise fc.StepFailed(f"{arm}: the tool's counts differ from the rule beyond zone-edge rounding on views "
                                        f"{beyond}: {diffs[:6]}")
                edge_views = sorted({d[0] for d in diffs})
            rule_check[arm] = {"equal": same, "zone_edge_rounding_views": edge_views, "views": three}
        return {"self_check": "ok", "same_as_winner": pairs, "rule_vs_tool": rule_check}
    return Stage("tool", guarded(fn), "the self-check, the same-as-winner counts, the tool's counts against the rule")


def split_stage() -> Stage:
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for m in ctx.p["tune_meshes"]:
            info = ctx.out["meshes"][m]
            poses = _poses(m)
            rig = np.asarray(info["rig"], np.float64)
            held_dirs, radii = [], []
            for r in info["held"]:
                eye = np.asarray(poses[r][1:4], np.float64)
                held_dirs.append((eye - rig) / np.linalg.norm(eye - rig))
                radii.append(poses[r][13])
            tune = TU.split_tuning_directions(np.asarray(held_dirs), TUNE_N, TUNE_SEED, TUNE_SEP)
            radius = float(np.mean(radii))
            guard = TU.HeldOutGuard(info["held"])
            lines = ["# tuning poses (idea 180): directions drawn by tuning.split_tuning_directions (idea 165's draw)",
                     "index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,azimuth_deg,elevation_deg,radius"]
            tune_ids = []
            for i, d in enumerate(tune):
                eye = rig + d * radius
                lines.append(f"{i},{eye[0]:.9g},{eye[1]:.9g},{eye[2]:.9g},{rig[0]:.9g},{rig[1]:.9g},{rig[2]:.9g},0,1,0,45,0,0,{radius:.9g}")
                tune_ids.append(i)
                guard.tuning_view(100000 + i)  # the tuning ids live in their own namespace; the guard checks it
            path = ctx.stage_dir / f"{m}_tuning_poses.csv"
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            out[m] = {"tuning_poses": str(path), "tuning_rows": tune_ids, "min_separation_deg": TUNE_SEP}
        return {"split": out}
    return Stage("split", guarded(fn), "held-out views of idea 149; tuning views drawn apart from them (seed 165)")


def paths_stage() -> Stage:
    def fn(ctx: Context):
        names = path_names(list(ctx.p["paths"]))
        held: Dict[str, Dict[str, str]] = {}
        tune: Dict[str, Dict[str, str]] = {}
        same_as_163: Dict[str, bool] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            rows = info["held"][:int(ctx.p["views"])]
            held[m] = write_paths(ctx.stage_dir / m, m, info["rig"], _poses(m), rows, names, "held")
            # where idea 163 recorded the same setting, this file must hold the same eyes for the same views
            for name, path in held[m].items():
                rec = fc.REPO / CFG["step1"]["paths_163"].format(mesh=m, setting=name, seed=PATH_SEED)
                if name in ("mom", "nomom") or not rec.is_file():
                    continue
                mine, theirs = PA.read_path_file(path, FRAMES), PA.read_path_file(rec, FRAMES)
                same = all(v in theirs and np.array_equal(mine[v], theirs[v]) for v in mine)
                same_as_163[f"{m}|{name}"] = bool(same)
                if not same:
                    raise fc.StepFailed(f"{m} {name}: this path file differs from idea 163's recorded one")
        for m in ctx.p["tune_meshes"]:
            info = ctx.out["meshes"][m]
            split = ctx.out["split"][m]
            tune_poses = [[float(v) for v in ln.split(",")] for ln in Path(split["tuning_poses"]).read_text(encoding="utf-8").splitlines()
                          if ln and ln[0] not in "#i"]
            tune[m] = write_paths(ctx.stage_dir / m, m, info["rig"], tune_poses, split["tuning_rows"],
                                  [p for p in CFG["tuning"]["paths"] if p != OWN], "tune")
        return {"path_files": held, "tune_path_files": tune, "paths": names, "same_as_163": same_as_163}
    return Stage("paths", guarded(fn), "path files: idea 163's settings (its rules), the momentum and no-momentum walks")


def tune_stage() -> Stage:
    def fn(ctx: Context):
        quick = ctx.mode == "quick"
        points = tuning_grid(quick)
        v2 = CFG["v2_setting"]
        scores: List[Dict[str, Any]] = []
        total_seconds, total_view_rounds = 0.0, 0
        rounds = int(ctx.p["repeats"]) + int(ctx.p["warmup"])
        for point in points:
            l2 = layer2_setting(point)
            frames_ns: List[float] = []
            for m in ctx.p["tune_meshes"]:
                info = ctx.out["meshes"][m]
                split = ctx.out["split"][m]
                guard = TU.HeldOutGuard(info["held"])
                rows = [guard.tuning_view(100000 + i) - 100000 for i in split["tuning_rows"]]
                for path in CFG["tuning"]["paths"]:
                    res = _run_time(str(TOOL), m, rows, split["tuning_poses"], arm_specs(("two160",), _net(m, SEEDS[0])),
                                    cache_args(v2) + layer2_args(l2),
                                    ctx.stage_dir / "tune" / f"L{l2['lead']}_C{l2['split']}_S{l2['share']:g}" / path, m,
                                    rig=info["rig"], unit=info["unit"], repeats=int(ctx.p["repeats"]), warmup=int(ctx.p["warmup"]),
                                    path_file=None if path == OWN else ctx.out["tune_path_files"][m][path])
                    total_seconds += res["seconds"]
                    total_view_rounds += (len(rows) + 1) * rounds
                    frames_ns += [_frame(res["rows"][(v, "two160")]) for v in rows]
            scores.append({"point": point, "mean_frame_ns": float(np.mean(frames_ns)), "views": len(frames_ns)})
        best = min(scores, key=lambda s: s["mean_frame_ns"])
        chosen = layer2_setting(best["point"])
        frozen = ctx.stage_dir / "frozen_settings.json"
        digest = TU.freeze_settings(frozen, chosen, {"points": points, "scores": scores, "tune_meshes": list(ctx.p["tune_meshes"]),
                                                     "paths": list(CFG["tuning"]["paths"])})
        return {"chosen": chosen, "frozen_sha256": digest, "frozen_file": str(frozen), "tune_scores": scores,
                "sec_per_arm_view_round": total_seconds / max(total_view_rounds, 1), "tune_seconds": total_seconds}
    return Stage("tune", guarded(fn), "layer 2's lead, split and share, chosen on the tuning views, frozen before timing")


def estimate_stage() -> Stage:
    def fn(ctx: Context):
        quick = ctx.mode == "quick"
        per = float(ctx.out["sec_per_arm_view_round"])
        rounds = int(CFG["repeats"]["full"]) + int(CFG["warmup"]["full"])
        all_paths = path_names([OWN] + [s["name"] for s in CFG["settings_163"]] + ["mom", "nomom"])
        tiers = len({m.rsplit("_", 1)[0] for m in CFG["meshes"]})
        m3 = estimate_minutes(per, int(CFG["full_views"]) + 1, rounds, len(CFG["meshes"]), tiers, all_paths, len(SEEDS), len(SEEDS))
        m1 = estimate_minutes(per, int(CFG["full_views"]) + 1, rounds, len(CFG["meshes"]), tiers, all_paths, len(SEEDS), 1)
        reported_seeds = SEEDS if m3 <= ESTIMATE_LIMIT_MIN else [SEEDS[0]]
        est = {"mode": ctx.mode, "sec_per_arm_view_round": per, "full_minutes_three_seeds_everywhere": m3,
               "full_minutes_three_seeds_on_gate_paths_only": m1, "limit_minutes": ESTIMATE_LIMIT_MIN,
               "reported_seeds": reported_seeds,
               "note": "timing stage only; the tuning, profile and screenshot stages add a few minutes"}
        if not quick:
            if not glob.glob(str(fc.output_root(IDEA, "quick") / "*_estimate" / "estimate.json")):
                raise Incomplete("the full run's estimate needs a completed quick run: none found; run the quick run first")
            if m1 > ESTIMATE_LIMIT_MIN * ESTIMATE_STOP_FACTOR:
                raise Incomplete(f"FULL RUN ESTIMATED {m1:.0f} MIN, over the {ESTIMATE_LIMIT_MIN:.0f} MIN limit: wait for the owner")
        print(f"  ESTIMATE FOR THE FULL RUN: about {m1:.0f} minutes with three seeds on the gate paths and seed {SEEDS[0]} on the "
              f"rest; {m3:.0f} minutes with three seeds everywhere")
        (ctx.stage_dir / "estimate.json").write_text(json.dumps(est, indent=1, sort_keys=True), encoding="utf-8")
        return {"estimate": est, "reported_seeds": [SEEDS[0]] if quick else reported_seeds}
    return Stage("estimate", guarded(fn), "full-run minutes scaled from the tuning rounds; far over 3 hours stops loudly")


def timing_stage() -> Stage:
    def fn(ctx: Context):
        if TU.verify_frozen(ctx.out["frozen_file"]) != ctx.out["frozen_sha256"]:
            raise fc.StepFailed("the frozen settings changed before timing")
        l2 = ctx.out["chosen"]
        v2, onion = CFG["v2_setting"], CFG["onion_setting"]
        seeds = [int(s) for s in ctx.p["seeds"]]
        tier_of = {m: ctx.out["meshes"][m]["tier"] for m in ctx.out["order"]}
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            rows = info["held"][:int(ctx.p["views"])]
            kw = dict(rig=info["rig"], unit=info["unit"], repeats=int(ctx.p["repeats"]), warmup=int(ctx.p["warmup"]))
            for path in ctx.out["paths"]:
                if m not in meshes_for(path, ctx.out["order"], tier_of):
                    continue
                pf = None if path == OWN else ctx.out["path_files"][m][path]
                for seed in seeds_for(path, seeds, ctx.out["reported_seeds"]):
                    d = ctx.stage_dir / m / path / f"s{seed}"
                    a = _run_time(str(TOOL), m, rows, _poses_csv(m), arm_specs(arms_for(path, seed == seeds[0]), _net(m, seed)),
                                  cache_args(v2) + layer2_args(l2), d, "a", path_file=pf, **kw)
                    entry = {"rows": rows, "a": a["prefix"]}
                    if seed == seeds[0]:
                        b = _run_time(str(TOOL), m, rows, _poses_csv(m), arm_specs(ARMS_B, _net(m, seed)),
                                      cache_args(onion) + layer2_args(l2), d, "b", path_file=pf, **kw)
                        entry["b"] = b["prefix"]
                    out[f"{m}|{path}|{seed}"] = entry
        return {"timing": out}
    return Stage("timing", guarded(fn), "held-out views: whole, live (A/A), V2, two160, pf158; the onion and two165 beside them")


def profile_stage() -> Stage:
    def fn(ctx: Context):
        pr = CFG["profile"]
        n_views = int(pr["quick_views"] if ctx.mode == "quick" else pr["views"])
        l2 = ctx.out["chosen"]
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            rows = info["held"][:min(n_views, int(ctx.p["views"]))]
            for path in [p for p in pr["paths"] if p in ctx.out["paths"]]:
                res = _run_tool(str(TOOL), "frames", m, rows, _poses_csv(m), arm_specs(("whole", "v2", "two160"), _net(m, SEEDS[0])),
                                cache_args(CFG["v2_setting"]) + layer2_args(l2), ctx.stage_dir / m / path, "frames",
                                rig=info["rig"], unit=info["unit"], repeats=int(pr["repeats"]), warmup=int(pr["warmup"]),
                                path_file=None if path == OWN else ctx.out["path_files"][m][path])
                out[f"{m}|{path}"] = {"rows": rows, "csv": res["prefix"] + "_frames.csv"}
        return {"profile": out}
    return Stage("profile", guarded(fn), "one GPU timer query per frame on the gate paths: p50, p95, p99 (reported only)")


def shots_stage() -> Stage:
    def fn(ctx: Context):
        sh = CFG["shots"]
        l2 = ctx.out["chosen"]
        first_of_tier: Dict[str, str] = {}
        for m in ctx.out["order"]:
            first_of_tier.setdefault(ctx.out["meshes"][m]["tier"], m)
        images: List[Dict[str, Any]] = []
        for tier, m in sorted(first_of_tier.items()):
            info = ctx.out["meshes"][m]
            rows = info["held"][:int(sh["views_per_tier"])]
            net = _net(m, SEEDS[0])
            for path in [p for p in sh["paths"] if p in ctx.out["paths"]]:
                pf = None if path == OWN else ctx.out["path_files"][m][path]
                for tag, arms, setting in (("a", ARMS_A, CFG["v2_setting"]), ("b", ARMS_B, CFG["onion_setting"])):
                    res = _run_tool(str(TOOL), "shots", m, rows, _poses_csv(m), arm_specs(arms, net),
                                    cache_args(setting) + layer2_args(l2), ctx.stage_dir / m / path, tag,
                                    rig=info["rig"], unit=info["unit"], repeats=1, warmup=0, path_file=pf, prime=False)
                    body = Path(res["prefix"] + "_shots.csv").read_text(encoding="utf-8").splitlines()
                    for rec in csv.DictReader(body):
                        if not Path(rec["file"]).is_file():
                            raise fc.StepFailed(f"screenshot missing: {rec['file']}")
                        if int(rec["covered_px"]) <= 0:
                            raise fc.StepFailed(f"screenshot is empty (nothing drawn): {rec['file']}")
                        images.append({"tier": tier, "mesh": m, "path": path, "view": int(rec["view"]), "arm": rec["arm"],
                                       "what": rec["what"], "frame": int(rec["frame"]), "file": rec["file"],
                                       "covered_px": int(rec["covered_px"]), "kept_parts": int(rec["kept_parts"]),
                                       "visible_parts": int(rec["visible_parts"]), "holes": int(rec["holes"])})
            for arm in ARMS_A + ARMS_B:
                if not any(i["tier"] == tier and i["arm"] == arm for i in images):
                    raise fc.StepFailed(f"{tier}: no screenshot of arm {arm}")
        (ctx.stage_dir / "screenshots.json").write_text(json.dumps(images, indent=1), encoding="utf-8")
        print(f"  {len(images)} screenshots written under {ctx.stage_dir}; read them before accepting the run")
        return {"screenshots": {"count": len(images), "index": str(ctx.stage_dir / "screenshots.json")}}
    return Stage("shots", guarded(fn), "screenshots of every arm on 3 views per tier, at a hit frame and at a zone change")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        tiers: Dict[str, List[str]] = {}
        for m in ctx.out["order"]:
            tiers.setdefault(ctx.out["meshes"][m]["tier"], []).append(m)
        timing = ctx.out["timing"]

        def arrays(meshes: List[str], path: str, use_seeds: List[int], arms: Tuple[str, ...], run: str) -> Dict[str, np.ndarray]:
            """{arm: (seeds, meshes, views)} frame times of one tier and path."""
            data: Dict[str, List[List[List[float]]]] = {a: [] for a in arms}
            for seed in use_seeds:
                per_arm: Dict[str, List[List[float]]] = {a: [] for a in arms}
                for m in meshes:
                    t = timing[f"{m}|{path}|{seed}"]
                    rows = parse_time(Path(t[run] + "_time.csv"))["rows"]
                    for a in arms:
                        per_arm[a].append([_frame(rows[(v, a)]) for v in t["rows"]])
                for a in arms:
                    data[a].append(per_arm[a])
            return {a: np.asarray(v, np.float64) for a, v in data.items()}

        tier_of = {m: ctx.out["meshes"][m]["tier"] for m in ctx.out["order"]}
        units: Dict[str, Any] = {}
        for tier, tier_meshes in sorted(tiers.items()):
            res: Dict[str, Any] = {"meshes": tier_meshes, "paths": {}}
            checks: Dict[str, Any] = {}
            aa_all = True
            for path in ctx.out["paths"]:
                gated = path in GATE_PATHS
                meshes = [m for m in tier_meshes if m in meshes_for(path, ctx.out["order"], tier_of)]
                use = seeds_for(path, seeds, ctx.out["reported_seeds"])
                a = arrays(meshes, path, use, ARMS_GATE if gated else ARMS_REP, "a")
                b = arrays(meshes, path, [seeds[0]], ARMS_B, "b")
                a0 = arrays(meshes, path, [seeds[0]], arms_for(path, True), "a")
                vs_v2 = G.gate_tier(a["two160"], a["v2"])
                vs_whole = G.gate_tier(a["two160"], a["whole"])
                aa = G.aa_check(a["live"], a["live_b"]) if gated else None
                if path == OWN:
                    checks["own_vs_v2"], checks["own_vs_whole"] = vs_v2, vs_whole
                    aa_all = aa_all and aa["ok"]
                if path == FAST:
                    checks["fast_vs_v2"] = vs_v2
                    aa_all = aa_all and aa["ok"]
                runs: Dict[str, float] = {}
                holes: Dict[str, float] = {}
                wasted_all: Dict[str, List[float]] = {}
                for m in meshes:
                    t = timing[f"{m}|{path}|{seeds[0]}"]
                    for run, arms in (("a", arms_for(path, True)), ("b", ARMS_B)):
                        rows = parse_time(Path(t[run] + "_time.csv"))["rows"]
                        two = parse_table(Path(t[run] + "_two.csv"))
                        for arm in arms:
                            runs[arm] = runs.get(arm, 0.0) + float(np.mean([_runs_per_frame(rows[(v, arm)]) for v in t["rows"]])) / len(meshes)
                            if arm not in ("whole",):
                                holes[arm] = holes.get(arm, 0.0) + float(np.mean([_holes(rows[(v, arm)]) for v in t["rows"]])) / len(meshes)
                            if arm in ("two160", "pf158", "two165"):
                                w = wasted_pct(two, t["rows"], arm)
                                wasted_all.setdefault(arm, [])
                                if w is not None:
                                    wasted_all[arm].append(w)
                wasted: Dict[str, Optional[float]] = {arm: (max(v) if v else None) for arm, v in wasted_all.items()}
                res["paths"][path] = {
                    "seeds": use, "meshes": meshes,
                    "two160_vs_v2": {"median": vs_v2["median"], "ci_upper": vs_v2["ci"]["hi"], "per_mesh": vs_v2["per_mesh"]},
                    "two160_vs_whole": {"median": vs_whole["median"], "ci_upper": vs_whole["ci"]["hi"]},
                    "v2_vs_whole": G.tier_ratio(a["v2"], a["whole"])["median"],
                    "pf158_vs_v2": G.tier_ratio(a0["pf158"], a0["v2"])["median"],
                    "two165_vs_onion": G.tier_ratio(b["two165"], b["onion"])["median"],
                    "onion_vs_v2": float(np.median(G.pooled_ratio(b["onion"][0], a0["v2"][0]))),
                    "aa": aa, "runs_per_frame": runs, "holes_share": holes, "wasted_pct_worst_mesh": wasted,
                }
            spikes: Dict[str, Any] = {}
            for path in [p for p in CFG["profile"]["paths"] if p in ctx.out["paths"]]:
                per_arm: Dict[str, Dict[str, List[float]]] = {}
                for m in tier_meshes:
                    pr = ctx.out["profile"][f"{m}|{path}"]
                    table = parse_table(Path(pr["csv"]))
                    for v in pr["rows"]:
                        for arm in ("whole", "v2", "two160"):
                            rec = table[(v, arm)]
                            for k in ("p50_ns", "p95_ns", "p99_ns", "max_ns", "mean_ns"):
                                per_arm.setdefault(arm, {}).setdefault(k, []).append(float(rec[k]))
                spikes[path] = {arm: {k: float(np.median(v)) for k, v in d.items()} for arm, d in per_arm.items()}
            res["spikes_ns_median_over_views"] = spikes
            res["checks"] = {k: {"median": v["median"], "ci_upper": v["ci"]["hi"], "passed": v["passed"]} for k, v in checks.items()}
            res["aa_ok"] = bool(aa_all)
            res["row"] = G.gate_row(tier, checks) if all(k in checks for k in G.GATE_CHECKS) else None
            res["decision"] = G.decide_tier(checks, aa_all) if res["row"] is not None else "INCOMPLETE"
            units[tier] = res
        return {"units": units}
    return Stage("score", guarded(fn), "per tier: the gate's three ratios, bootstrap ranges, the A/A control, the reported tables")


def summary_lines(mode: str, units: Dict[str, Any], chosen: Dict[str, Any], step1: Dict[str, Any], shots: Dict[str, Any]) -> List[str]:
    """gate_summary.md as lines. Ratios are arm / baseline: below 1 is faster."""
    L = [f"# gate summary (idea 180, two-layer inference on the onion cache)", "", f"mode: {mode}", "",
         f"Layer 2 setting (frozen before timing): lead {chosen['lead']}, split {chosen['split']}, share {chosen['share']}, "
         f"margin {chosen['margin']}.",
         f"Step 1 (rule simulation): two160 cut network runs by {step1['cut_own_pct']:.1f} % on winner 160's own path and by "
         f"{step1['cut_fast_pct']:.1f} % on the 0.5 degrees per frame path.", "",
         "## Gate (option A): two160 against V2 and the whole mesh", "",
         "| tier | own path vs V2 | CI upper | own path vs whole | CI upper | 0.5 deg path vs V2 | CI upper | A/A ok | tier result |",
         "|---|---|---|---|---|---|---|---|---|"]
    for tier, u in sorted(units.items()):
        c = u["checks"]
        cell = lambda k: (f"{c[k]['median']:.4f} ({G.pct(c[k]['median'])}) | {c[k]['ci_upper']:.4f}" if k in c else "n/a | n/a")  # noqa: E731
        L.append(f"| {tier} | {cell('own_vs_v2')} | {cell('own_vs_whole')} | {cell('fast_vs_v2')} | {'yes' if u['aa_ok'] else 'NO'} | {u['decision']} |")
    L += ["", "## Every path (reported; the gate reads the two gate paths only)", "",
          "| tier | path | meshes | seeds | two160 vs V2 | two160 vs whole | V2 vs whole | pf158 vs V2 | two165 vs onion | runs/frame V2 | runs/frame two160 | "
          "wasted prefetches two160 | holes V2 | holes two160 |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for tier, u in sorted(units.items()):
        for path, r in u["paths"].items():
            w = r["wasted_pct_worst_mesh"].get("two160")
            L.append(f"| {tier} | {path} | {len(r['meshes'])} | {len(r['seeds'])} | {r['two160_vs_v2']['median']:.4f} | {r['two160_vs_whole']['median']:.4f} | "
                     f"{r['v2_vs_whole']:.4f} | {r['pf158_vs_v2']:.4f} | {r['two165_vs_onion']:.4f} | {r['runs_per_frame']['v2']:.4f} | "
                     f"{r['runs_per_frame']['two160']:.4f} | {'n/a' if w is None else f'{w:.1f} %'} | "
                     f"{100.0 * r['holes_share']['v2']:.3f} % | {100.0 * r['holes_share']['two160']:.3f} % |")
    L += ["", "## Spikes (per-frame timer pass, microseconds, median over views; reported only)", "",
          "| tier | path | arm | p50 | p95 | p99 | max |", "|---|---|---|---|---|---|---|"]
    for tier, u in sorted(units.items()):
        for path, arms in u["spikes_ns_median_over_views"].items():
            for arm, s in arms.items():
                L.append(f"| {tier} | {path} | {arm} | {s['p50_ns'] / 1e3:.1f} | {s['p95_ns'] / 1e3:.1f} | {s['p99_ns'] / 1e3:.1f} | {s['max_ns'] / 1e3:.1f} |")
    L += ["", f"Screenshots: {shots['count']} images, listed in {shots['index']}. Read them before accepting the run.",
          "Holes (wrongly hidden parts) are reported only; they are never a criterion."]
    return L


def summary_stage() -> Stage:
    def fn(ctx: Context):
        units = ctx.out["units"]
        report = ctx.stage_dir / "gate_summary.md"
        lines = summary_lines(ctx.mode, units, ctx.out["chosen"], ctx.out["step1"], ctx.out["screenshots"])
        if ctx.mode == "quick":
            # the plan's quick-run stop: slower than V2 on both gate paths with many wasted prefetches
            u = next(iter(units.values()))
            own, fast = u["paths"].get(OWN), u["paths"].get(FAST)
            if own and fast:
                stop = G.quick_early_stop(own["two160_vs_v2"]["median"], fast["two160_vs_v2"]["median"],
                                          own["wasted_pct_worst_mesh"].get("two160") or 0.0,
                                          fast["wasted_pct_worst_mesh"].get("two160") or 0.0,
                                          float(CFG["early_stop"]["quick_wasted_max_pct"]))
                lines += ["", "QUICK EARLY STOP TRIGGERED: two160 is slower than V2 on both gate paths with wasted prefetches above "
                          "the limit; ask the owner before a full run." if stop else
                          "Quick early stop: not triggered."]
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        if ctx.mode == "quick":
            raise Incomplete("quick run: no decision (wiring and the full-run estimate; one mesh)")
        bad = [t for t, u in sorted(units.items()) if not u["aa_ok"] or u["row"] is None]
        if bad:
            raise Incomplete(f"A/A control failed or a gate path is missing in {bad}: INCOMPLETE, not a verdict on the idea")
        result = GATE_SPEC.evaluate([u["row"] for _, u in sorted(units.items())], expected=3)
        return Context.decide_gate(result, report=str(report))
    return Stage("summary", guarded(fn), "gate_summary.md; the decision by GATE_SPEC per tier; quick never decides")


STAGES = [source_stage(), rule_stage(), tool_stage(), split_stage(), paths_stage(), tune_stage(), estimate_stage(),
          timing_stage(), profile_stage(), shots_stage(), score_stage(), summary_stage()]

_ALL_PATHS = [OWN] + [s["name"] for s in CFG["settings_163"]] + ["mom", "nomom"]

PARAMS = Params(
    common=dict(config=CFG, pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                                           for rel in [CFG["tool"], CFG["reference_tool_160"], CFG["reference_tool_165"]]}),
    full=dict(meshes=list(CFG["meshes"]), tune_meshes=[m for m in CFG["meshes"] if m.endswith("_1")], views=int(CFG["full_views"]),
              seeds=SEEDS, paths=_ALL_PATHS, repeats=int(CFG["repeats"]["full"]), warmup=int(CFG["warmup"]["full"])),
    quick=dict(meshes=[CFG["quick_mesh"]], tune_meshes=[CFG["quick_mesh"]], views=int(CFG["quick_views"]),
               seeds=[int(s) for s in CFG["quick_seeds"]], paths=list(CFG["quick_paths"]),
               repeats=int(CFG["repeats"]["quick"]), warmup=int(CFG["warmup"]["quick"])),
)

TIMED_STAGES = ["tune", "timing", "profile"]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=TIMED_STAGES)


def main() -> None:
    PIPE.main()


if __name__ == "__main__":
    main()
