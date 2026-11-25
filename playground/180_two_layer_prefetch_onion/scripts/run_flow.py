"""
Idea 180 (build 2026-11-24): two-layer inference on a copy of the onion-cache winners' logic. Layer 1 answers the frame
as winners 160 and 165 do (zone test, the network on a miss). Layer 2 predicts the ZONE the camera is heading to and
runs the network for it ahead of time, into a spare list, so the frame that changes zone finds its answer ready.
Judged on whole frame time, prefetch work counted. Nothing is trained: the networks are idea 149's, read only.

The tool is this idea's build (cpp/, build-variants/x180, pinned): a copy of winner 165's tool plus the arms `two`,
`two_v1`, `pf158`, `two_off` and `v2_opt`. The winners' own binaries (build-variants/x149 for 160, x165) are run for
the same-as-winner count check only.

Arms since 2026-11-25 (the gate is unchanged: two160 against V2 and the whole mesh):
    two160      the improved rule (scripts/two_layer_rule.py mode arc2) with the lean network run
    two160_v1   the first rule, kept as a reported arm
    v2_opt      V2's own decisions with the lean network run: the best single-layer version, reported, so two160 is
                also shown against a baseline that has every optimisation that applies to it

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
    tune       TUNING views only: lead and confidence share of layer 2, by two160's whole frame time on both
               gate paths; one setting, frozen (sha256) before any held-out timing
    estimate   the full-run minutes from a short probe on the first mesh of each tier (the cost of one more round, with
               and without the A/A pair); stops a full run far over 3 hours, loudly
    timing     held-out views, per mesh, path and seed: whole, live, live_b (A/A), V2, two160 in one run of the tool,
               with pf158, two160_v1 and v2_opt beside them for the first seed; the onion (winner 165's setting) and
               two165 in a second run (reported). The two gate paths run every mesh, every seed and every held-out
               view; the reported paths run the first mesh of each tier, fewer views, without the A/A pair
    profile    one GPU timer query per frame (the tool's frames mode) on the gate paths: p50, p95, p99 (reported)
    breakdown  where a frame's time goes (the tool's stages mode: per stage, per frame, host and GPU) and what one
               network run costs against the draw (the tool's cost mode); a separate pass, reported, never gated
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
AA_SEEDS = str(CFG.get("aa_control", {}).get("seeds", "all"))  # "first": the A/A control (live_b) on the first seed only (owner 2026-11-25)
if AA_SEEDS not in ("all", "first"):
    raise ValueError(f"configs/two_layer.json aa_control.seeds must be 'all' or 'first', not {AA_SEEDS!r}")
ARMS_GATE = ("whole", "live", "live_b", "v2", "two160")         # the gate paths, every seed and mesh: the gated arms
ARMS_GATE_NO_AA = ("whole", "live", "v2", "two160")             # the gated arms without the A/A pair (a seed with no control)
ARMS_EXTRA = ("v2_opt",)                                        # reported, first seed, every mesh, in the same run
ARMS_EXTRA_FIRST = ("pf158", "two160_v1")                       # reported, first seed, the first mesh of each tier
ARMS_A = ARMS_GATE + ARMS_EXTRA + ARMS_EXTRA_FIRST              # one run of the tool: winner 160's cache setting
ARMS_REP = ("whole", "v2", "v2_opt", "two160", "two160_v1")     # the reported paths: no A/A pair, no pf158
ARMS_B = ("onion", "two165")                                     # a second run: winner 165's cache setting
ARMS_STAGES = ("whole", "live", "v2", "v2_opt", "two160", "two160_v1", "pf158")  # the breakdown, winner 160's cache setting
ARMS_STAGES_B = ("onion", "two165")                                               # the breakdown, winner 165's cache setting
ARC2_KEYS = ("miss_ahead", "wide_steps", "zone_max_deg", "chain", "chain_frames", "same_frame", "retire_miss")
BOTH_KEYS = ("lead", "split", "share", "margin", "use_accel", "keep_retired", "window", "min_outcomes", "sleep_frames")
REPORTED_VIEWS = int(CFG["reported_views"])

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


def zone_max_for(setting: Dict[str, Any], l2: Dict[str, Any]) -> float:
    """A widened zone's ceiling for a cache setting: the config's, never below the setting's own zone."""
    return max(float(l2["zone_max_deg"]), float(setting["zone_deg"]))


def layer2_args(l2: Dict[str, Any], setting: Optional[Dict[str, Any]] = None) -> List[str]:
    """Layer 2's settings as tool arguments (the same names as tool_replay.py), and the lean run's kind."""
    setting = setting or CFG["v2_setting"]
    return ["--lead", str(int(l2["lead"])), "--split", str(int(l2["split"])), "--share", f"{float(l2['share']):g}",
            "--margin", f"{float(l2['margin']):g}", "--accel", "1" if l2["use_accel"] else "0",
            "--keep-retired", "1" if l2["keep_retired"] else "0", "--pf-ahead", str(int(CFG["pf158"]["ahead"])),
            "--sleep-window", str(int(l2["window"])), "--sleep-min", str(int(l2["min_outcomes"])),
            "--sleep-frames", str(int(l2["sleep_frames"])),
            "--miss-ahead", "1" if l2["miss_ahead"] else "0", "--wide-steps", str(int(l2["wide_steps"])),
            "--zone-max-deg", f"{zone_max_for(setting, l2):g}", "--chain", str(int(l2["chain"])),
            "--chain-frames", str(int(l2["chain_frames"])), "--same-frame", "1" if l2["same_frame"] else "0",
            "--retire-miss", "1" if l2["retire_miss"] else "0", "--lean-impl", str(CFG["lean_impl"])]


def rule_config(setting: Dict[str, Any], l2: Dict[str, Any], mode: str) -> R.TwoLayerConfig:
    """The Python rule's config for a cache setting and layer-2 settings (the tool's arm of the same settings): mode
    arc2 is the arm kind `two` (the improved rule), arc is `two_v1`, pf158 and off are the arms of those names."""
    arc2 = {}
    if mode == "arc2":
        arc2 = dict(miss_ahead=bool(l2["miss_ahead"]), wide_steps=int(l2["wide_steps"]), zone_max_deg=zone_max_for(setting, l2),
                    chain=int(l2["chain"]), chain_frames=int(l2["chain_frames"]), same_frame=bool(l2["same_frame"]),
                    retire_miss=bool(l2["retire_miss"]))
    return R.TwoLayerConfig(K=int(setting["K"]), zone_deg=float(setting["zone_deg"]),
                            shells_per_octave=float(setting["shells_per_octave"]), store=str(setting.get("store", "ring")),
                            mode=mode, lead=int(l2["lead"]), split=int(l2["split"]), share=float(l2["share"]),
                            margin=float(l2["margin"]), use_accel=bool(l2["use_accel"]), keep_retired=bool(l2["keep_retired"]),
                            ahead_158=int(CFG["pf158"]["ahead"]), window=int(l2["window"]),
                            min_outcomes=int(l2["min_outcomes"]), sleep_frames=int(l2["sleep_frames"]), **arc2)


def layer2_setting(point: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """The config's layer-2 settings, with a tuning point's lead and share put in. A prefetch runs in one frame
    (split 1): the improved rule has no other form."""
    l2 = {k: v for k, v in CFG["layer2"].items() if not k.startswith("_") and k != "second_candidate"}
    if point:
        l2.update({"lead": int(point["lead"]), "share": float(point["share"])})
    if int(l2["split"]) != 1:
        raise ValueError("layer2.split must be 1")
    rule_config(CFG["v2_setting"], l2, "arc2")  # validates
    rule_config(CFG["v2_setting"], l2, "arc")
    return l2


def tuning_grid(quick: bool) -> List[Dict[str, Any]]:
    """The tuning points: lead x confidence share."""
    if quick:
        return [dict(p) for p in CFG["tuning"]["quick_grid"]]
    g = CFG["tuning"]["grid"]
    return [{"lead": int(lead), "share": float(share)} for lead in g["lead"] for share in g["share"]]


def arm_specs(names: Tuple[str, ...], net: str) -> List[str]:
    """The tool's --arm values for the named arms."""
    kinds = {"whole": "whole", "live": "live", "live_b": "live", "v2": f"v2:{net}", "two160": f"two:{net}",
             "two160_v1": f"two_v1:{net}", "v2_opt": f"v2_opt:{net}",
             "pf158": f"pf158:{net}", "onion": f"onion:{net}", "two165": f"two:{net}", "two_off": f"two_off:{net}"}
    return [f"{n}={kinds[n]}" for n in names]


def _common(mode: str, mesh: str, rig: List[float], unit: float, poses_csv: str, rows_file: str, out: str, *,
            repeats: int, warmup: int, path_file: Optional[str], audit: bool = True) -> List[str]:
    args = ["--mode", mode, "--mesh", _obj(mesh), "--max-group", "64",
            "--rig", ",".join(f"{v:.9g}" for v in rig), "--unit", f"{unit:.9g}", "--poses", poses_csv,
            "--rows", rows_file, "--out", out, "--width", "1024", "--height", "1024", "--hiz-base", "512",
            "--hiz-levels", "4", "--frames", str(FRAMES),
            "--warmup", str(warmup), "--repeats", str(repeats), "--order-seed", str(int(CFG["tuning"]["draw"]["seed"]) + 20261180),
            "--slots", "64", "--verify-every", "16", "--verify-mod", "8",
            "--fallback-limit", "64", "--warm-cycles", str(int(CFG["warm_cycles"])), "--audit-stride", "4" if audit else "0"]
    if path_file is None:
        args += ["--path-amp", str(CFG["path_amp_deg"])]
    else:
        args += ["--path-file", path_file]
    return args


def _run_tool(exe: str, mode: str, mesh: str, rows: List[int], poses_csv: str, arms: List[str], args: List[str],
              out_dir: Path, tag: str, *, rig: List[float], unit: float, repeats: int, warmup: int,
              path_file: Optional[str] = None, prime: bool = True, audit: bool = True) -> Dict[str, Any]:
    """One tool process. Returns the output prefix and the seconds it took. `prime`: the first view is run twice (the
    first copy primes the process; the parsers keep the last copy of a view), as idea 165's flow does."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rows_file = out_dir / f"{tag}_rows.txt"
    rows_file.write_text("".join(f"{v}\n" for v in ([rows[0]] if prime else []) + list(rows)), encoding="utf-8")
    prefix = out_dir / tag
    cmd = [exe] + _common(mode, mesh, rig, unit, poses_csv, str(rows_file), str(prefix), repeats=repeats, warmup=warmup,
                          path_file=path_file, audit=audit)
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


def aa_on_seed(seed: int, seeds: List[int], mode: str = AA_SEEDS) -> bool:
    """Whether the A/A control (live_b) runs on this seed: every seed under "all", the first seed of the run's list only
    under "first" (owner 2026-11-25)."""
    if mode == "all":
        return True
    if mode == "first":
        return int(seed) == int(seeds[0])
    raise ValueError(f"aa_control mode {mode!r} is not 'all' or 'first'")


def arms_for(path: str, first_seed: bool, tier_first: bool = True, aa: bool = True) -> Tuple[str, ...]:
    """Run A's arms. A gate path: the gated arms for every seed and mesh, without the A/A pair where aa is False (a seed
    with no control); with the first seed also v2_opt, and on the first mesh of a tier pf158 and two160_v1 (reported
    arms; trimmed 2026-11-25). A reported path has no A/A pair."""
    if path in GATE_PATHS:
        if not first_seed:
            return ARMS_GATE if aa else ARMS_GATE_NO_AA
        return ARMS_A if tier_first else ARMS_GATE + ARMS_EXTRA
    return ARMS_REP


def meshes_for(path: str, order: List[str], tier_of: Dict[str, str]) -> List[str]:
    """A gate path runs every mesh; a reported path runs the first mesh of each tier (the full run must fit 3 hours)."""
    if path in GATE_PATHS:
        return list(order)
    first: Dict[str, str] = {}
    for m in order:
        first.setdefault(tier_of[m], m)
    return [m for m in order if first[tier_of[m]] == m]


def rows_for(path: str, held: List[int], views: int) -> List[int]:
    """The held-out views a path times: a gate path every one of the run's views; a reported path at most
    REPORTED_VIEWS of them (the first ones)."""
    n = views if path in GATE_PATHS else min(views, REPORTED_VIEWS)
    return list(held[:n])


HOST_DECIDE_REPS = 16   # the tool times a pass's decisions this many times before the real ones (its kDecideReps)


def round_seconds(rows: Dict[Tuple[int, str], Dict[str, str]], views: List[int], arms: Tuple[str, ...]) -> float:
    """Seconds one timed round of one view costs for an arm set, from the tool's own measurements of that view: every
    arm's cold pass (FRAMES frames) and warm pass (FRAMES x warm cycles), GPU time, plus the host decisions (made
    HOST_DECIDE_REPS + 1 times). Mean over the views. Wall-clock differences of short probe runs are noisier than
    the round itself; these are the timer queries' numbers."""
    w = int(CFG["warm_cycles"])
    per_view = []
    for v in views:
        ns = 0.0
        for arm in arms:
            rec = rows[(v, arm)]
            ns += FRAMES * float(rec["cold_ns"]) + FRAMES * w * float(rec["warm_ns"])
            ns += (HOST_DECIDE_REPS + 1) * FRAMES * (1 + w) * float(rec["host_decide_ns"])
        per_view.append(ns / 1e9)
    return float(np.mean(per_view))


def probe_model(t_big: float, t_small: float, per_round: float, v_big: int, v_small: int, rounds: int) -> Dict[str, float]:
    """What one process of an arm set costs, from two probe runs of the tool with the same rounds: t_big seconds for
    v_big views and t_small for v_small, and the cost of one round of one view (round_seconds). The model is
        seconds = startup + views x (per_view + rounds x per_round)
    (per_view: the view's path, its hole audit and its rows)."""
    per_view = max((t_big - t_small) / float(v_big - v_small) - rounds * per_round, 0.0)
    startup = max(t_big - v_big * (per_view + rounds * per_round), 0.0)
    return {"startup": startup, "per_view": per_view, "per_round": per_round}


def first_of_tiers(order: List[str], tier_of: Dict[str, str]) -> List[str]:
    """The first mesh of each tier, in flow order."""
    first: Dict[str, str] = {}
    for m in order:
        first.setdefault(tier_of[m], m)
    return [m for m in order if first[tier_of[m]] == m]


def estimate_minutes(models: Dict[str, Dict[str, Dict[str, float]]], meshes_per_tier: Dict[str, int], views: int, rounds: int,
                     paths: List[str], gate_seeds: int, reported_seeds: int, reported_views: int, trimmed: bool = True) -> Dict[str, float]:
    """Minutes of the timing stage, per tier. models[tier]["gate"]: probe_model of the gated arm set (whole, the A/A
    pair, V2, two160); models[tier]["plain"]: the same for ONE arm without the A/A pair (per_view and per_round per
    arm, startup per process), both measured on the tier's first mesh.
    A gate path, per mesh: the gated set for every seed (never trimmed); beside it, with the first seed, v2_opt, and,
    on the first mesh of the tier only when trimmed, pf158, two160_v1 and run B (the onion, two165). Trimmed: the
    hole audit (reported only, read from the first seed) is not repeated for the other seeds.
    A reported path: the tier's first mesh, the reported arms per seed and run B, `reported_views` views.
    The priming copy of the first view is counted (views + 1)."""
    out: Dict[str, float] = {}
    for tier, n in meshes_per_tier.items():
        g, p = models[tier]["gate"], models[tier]["plain"]
        v1 = views + 1

        def proc(startup: float, per_view: float, per_round: float, v: int) -> float:
            return startup + v * (per_view + rounds * per_round)

        seconds = 0.0
        for path in paths:
            if path in GATE_PATHS:
                later_view = 0.0 if trimmed else g["per_view"]
                later = g if AA_SEEDS == "all" else models[tier]["gate_noaa"]   # the seeds after the first: no A/A pair under "first"
                seconds += n * (proc(g["startup"], g["per_view"], g["per_round"], v1) +
                                (gate_seeds - 1) * proc(later["startup"], later_view, later["per_round"], v1))
                seconds += n * len(ARMS_EXTRA) * v1 * (p["per_view"] + rounds * p["per_round"])
                few = 1 if trimmed else n
                seconds += few * len(ARMS_EXTRA_FIRST) * v1 * (p["per_view"] + rounds * p["per_round"])
                seconds += few * proc(p["startup"], len(ARMS_B) * p["per_view"], len(ARMS_B) * p["per_round"], v1)
            else:
                vr = min(views, reported_views) + 1
                seconds += reported_seeds * proc(p["startup"], len(ARMS_REP) * p["per_view"], len(ARMS_REP) * p["per_round"], vr)
                seconds += proc(p["startup"], len(ARMS_B) * p["per_view"], len(ARMS_B) * p["per_round"], vr)
        out[tier] = seconds / 60.0
    return out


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
        mine = _run_time(str(TOOL), m, one, _poses_csv(m), arm_specs(("v2", "two_off", "v2_opt"), net), cache_args(v2),
                         probe / "mine160", "mine160", **kw)
        for arm in ("v2", "two_off", "v2_opt"):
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
        res = _run_time(str(TOOL), m, three, _poses_csv(m), arm_specs(("two160", "two160_v1", "pf158"), net),
                        cache_args(v2) + layer2_args(l2), ctx.stage_dir / "rule_vs_tool", "rule", **kw)
        rig, unit, views = PA.read_eyes(res["prefix"] + "_eyes.csv")
        rule_check: Dict[str, Any] = {}
        for arm, mode in (("two160", "arc2"), ("two160_v1", "arc"), ("pf158", "pf158")):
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
                                    ctx.stage_dir / "tune" / f"L{l2['lead']}_S{l2['share']:g}" / path, m,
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
    return Stage("tune", guarded(fn), "layer 2's lead and share, chosen on the tuning views, frozen before timing")


def estimate_stage() -> Stage:
    def fn(ctx: Context):
        quick = ctx.mode == "quick"
        pr = CFG["estimate_probe"]
        l2 = ctx.out["chosen"]
        tiers: Dict[str, List[str]] = {}
        for m in CFG["meshes"]:
            tiers.setdefault(_mesh(m)["tier"], []).append(m)
        plain_arms = ("whole", "v2", "two160")
        rounds_probe, big = int(pr["rounds"]), int(pr["views"])
        models: Dict[str, Dict[str, Any]] = {}
        probe_seconds = 0.0
        for tier, tier_meshes in sorted(tiers.items()):
            m = tier_meshes[0]
            info = _mesh(m)
            net = _net(m, SEEDS[0])

            def run(arms: Tuple[str, ...], views: int, tag: str) -> Dict[str, Any]:
                return _run_time(str(TOOL), m, info["held"][:views], _poses_csv(m), arm_specs(arms, net),
                                 cache_args(CFG["v2_setting"]) + layer2_args(l2), ctx.stage_dir / "probe" / m, tag,
                                 rig=info["rig"], unit=info["unit"], repeats=rounds_probe, warmup=0)

            entry: Dict[str, Any] = {"mesh": m}
            for name, arms in (("gate", ARMS_GATE), ("plain", plain_arms)):
                run(arms, 1, f"{name}_warm")        # a first process of this arm set pays one-off costs (driver, files): not timed
                r_big, r_small = run(arms, big, f"{name}_big"), run(arms, 1, f"{name}_small")
                probe_seconds += float(r_big["seconds"]) + float(r_small["seconds"])
                per_round = round_seconds(r_big["rows"], info["held"][:big], arms)
                model = probe_model(float(r_big["seconds"]), float(r_small["seconds"]), per_round, big + 1, 2, rounds_probe)
                if name == "plain":                                           # per arm
                    model = {"startup": model["startup"], "per_view": model["per_view"] / len(arms), "per_round": model["per_round"] / len(arms)}
                if name == "gate":   # the gated set without the A/A pair (the seeds after the first under "first"): same probe rows
                    entry["gate_noaa"] = dict(model, per_round=round_seconds(r_big["rows"], info["held"][:big], ARMS_GATE_NO_AA))
                entry[name] = model
            models[tier] = entry
        rounds = int(CFG["repeats"]["full"]) + int(CFG["warmup"]["full"])
        all_paths = path_names([OWN] + [s["name"] for s in CFG["settings_163"]] + ["mom", "nomom"])
        per_tier = {t: len(v) for t, v in tiers.items()}
        views = int(CFG["full_views"])
        m1 = estimate_minutes(models, per_tier, views, rounds, all_paths, len(SEEDS), 1, REPORTED_VIEWS)
        untrimmed = estimate_minutes(models, per_tier, views, rounds, all_paths, len(SEEDS), 1, views, trimmed=False)
        gate_only = estimate_minutes(models, per_tier, views, rounds, list(GATE_PATHS), len(SEEDS), 1, REPORTED_VIEWS)
        # what cannot be trimmed: the gated arm set on the two gate paths, every mesh, seed and view
        def gate_model(t: str, seed_index: int) -> Dict[str, float]:
            """The gated set's cost model for one seed of a tier: the A/A pair only where aa_on_seed says so."""
            return models[t]["gate"] if (seed_index == 0 or AA_SEEDS == "all") else models[t]["gate_noaa"]
        core = sum(per_tier[t] * len(GATE_PATHS) *
                   sum(gate_model(t, i)["startup"] + (views + 1) * rounds * gate_model(t, i)["per_round"] for i in range(len(SEEDS)))
                   for t in tiers) / 60.0
        # the tuning stage: every point, one mesh per tier, the tuning paths, the tuning views, one arm
        tune_min = sum(len(tuning_grid(False)) * len(CFG["tuning"]["paths"]) *
                       (models[t]["plain"]["startup"] + (TUNE_N + 1) * (models[t]["plain"]["per_view"] + rounds * models[t]["plain"]["per_round"]))
                       for t in tiers) / 60.0
        total = sum(m1.values()) + tune_min
        reported_seeds = [SEEDS[0]]
        stop_line = ESTIMATE_LIMIT_MIN * ESTIMATE_STOP_FACTOR
        est = {"mode": ctx.mode, "probe_models": models, "probe_seconds": probe_seconds,
               "timing_minutes_per_tier": m1, "timing_minutes": sum(m1.values()),
               "timing_minutes_gate_paths_only": sum(gate_only.values()),
               "timing_minutes_gated_arms_alone": core,
               "timing_minutes_before_the_trim": sum(untrimmed.values()),
               "tuning_minutes": tune_min, "full_minutes": total,
               "limit_minutes": ESTIMATE_LIMIT_MIN, "stop_above_minutes": stop_line,
               "reported_seeds": reported_seeds, "reported_views": REPORTED_VIEWS,
               "note": "timing and tuning; the profile, breakdown and screenshot stages add a few minutes; a cooldown, when the "
                       "GPU is hot, is not counted. timing_minutes_gated_arms_alone is the gate's own work (whole, the A/A pair on the "
                       "first seed only, V2, two160 on the two gate paths, 9 meshes, 3 seeds, 108 views, 10 timed rounds): no trim of "
                       "reported work can go below it"}
        (ctx.stage_dir / "estimate.json").write_text(json.dumps(est, indent=1, sort_keys=True), encoding="utf-8")
        print(f"  ESTIMATE FOR THE FULL RUN: about {total:.0f} minutes (timing {sum(m1.values()):.0f}, tuning {tune_min:.0f}); before the "
              f"trim of reported work {sum(untrimmed.values()) + tune_min:.0f}; the gated arms alone {core:.0f}; stop line {stop_line:.0f}")
        if not quick:
            if not glob.glob(str(fc.output_root(IDEA, "quick") / "*_estimate" / "estimate.json")):
                raise Incomplete("the full run's estimate needs a completed quick run: none found; run the quick run first")
            if total > stop_line:
                raise Incomplete(f"FULL RUN ESTIMATED {total:.0f} MIN, over the {stop_line:.0f} MIN stop line (the gated arms alone "
                                 f"need {core:.0f}): wait for the owner")
        return {"estimate": est, "reported_seeds": reported_seeds}
    return Stage("estimate", guarded(fn), "full-run minutes from a probe on the first mesh of each tier; far over 3 hours stops loudly")


def timing_stage() -> Stage:
    def fn(ctx: Context):
        if TU.verify_frozen(ctx.out["frozen_file"]) != ctx.out["frozen_sha256"]:
            raise fc.StepFailed("the frozen settings changed before timing")
        l2 = ctx.out["chosen"]
        v2, onion = CFG["v2_setting"], CFG["onion_setting"]
        seeds = [int(s) for s in ctx.p["seeds"]]
        tier_of = {m: ctx.out["meshes"][m]["tier"] for m in ctx.out["order"]}
        firsts = first_of_tiers(ctx.out["order"], tier_of)
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            kw = dict(rig=info["rig"], unit=info["unit"], repeats=int(ctx.p["repeats"]), warmup=int(ctx.p["warmup"]))
            for path in ctx.out["paths"]:
                if m not in meshes_for(path, ctx.out["order"], tier_of):
                    continue
                rows = rows_for(path, info["held"], int(ctx.p["views"]))
                pf = None if path == OWN else ctx.out["path_files"][m][path]
                for seed in seeds_for(path, seeds, ctx.out["reported_seeds"]):
                    d = ctx.stage_dir / m / path / f"s{seed}"
                    # the hole audit is reported only and read from the first seed: the other seeds do not repeat it
                    a = _run_time(str(TOOL), m, rows, _poses_csv(m),
                                  arm_specs(arms_for(path, seed == seeds[0], m in firsts, aa_on_seed(seed, seeds)), _net(m, seed)),
                                  cache_args(v2) + layer2_args(l2, v2), d, "a", path_file=pf, audit=seed == seeds[0], **kw)
                    entry = {"rows": rows, "a": a["prefix"]}
                    if seed == seeds[0] and m in firsts:
                        b = _run_time(str(TOOL), m, rows, _poses_csv(m), arm_specs(ARMS_B, _net(m, seed)),
                                      cache_args(onion) + layer2_args(l2, onion), d, "b", path_file=pf, **kw)
                        entry["b"] = b["prefix"]
                    out[f"{m}|{path}|{seed}"] = entry
        return {"timing": out}
    return Stage("timing", guarded(fn), "held-out views: whole, live (A/A), V2, two160; pf158, two160_v1, v2_opt, the onion and two165 beside them")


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
                res = _run_tool(str(TOOL), "frames", m, rows, _poses_csv(m), arm_specs(("whole", "v2", "two160", "two160_v1"), _net(m, SEEDS[0])),
                                cache_args(CFG["v2_setting"]) + layer2_args(l2), ctx.stage_dir / m / path, "frames",
                                rig=info["rig"], unit=info["unit"], repeats=int(pr["repeats"]), warmup=int(pr["warmup"]),
                                path_file=None if path == OWN else ctx.out["path_files"][m][path])
                out[f"{m}|{path}"] = {"rows": rows, "csv": res["prefix"] + "_frames.csv"}
        return {"profile": out}
    return Stage("profile", guarded(fn), "one GPU timer query per frame on the gate paths: p50, p95, p99 (reported only)")


STAGE_NAMES = ("h_zone", "h_promote", "h_predict", "h_rest", "s_l1", "s_l2", "s_draw", "s_other", "g_l1_setup", "g_l1_pass",
               "g_l1_barrier", "g_l2", "g_draw", "g_other", "h_decide", "s_submit", "g_frame")
STAGE_LABELS = {
    "h_zone": "host: zone tests", "h_promote": "host: list promotion and store", "h_predict": "host: prediction, cover test, anchors",
    "h_rest": "host: the rest of the decision", "s_l1": "host: submit of layer 1's run", "s_l2": "host: submit of layer 2's runs",
    "s_draw": "host: submit of the draw", "s_other": "host: submit of anything else",
    "g_l1_setup": "GPU: layer-1 run, set-up (counter reset, bindings, uniforms)", "g_l1_pass": "GPU: layer-1 run, the network pass",
    "g_l1_barrier": "GPU: layer-1 run, the barrier", "g_l2": "GPU: layer-2 prefetch runs", "g_draw": "GPU: the draw",
    "g_other": "GPU: anything else (the live arm's pyramid)", "h_decide": "host: whole decision", "s_submit": "host: whole submit",
    "g_frame": "GPU: whole frame (sum of the stages)"}


def read_stages(path: Path) -> Dict[Tuple[int, str], Dict[str, float]]:
    """The tool's PREFIX_stages.csv as {(view, arm): {column: number}}; the last copy of a view wins."""
    return {key: {k: float(v) for k, v in rec.items() if k not in ("view", "arm")} for key, rec in parse_table(path).items()}


def stage_table(recs: List[Dict[str, float]], frames: int) -> Dict[str, Any]:
    """One arm's breakdown over its views (median over views): per stage the mean per frame, p50, p95, p99, the share of
    frames that have the stage and the mean over those frames, in microseconds; and the counts per frame."""
    med = lambda k: float(np.median([r[k] for r in recs]))  # noqa: E731
    out: Dict[str, Any] = {"stages": {}, "views": len(recs)}
    for name in STAGE_NAMES:
        out["stages"][name] = {"mean_us": med(f"{name}_mean") / 1e3, "p50_us": med(f"{name}_p50") / 1e3, "p95_us": med(f"{name}_p95") / 1e3,
                               "p99_us": med(f"{name}_p99") / 1e3, "frames_share": med(f"{name}_n") / frames,
                               "when_us": med(f"{name}_when") / 1e3}
    n = float(np.mean([r["frames"] for r in recs]))
    mean = lambda k: float(np.mean([r[k] for r in recs]))  # noqa: E731
    used = mean("spare_hits") - mean("retired_hits")
    out["per_frame"] = {"misses": mean("misses") / n, "prefetches_issued": mean("prefetches") / n, "prefetches_used": used / n,
                        "prefetches_wasted": mean("wasted") / n, "retired_list_hits": mean("retired_hits") / n}
    return out


def read_cost(path: Path) -> Dict[str, float]:
    """The tool's PREFIX_cost.csv as {impl|runs: microseconds of GPU time per frame, median over views}."""
    body = [ln for ln in Path(path).read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]
    by: Dict[str, List[float]] = {}
    seen: Dict[Tuple[str, str], float] = {}
    for rec in csv.DictReader(body):
        seen[(rec["view"], f"{rec['impl']}|{rec['runs']}")] = float(rec["gpu_ns"]) / 1e3   # the last copy of a view wins
    for (_, key), v in seen.items():
        by.setdefault(key, []).append(v)
    return {k: float(np.median(v)) for k, v in by.items()}


def breakdown_stage() -> Stage:
    def fn(ctx: Context):
        bd = CFG["breakdown"]
        quick = ctx.mode == "quick"
        n_views = int(bd["quick_views"] if quick else bd["views"])
        l2 = ctx.out["chosen"]
        first_of_tier: Dict[str, str] = {}
        for m in ctx.out["order"]:
            first_of_tier.setdefault(ctx.out["meshes"][m]["tier"], m)
        out: Dict[str, Any] = {}
        for tier, m in sorted(first_of_tier.items()):
            info = ctx.out["meshes"][m]
            rows = info["held"][:min(n_views, int(ctx.p["views"]))]
            net = _net(m, SEEDS[0])
            entry: Dict[str, Any] = {"mesh": m, "rows": rows, "stages": {}}
            for path in [p for p in bd["paths"] if p in ctx.out["paths"]]:
                files = []
                for tag, arms, setting in (("stages_a", ARMS_STAGES, CFG["v2_setting"]), ("stages_b", ARMS_STAGES_B, CFG["onion_setting"])):
                    res = _run_tool(str(TOOL), "stages", m, rows, _poses_csv(m), arm_specs(arms, net),
                                    cache_args(setting) + layer2_args(l2, setting), ctx.stage_dir / m / path, tag,
                                    rig=info["rig"], unit=info["unit"], repeats=int(bd["repeats"]), warmup=int(bd["warmup"]),
                                    path_file=None if path == OWN else ctx.out["path_files"][m][path])
                    files.append(res["prefix"] + "_stages.csv")
                entry["stages"][path] = files
            crow = info["held"][:min(int(bd["cost_views"]), int(ctx.p["views"]))]
            res = _run_tool(str(TOOL), "cost", m, crow, _poses_csv(m), [f"net=v1:{net}"], cache_args(CFG["v2_setting"]),
                            ctx.stage_dir / m / "cost", "cost", rig=info["rig"], unit=info["unit"],
                            repeats=int(bd["cost_repeats"]), warmup=int(bd["cost_warmup"]))
            entry["cost"] = res["prefix"] + "_cost.csv"
            out[tier] = entry
        return {"breakdown": out}
    return Stage("breakdown", guarded(fn), "per-stage cost per frame and the cost of one network run (separate pass, reported only)")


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
                                    cache_args(setting) + layer2_args(l2, setting), ctx.stage_dir / m / path, tag,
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
        firsts = first_of_tiers(ctx.out["order"], tier_of)
        units: Dict[str, Any] = {}
        for tier, tier_meshes in sorted(tiers.items()):
            res: Dict[str, Any] = {"meshes": tier_meshes, "paths": {}}
            checks: Dict[str, Any] = {}
            aa_all = True
            for path in ctx.out["paths"]:
                gated = path in GATE_PATHS
                meshes = [m for m in tier_meshes if m in meshes_for(path, ctx.out["order"], tier_of)]
                use = seeds_for(path, seeds, ctx.out["reported_seeds"])
                a = arrays(meshes, path, use, ARMS_GATE_NO_AA if gated else ARMS_REP, "a")
                # the A/A control: every seed under "all", the first seed of the run only under "first" (owner 2026-11-25)
                aa_seeds = list(use) if AA_SEEDS == "all" else [seeds[0]]
                # reported arms: v2_opt on every mesh of the path; pf158, two160_v1 and run B on the tier's first mesh
                first = [m for m in meshes if m in firsts]
                a0 = arrays(meshes, path, [seeds[0]], ("v2", "two160", "v2_opt"), "a")
                a1 = arrays(first, path, [seeds[0]], ("v2", "two160", "two160_v1") + (("pf158",) if gated else ()), "a")
                b = arrays(first, path, [seeds[0]], ARMS_B, "b")
                vs_v2 = G.gate_tier(a["two160"], a["v2"])
                vs_whole = G.gate_tier(a["two160"], a["whole"])
                aa = None
                if gated:
                    try:
                        aa_arr = arrays(meshes, path, aa_seeds, ("live", "live_b"), "a")
                    except KeyError as e:
                        raise fc.StepFailed(f"{tier} {path}: the A/A control (live_b) is missing from seed(s) {aa_seeds}: {e}")
                    aa = dict(G.aa_check(aa_arr["live"], aa_arr["live_b"]), seeds=aa_seeds, meshes=len(meshes),
                              views=int(aa_arr["live"].shape[2]))
                if path == OWN:
                    checks["own_vs_v2"], checks["own_vs_whole"] = vs_v2, vs_whole
                    aa_all = aa_all and aa["ok"]
                if path == FAST:
                    checks["fast_vs_v2"] = vs_v2
                    aa_all = aa_all and aa["ok"]
                runs_all: Dict[str, List[float]] = {}
                holes_all: Dict[str, List[float]] = {}
                wasted_all: Dict[str, List[float]] = {}
                for m in meshes:
                    t = timing[f"{m}|{path}|{seeds[0]}"]
                    for run, arms in (("a", arms_for(path, True, m in firsts)), ("b", ARMS_B if m in firsts else ())):
                        if not arms:
                            continue
                        rows = parse_time(Path(t[run] + "_time.csv"))["rows"]
                        two = parse_table(Path(t[run] + "_two.csv"))
                        for arm in arms:
                            runs_all.setdefault(arm, []).append(float(np.mean([_runs_per_frame(rows[(v, arm)]) for v in t["rows"]])))
                            if arm not in ("whole",):
                                holes_all.setdefault(arm, []).append(float(np.mean([_holes(rows[(v, arm)]) for v in t["rows"]])))
                            if arm in ("two160", "two160_v1", "pf158", "two165"):
                                w = wasted_pct(two, t["rows"], arm)
                                wasted_all.setdefault(arm, [])
                                if w is not None:
                                    wasted_all[arm].append(w)
                # each arm's mean over the meshes that time it (the first seed)
                runs = {arm: float(np.mean(v)) for arm, v in runs_all.items()}
                holes = {arm: float(np.mean(v)) for arm, v in holes_all.items()}
                wasted: Dict[str, Optional[float]] = {arm: (max(v) if v else None) for arm, v in wasted_all.items()}
                res["paths"][path] = {
                    "seeds": use, "meshes": meshes,
                    "two160_vs_v2": {"median": vs_v2["median"], "ci_upper": vs_v2["ci"]["hi"], "per_mesh": vs_v2["per_mesh"]},
                    "two160_vs_whole": {"median": vs_whole["median"], "ci_upper": vs_whole["ci"]["hi"]},
                    "v2_vs_whole": G.tier_ratio(a["v2"], a["whole"])["median"],
                    "pf158_vs_v2": G.tier_ratio(a1["pf158"], a1["v2"])["median"] if "pf158" in a1 else None,
                    # reported, first seed: the improved rule against the best single-layer version, the first rule,
                    # and what the lean run alone buys V2
                    "two160_vs_v2opt": G.tier_ratio(a0["two160"], a0["v2_opt"])["median"],
                    "two160_vs_v1": G.tier_ratio(a1["two160"], a1["two160_v1"])["median"],
                    "v1_vs_v2": G.tier_ratio(a1["two160_v1"], a1["v2"])["median"],
                    "v2opt_vs_v2": G.tier_ratio(a0["v2_opt"], a0["v2"])["median"],
                    "two165_vs_onion": G.tier_ratio(b["two165"], b["onion"])["median"],
                    "onion_vs_v2": float(np.median(G.pooled_ratio(b["onion"][0], a1["v2"][0]))),
                    "aa": aa, "runs_per_frame": runs, "holes_share": holes, "wasted_pct_worst_mesh": wasted,
                }
            spikes: Dict[str, Any] = {}
            for path in [p for p in CFG["profile"]["paths"] if p in ctx.out["paths"]]:
                per_arm: Dict[str, Dict[str, List[float]]] = {}
                for m in tier_meshes:
                    pr = ctx.out["profile"][f"{m}|{path}"]
                    table = parse_table(Path(pr["csv"]))
                    for v in pr["rows"]:
                        for arm in ("whole", "v2", "two160", "two160_v1"):
                            if (v, arm) not in table:
                                continue
                            rec = table[(v, arm)]
                            for k in ("p50_ns", "p95_ns", "p99_ns", "max_ns", "mean_ns"):
                                per_arm.setdefault(arm, {}).setdefault(k, []).append(float(rec[k]))
                spikes[path] = {arm: {k: float(np.median(v)) for k, v in d.items()} for arm, d in per_arm.items()}
            res["spikes_ns_median_over_views"] = spikes
            bd = ctx.out.get("breakdown", {}).get(tier)
            if bd:
                tables: Dict[str, Any] = {}
                for path, files in bd["stages"].items():
                    recs: Dict[Tuple[int, str], Dict[str, float]] = {}
                    for file in files:
                        recs.update(read_stages(Path(file)))
                    tables[path] = {arm: stage_table([recs[(v, arm)] for v in bd["rows"]], 2 * FRAMES)
                                    for arm in ARMS_STAGES + ARMS_STAGES_B if (bd["rows"][0], arm) in recs}
                res["breakdown"] = {"mesh": bd["mesh"], "views": len(bd["rows"]), "stages": tables, "cost_us": read_cost(Path(bd["cost"]))}
            res["checks"] = {k: {"median": v["median"], "ci_upper": v["ci"]["hi"], "passed": v["passed"]} for k, v in checks.items()}
            res["aa_ok"] = bool(aa_all)
            res["row"] = G.gate_row(tier, checks) if all(k in checks for k in G.GATE_CHECKS) else None
            res["decision"] = G.decide_tier(checks, aa_all) if res["row"] is not None else "INCOMPLETE"
            units[tier] = res
        return {"units": units}
    return Stage("score", guarded(fn), "per tier: the gate's three ratios, bootstrap ranges, the A/A control, the reported tables")


def breakdown_lines(units: Dict[str, Any]) -> List[str]:
    """The cost breakdown as report lines: what one network run costs against the draw, then the per-stage table of
    every arm. Microseconds. From the separate breakdown pass, never the gated timing."""
    if not any(u.get("breakdown") for u in units.values()):
        return []
    L = ["", "## Where the time goes (separate pass with per-stage timers; reported only, never the gated time)", "",
         "### What one network run costs against one frame's draw (GPU microseconds per frame, pooled passes)", "",
         "| tier | mesh | whole-mesh draw | list draw (a hit frame) | + 1 run, copied pass | + 1 run, lean compute pass | + 1 run, vertex-stage pass | "
         "+ 2 runs in one vertex-stage pass | + 4 runs in one vertex-stage pass | + 4 runs in one compute pass | one copied run / hit-frame draw |",
         "|---|" + "---|" * 10]
    for tier, u in sorted(units.items()):
        b = u.get("breakdown")
        if not b:
            continue
        c = b["cost_us"]
        draw = c["draw|0"]
        over = lambda k: f"{c[k] - draw:.1f}"  # noqa: E731
        L.append(f"| {tier} | {b['mesh']} | {c['whole|0']:.1f} | {draw:.1f} | {over('copied|1')} | {over('lean|1')} | {over('vertex|1')} | "
                 f"{over('vertex_one|2')} | {over('vertex_one|4')} | {over('lean_one|4')} | {(c['copied|1'] - draw) / draw:.1f} x |")
    L += ["", "The '+' columns are the time added to the list draw. A pass has a fixed cost; a further run in the same pass "
          "costs little. Leaving out the barrier or the counter reset changes the cost of a run by a few percent only "
          "(the cost file's x_ rows)."]
    for tier, u in sorted(units.items()):
        b = u.get("breakdown")
        if not b:
            continue
        for path, arms in b["stages"].items():
            L += ["", f"### {tier} ({b['mesh']}, {b['views']} views), path {path}: per frame, microseconds", "",
                  "Each cell: mean over all frames / p50 / p95 / p99; in brackets, the share of frames that have the stage and its "
                  "mean over those frames.", "", "| stage | " + " | ".join(arms) + " |", "|---|" + "---|" * len(arms)]
            for name in STAGE_NAMES:
                cells = []
                for arm in arms:
                    st = arms[arm]["stages"][name]
                    cell = f"{st['mean_us']:.2f} / {st['p50_us']:.2f} / {st['p95_us']:.2f} / {st['p99_us']:.2f}"
                    if name not in ("h_zone", "h_promote", "h_predict", "h_rest", "h_decide", "s_submit", "g_frame"):
                        cell += f" ({100.0 * st['frames_share']:.0f} %: {st['when_us']:.2f})"
                    cells.append(cell)
                L.append(f"| {STAGE_LABELS[name]} | " + " | ".join(cells) + " |")
            for key, label in (("misses", "count per frame: misses (layer-1 runs)"), ("prefetches_issued", "count per frame: prefetches issued"),
                               ("prefetches_used", "count per frame: prefetches used"), ("prefetches_wasted", "count per frame: prefetches wasted"),
                               ("retired_list_hits", "count per frame: zone changes served by a kept list")):
                L.append(f"| {label} | " + " | ".join(f"{arms[arm]['per_frame'][key]:.4f}" for arm in arms) + " |")
    L += ["", "The per-stage timers add work to every frame, and a lean frame's layer 1 and layer 2 are submitted as two passes "
          "there so each can be timed (the timed arms submit them as one), so these numbers place the cost; they are not the gated time."]
    return L


def aa_control_line(units: Dict[str, Any]) -> str:
    """The A/A control's coverage as one plain sentence: the first seed only under "first" (owner 2026-11-25)."""
    if AA_SEEDS == "all":
        return "A/A control (live_b, the live baseline a second time): run on every seed."
    parts, first = [], None
    for tier, u in sorted(units.items()):
        for path in (OWN, FAST):
            aa = (u.get("paths") or {}).get(path, {}).get("aa")
            if aa:
                first = aa["seeds"][0] if first is None else first
                parts.append(f"{tier} on {path}: {aa['meshes']} meshes, {aa['views']} views")
    if first is None:
        return "A/A control (live_b): no gate path in these units."
    return (f"A/A control (live_b, the live baseline a second time): run on the FIRST seed only (seed {first}; owner 2026-11-25), "
            f"not on every seed. It covers: {'; '.join(parts)}.")


def summary_lines(mode: str, units: Dict[str, Any], chosen: Dict[str, Any], step1: Dict[str, Any], shots: Dict[str, Any]) -> List[str]:
    """gate_summary.md as lines. Ratios are arm / baseline: below 1 is faster."""
    L = [f"# gate summary (idea 180, two-layer inference on the onion cache)", "", f"mode: {mode}", "",
         f"Layer 2 setting (frozen before timing): lead {chosen['lead']}, share {chosen['share']}, margin {chosen['margin']}; "
         f"improved rule: ahead-centred miss {'on' if chosen['miss_ahead'] else 'off'}, zone widened to hold {chosen['wide_steps']} "
         f"step(s) up to {chosen['zone_max_deg']} degrees, {chosen['chain']} spare list(s), layer 2 in a layer-1 frame "
         f"{'on' if chosen['same_frame'] else 'off'}; lean run: {CFG['lean_impl']} pass.",
         f"Step 1 (rule simulation): two160 cut network runs by {step1['cut_own_pct']:.1f} % on winner 160's own path and by "
         f"{step1['cut_fast_pct']:.1f} % on the 0.5 degrees per frame path.", "",
         aa_control_line(units), "", "## Gate (option A): two160 against V2 and the whole mesh", "",
         "| tier | own path vs V2 | CI upper | own path vs whole | CI upper | 0.5 deg path vs V2 | CI upper | A/A ok | tier result |",
         "|---|---|---|---|---|---|---|---|---|"]
    for tier, u in sorted(units.items()):
        c = u["checks"]
        cell = lambda k: (f"{c[k]['median']:.4f} ({G.pct(c[k]['median'])}) | {c[k]['ci_upper']:.4f}" if k in c else "n/a | n/a")  # noqa: E731
        L.append(f"| {tier} | {cell('own_vs_v2')} | {cell('own_vs_whole')} | {cell('fast_vs_v2')} | {'yes' if u['aa_ok'] else 'NO'} | {u['decision']} |")
    L += ["", "## Every path (reported; the gate reads the two gate paths only)", "",
          "two160 = the improved rule; two160_v1 = the first rule; v2_opt = V2's decisions with the lean network run (the "
          "best single-layer version). The columns after 'two160 vs whole' are from the first seed; pf158, two160_v1, the "
          "onion and two165 are timed on the first mesh of each tier.", "",
          "| tier | path | meshes | seeds | two160 vs V2 | two160 vs whole | two160 vs v2_opt | two160 vs two160_v1 | v2_opt vs V2 | V2 vs whole | pf158 vs V2 | "
          "two165 vs onion | runs/frame V2 | runs/frame two160_v1 | runs/frame two160 | "
          "wasted prefetches two160 | holes V2 | holes two160_v1 | holes two160 |", "|---|" + "---|" * 18]
    num = lambda v: "n/a" if v is None else f"{v:.4f}"  # noqa: E731
    for tier, u in sorted(units.items()):
        for path, r in u["paths"].items():
            w = r["wasted_pct_worst_mesh"].get("two160")
            L.append(f"| {tier} | {path} | {len(r['meshes'])} | {len(r['seeds'])} | {r['two160_vs_v2']['median']:.4f} | {r['two160_vs_whole']['median']:.4f} | "
                     f"{num(r['two160_vs_v2opt'])} | {num(r['two160_vs_v1'])} | {num(r['v2opt_vs_v2'])} | "
                     f"{r['v2_vs_whole']:.4f} | {num(r['pf158_vs_v2'])} | {r['two165_vs_onion']:.4f} | {r['runs_per_frame']['v2']:.4f} | "
                     f"{r['runs_per_frame']['two160_v1']:.4f} | {r['runs_per_frame']['two160']:.4f} | {'n/a' if w is None else f'{w:.1f} %'} | "
                     f"{100.0 * r['holes_share']['v2']:.3f} % | {100.0 * r['holes_share']['two160_v1']:.3f} % | {100.0 * r['holes_share']['two160']:.3f} % |")
    L += breakdown_lines(units)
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
          timing_stage(), profile_stage(), breakdown_stage(), shots_stage(), score_stage(), summary_stage()]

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

TIMED_STAGES = ["tune", "estimate", "timing", "profile", "breakdown"]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=TIMED_STAGES)


def main() -> None:
    PIPE.main()


if __name__ == "__main__":
    main()
