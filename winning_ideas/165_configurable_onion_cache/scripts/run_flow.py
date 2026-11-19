"""
Idea 165 (build 2026-11-19): the configurable onion cache. Winner 160's V2 (one stored answer, zone 2, per-view reset)
is the strongest baseline; this flow tunes K anchors, zone, search and protocol on TUNING views only, freezes the
choice, then times the held-out views of idea 149 against V2 and the plain whole-mesh draw, in the same tool.

The tool is this idea's build (cpp/, build-variants/x165, pinned). Its V2 is idea 149's V2 (the reference tool,
build-variants/x149, pinned, is run for the same-as-149 check). Nothing is trained here: the weights are idea 149's.

Stages (the pipeline engine of playground/_shared):

    source     the pins (tool, reference tool, weights, held lists, meshes, poses, idea 101's state), then the meshes
               and held-out rows read from idea 101's recorded state; never re-run
    tool       the tool's self-check, then the same-as-149 check: K=1, zone 2, linear, per view on one held view;
               the net-run counts of this tool's V2 and onion arm must equal the reference tool's V2 counts
    split      held-out views: idea 149's rows (108 per mesh). Tuning views: 24 uniform random directions from the rig
               (seed 165), each at least 5 degrees from every held-out direction; written as extra poses
    tune       TUNING views only, through HeldOutGuard. Grid per protocol (K x zone x search); the target is the onion's
               whole frame time, every cost counted. One setting per protocol is chosen and frozen (sha256) before timing
    estimate   full run: the time estimate scaled from the completed quick run; stops a full run over 3 hours, loudly
    timing     held-out views: per mesh and seed, the baseline (K=1, zone 2, linear, per view = V2), the tuned onion per
               protocol, the A/A twin of the baseline, the whole-mesh draw, and the reported arms (two-layer); quick mode
               trims the reported arms
    score      per tier (per-view protocol, gated) and the tour protocol beside it: worst of 3 seeds per mesh, medians,
               95 % bootstrap, A/A control, holes (reported only)
    summary    gate_summary.md; the decision by GATE_SPEC (declared standard gate), per tier; quick never decides

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]

Plan: .ignore/implementation/plan_configurable_onion_cache.md. The tour protocol is new: no earlier baseline record.
"""
from __future__ import annotations

import functools
import glob
import json
import shutil
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, GateFailed, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402
import onion_rule as R  # noqa: E402
import gate_math as G  # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "configurable_onion_cache.json").read_text(encoding="utf-8"))
TOOL = fc.REPO / CFG["tool"]
REF_TOOL = fc.REPO / CFG["reference_tool"]
TIER_OF = {"T100k": "T100k", "T250k": "T250k", "T500k": "T500k"}
SEEDS = list(CFG["seeds"])
TUNE_SEED = int(CFG["tuning"]["draw"]["seed"])
TUNE_N = int(CFG["tuning"]["draw"]["count"])
TUNE_SEP = float(CFG["tuning"]["draw"]["min_separation_deg"])
TOUR_SEED = int(CFG["tour"]["order_seed"])
ESTIMATE_LIMIT_MIN = float(CFG["estimate_limit_minutes"])
ESTIMATE_STOP_FACTOR = float(CFG["estimate_stop_factor"])

GATE = (
    "DECLARED under the standard gate (owner_decisions 138 and 140; PLAYGROUND_RULES sections 16 and 17): for every size "
    "tier (T100k, T250k, T500k), on idea 96's 9 merged meshes and the held-out views of idea 149, each view walked as a "
    "camera path (cold pass then warm pass), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the "
    "tuned onion's whole frame time (per-view-reset protocol; every cost counted) is below winner 160's V2 setting run in "
    "the same tool and protocol AND below the plain whole-mesh draw, and the upper end of the 95 % bootstrap range (10000 "
    "resamples of the held-out views, seed 20261109, the same view indices for every mesh of the tier) is below 1 against "
    "each. A/A control (the baseline twice, adjacent, alternating) must be within 0.25 % of 1 with a CI half-width of at "
    "most 0.5 %, else INCOMPLETE; the RTX 3080 renderer is required, else INCOMPLETE. Holes are reported only. The tour "
    "protocol is reported beside the gate as a second result; it is new and has no earlier baseline record."
)
DECLARED = "Standard gate declared for this build under owner_decisions 138 and 140 (per tier, V2 setting and whole mesh)"

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_v2", "<", 1.0), Criterion("ci_upper_vs_v2", "<", 1.0),
              Criterion("median_ratio_vs_whole", "<", 1.0), Criterion("ci_upper_vs_whole", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=3,
    model_scored=False,  # a cache: its numbers are timed frames, not a model's predictions
    baseline="winner 160's V2 setting (same tool, same protocol) and the plain whole-mesh draw, timed in the same run",
    notes="one row per size tier; holes and the tour protocol are reported, not gated",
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


def _poses(m: str) -> List[List[float]]:
    """Idea 95's poses for one mesh: index, eye, target, up, fovy, azimuth, elevation, radius (the CSV's columns)."""
    rows = []
    for line in (fc.REPO / CFG["poses"][m]["path"]).read_text(encoding="utf-8").splitlines():
        if not line or line[0] in "#i":
            continue
        rows.append([float(v) for v in line.split(",")])
    return rows


def _check_pins() -> None:
    entries = [(fc.REPO / CFG["tool"], CFG["tool_sha256"]), (REF_TOOL, CFG["reference_tool_sha256"]),
               (fc.REPO / CFG["source_state"]["path"], CFG["source_state"]["sha256"])]
    entries += [(fc.REPO / e["path"], e["sha256"]) for e in CFG["weights"].values()]
    entries += [(fc.REPO / e["path"], e["sha256"]) for e in CFG["held_rows"].values()]
    entries += [(fc.REPO / e["path"], e["sha256"]) for e in CFG["mesh_obj"].values()]
    entries += [(fc.REPO / e["path"], e["sha256"]) for e in CFG["poses"].values()]
    for path, want in entries:
        if not path.is_file():
            raise fc.StepFailed(f"pinned file missing: {path}")
        if fc.sha256_file(path) != want:
            raise fc.StepFailed(f"pinned file changed: {path}")


def _net(mesh: str, seed: int) -> str:
    """Idea 149's network of one mesh and seed ('all' kind: the one the V2 arm runs)."""
    return str(fc.REPO / CFG["weights"][f"{mesh}_seed{seed}_all"]["path"])


def _setting_args(setting: Dict[str, Any], protocol: str) -> List[str]:
    cfg = R.OnionConfig.from_dict({**setting, "protocol": protocol})
    args = ["--anchors", str(cfg.K), "--search", "bucket" if cfg.search == "bucketed" else "linear",
            "--protocol", "tour" if cfg.protocol == "tour" else "view",
            "--zone-deg", str(cfg.zone_deg), "--shells-per-octave", str(cfg.shells_per_octave)]
    if cfg.layered:
        args += ["--outer-zone-deg", str(cfg.outer_zone_deg), "--outer-refresh", str(cfg.outer_refresh)]
    return args


def _common(mesh: str, rig: List[float], unit: float, poses_csv: str, rows_file: str, out: str, *, frames: int,
            repeats: int, warmup: int) -> List[str]:
    return [str(TOOL), "--mode", "time", "--mesh", _obj(mesh), "--max-group", "64",
            "--rig", ",".join(f"{v:.9g}" for v in rig), "--unit", f"{unit:.9g}", "--poses", poses_csv,
            "--rows", rows_file, "--out", out, "--width", "1024", "--height", "1024", "--hiz-base", "512",
            "--hiz-levels", "4", "--frames", str(frames), "--path-amp", str(CFG["path_amp_deg"]),
            "--warmup", str(warmup), "--repeats", str(repeats), "--order-seed", str(TOUR_SEED),
            "--shells-per-octave", "2", "--slots", "64", "--verify-every", "16", "--verify-mod", "8",
            "--fallback-limit", "64", "--warm-cycles", str(int(CFG["warm_cycles"])), "--audit-stride", "4"]


def _run_time(ctx: Context, exe: str, mesh: str, rows: List[int], poses_csv: str, arms: List[str], args: List[str],
              out_dir: Path, tag: str, *, rig: List[float], unit: float, frames: int, repeats: int, warmup: int) -> Dict[str, Any]:
    """One tool process in time mode. Returns the parsed time CSV (rows per view and arm) and the seconds it took."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rows_file = out_dir / f"{tag}_rows.txt"
    # The first view is timed twice: the first copy primes the process (untimed in effect; _parse_time keeps the last
    # copy of each view and arm). Without it the first view ran 10 to 20 % off (clock ramp; A/A ratio 0.97).
    rows_file.write_text("".join(f"{v}\n" for v in [rows[0]] + list(rows)), encoding="utf-8")
    prefix = out_dir / tag
    tool_cmd = [exe if exe else str(TOOL)] + _common(mesh, rig, unit, poses_csv, str(rows_file), str(prefix),
                                                    frames=frames, repeats=repeats, warmup=warmup)[1:]
    for spec in arms:
        tool_cmd += ["--arm", spec]
    tool_cmd += args
    # Not wrapped: the run queue already times the whole flow in one measured window (--pin-cores 4,5, the hardware
    # record, the load check). Idea 149's flow calls its tool the same way (fc.run, exit codes 0, 3 power, 5 GL).
    t0 = time.perf_counter()
    proc = fc.run(tool_cmd, log=out_dir / f"{tag}.log", ok_codes=(0, 3, 5))
    seconds = time.perf_counter() - t0
    if proc.returncode == 3:
        raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
    if proc.returncode == 5:
        raise Incomplete(f"{mesh}: BLOCKED: the GL context cannot run the compute passes")
    parsed = _parse_time(Path(f"{prefix}_time.csv"))
    if "RTX 3080" not in parsed["renderer"]:
        raise Incomplete(f"{mesh}: renderer is {parsed['renderer']!r}; the GPU must be the RTX 3080")
    return {"rows": parsed["rows"], "renderer": parsed["renderer"], "seconds": seconds, "csv": str(prefix) + "_time.csv"}


def _parse_time(path: Path) -> Dict[str, Any]:
    renderer, header, rows = "", None, {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("# renderer="):
            renderer = line.split("=", 1)[1]
        elif line.startswith("#") or not line.strip():
            continue
        elif header is None:
            header = line.split(",")
        else:
            rec = dict(zip(header, line.split(",")))
            rows[(int(rec["view"]), rec["arm"])] = rec  # the last copy of a view wins: the timed one, after priming
    if header is None:
        raise fc.StepFailed(f"no rows in {path}")
    return {"renderer": renderer, "rows": rows}


def _frame(rec: Dict[str, str]) -> float:
    """One view's whole frame time (ns per frame), 149's rule (visibility_core.frame_cost): the GPU part is the mean of
    the cold and warm passes; the host parts are the tool's per-frame host times; frame = max(GPU, host submit) + host
    decision. Every cost of the method is inside it."""
    gpu = 0.5 * (float(rec["cold_ns"]) + float(rec["warm_ns"]))
    sub, dec = float(rec["host_submit_ns"]), float(rec["host_decide_ns"])
    return max(gpu, sub) + dec


def _holes(rec: Dict[str, str]) -> float:
    vis = float(rec["visible_parts"])
    return (float(rec["holes_cold"]) + float(rec["holes_warm"])) / (2.0 * vis) if vis > 0 else 0.0


def _grid(quick: bool) -> List[Dict[str, Any]]:
    if quick:
        return list(CFG["quick_grid"])
    g = CFG["tuning"]["grid"]
    pts = []
    for p in g["protocols"]:
        for k in g["K"]:
            for z in g["zone_deg"]:
                for s in g["search"]:
                    pts.append({"protocol": p, "K": k, "zone_deg": z, "search": s})
    return pts


def _tuning_meshes(ctx: Context) -> List[str]:
    return list(ctx.p["tune_meshes"])


# ---- stages ----------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    def fn(ctx: Context):
        _check_pins()
        meshes = {m: _mesh(m) for m in ctx.p["meshes"]}
        print(f"  idea 101 read: {len(meshes)} mesh(es), {ctx.p['views']} held-out views each")
        return {"meshes": meshes, "order": list(ctx.p["meshes"])}
    return Stage("source", guarded(fn), "the pins, then idea 101's recorded meshes and held-out rows, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"the tool is not built: {TOOL} (run cpp/build_tool.bat)")
        log = ctx.stage_dir / "self_check.log"
        fc.run([str(TOOL), "--mode", "selfcheck"], log=log)
        # Same as idea 149: this tool's V2 counts equal the pinned reference tool's, and its K=1 onion arm equals V2.
        m = ctx.out["order"][0]
        info = ctx.out["meshes"][m]
        rows = [info["held"][0]]
        poses_csv = str(fc.REPO / CFG["poses"][m]["path"])
        arms = [f"v2={'v2'}:{_net(m, SEEDS[0])}"]
        probe = ctx.stage_dir / "same_as_149"
        ref = _run_time(ctx, str(REF_TOOL), m, rows, poses_csv, arms, [], probe / "ref", f"ref_{m}",
                        rig=info["rig"], unit=info["unit"], frames=int(CFG["frames"]), repeats=1, warmup=0)
        mine = _run_time(ctx, str(TOOL), m, rows, poses_csv, arms + [f"onion=onion:{_net(m, SEEDS[0])}"],
                         ["--anchors", "1", "--search", "linear", "--protocol", "view"], probe / "mine", f"mine_{m}",
                         rig=info["rig"], unit=info["unit"], frames=int(CFG["frames"]), repeats=1, warmup=0)
        pairs = {}
        r = ref["rows"][(rows[0], "v2")]
        for arm_mine in ("v2", "onion"):
            t = mine["rows"][(rows[0], arm_mine)]
            pairs[arm_mine] = {k: (t[k], r[k]) for k in ("net_runs_cold", "net_runs_warm")}
            if (t["net_runs_cold"], t["net_runs_warm"]) != (r["net_runs_cold"], r["net_runs_warm"]):
                raise fc.StepFailed(f"same-as-149 check failed for {arm_mine}: {pairs[arm_mine]}")
        return {"self_check": "ok", "same_as_149": pairs}
    return Stage("tool", guarded(fn), "the tool self-check, then the same-as-149 counts on one held view")


def split_stage() -> Stage:
    def fn(ctx: Context):
        from onion_rule import split_tuning_directions, HeldOutGuard  # the rule module of this idea
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            poses = _poses(m)
            rig = np.asarray(info["rig"], np.float64)
            held_dirs = []
            radii = []
            for r in info["held"]:
                eye = np.asarray(poses[r][1:4], np.float64)
                held_dirs.append((eye - rig) / np.linalg.norm(eye - rig))
                radii.append(poses[r][13])
            tune = split_tuning_directions(np.asarray(held_dirs), TUNE_N, TUNE_SEED, TUNE_SEP)
            radius = float(np.mean(radii))
            guard = HeldOutGuard(info["held"])
            lines = ["# tuning poses (idea 165): directions drawn by onion_rule.split_tuning_directions",
                     "index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,azimuth_deg,elevation_deg,radius"]
            tune_ids = []
            for i, d in enumerate(tune):
                eye = rig + d * radius
                lines.append(f"{i},{eye[0]:.9g},{eye[1]:.9g},{eye[2]:.9g},{rig[0]:.9g},{rig[1]:.9g},{rig[2]:.9g},0,1,0,45,0,0,{radius:.9g}")
                tune_ids.append(i)
                guard.tuning_view(100000 + i)  # the tuning ids live in their own namespace; the guard checks it
            path = ctx.stage_dir / f"{m}_tuning_poses.csv"
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            out[m] = {"tuning_poses": str(path), "tuning_rows": tune_ids, "held_rows": info["held"],
                      "min_separation_deg": TUNE_SEP}
        return {"split": out, "tune_meshes": ctx.p["tune_meshes"]}
    return Stage("split", guarded(fn), "held-out views of idea 149; tuning views drawn apart from them (seed 165)")


def tune_stage() -> Stage:
    def fn(ctx: Context):
        from onion_rule import HeldOutGuard, freeze_settings
        quick = ctx.mode == "quick"
        points = _grid(quick)
        scores: Dict[str, List[Dict[str, Any]]] = {"per_view": [], "tour": []}
        chosen: Dict[str, Dict[str, Any]] = {}
        total_seconds, total_view_rounds = 0.0, 0
        for protocol in ("per_view", "tour"):
            for point in [p for p in points if p["protocol"] == protocol]:
                cfg = R.OnionConfig.from_dict({"K": point["K"], "zone_deg": point["zone_deg"], "search": "bucketed"
                                               if point["search"] in ("bucket", "bucketed") else "linear",
                                               "protocol": protocol})
                frame_all: List[float] = []
                for m in ctx.p["tune_meshes"]:
                    info = ctx.out["meshes"][m]
                    split = ctx.out["split"][m]
                    guard = HeldOutGuard(split["held_rows"])
                    rows = [guard.tuning_view(100000 + i) - 100000 for i in split["tuning_rows"]]
                    if protocol == "tour":
                        rows = R.split_tour_order(rows, TOUR_SEED)
                    res = _run_time(ctx, str(TOOL), m, rows, split["tuning_poses"],
                                    ["onion=onion:" + _net(m, SEEDS[0])], _setting_args(cfg.to_dict(), protocol),
                                    ctx.stage_dir / "tune" / protocol / f"{cfg.K}_{cfg.zone_deg:g}_{cfg.search}",
                                    f"{m}", rig=info["rig"], unit=info["unit"], frames=int(CFG["frames"]),
                                    repeats=int(ctx.p["repeats"]), warmup=int(ctx.p["warmup"]))
                    total_seconds += res["seconds"]
                    total_view_rounds += len(rows) * (int(ctx.p["repeats"]) + int(ctx.p["warmup"]))
                    frame_all += [_frame(res["rows"][(v, "onion")]) for v in rows]
                score = float(np.mean(frame_all))
                scores[protocol].append({"setting": cfg.to_dict(), "mean_frame_ns": score, "views": len(frame_all)})
            best = min(scores[protocol], key=lambda s: s["mean_frame_ns"])
            chosen[protocol] = best["setting"]
        digest = freeze_settings(ctx.stage_dir / "frozen_settings.json", chosen,
                                 {"points": points, "scores": scores, "tune_meshes": ctx.p["tune_meshes"]})
        sec_per_view_round = total_seconds / max(total_view_rounds, 1)
        return {"chosen": chosen, "frozen_sha256": digest, "frozen_file": str(ctx.stage_dir / "frozen_settings.json"),
                "scores": scores,
                "sec_per_view_round": sec_per_view_round, "tune_seconds": total_seconds}
    return Stage("tune", guarded(fn), "one setting per protocol, chosen on the tuning views, frozen before timing")


def estimate_stage() -> Stage:
    def fn(ctx: Context):
        quick = ctx.mode == "quick"
        per = float(ctx.out["sec_per_view_round"])
        views = int(CFG["full_views"])
        rounds = int(CFG["repeats"]["full"]) + int(CFG["warmup"]["full"])
        # processes per (mesh, seed, protocol): baseline, tuned, reported (two-layer); two protocols; 9 meshes; 3 seeds
        procs = 3
        total_s = per * views * rounds * procs * 2 * 9 * len(SEEDS)
        minutes = total_s / 60.0
        est = {"mode": ctx.mode, "per_view_round_seconds": per, "full_minutes_estimate": minutes,
               "limit_minutes": ESTIMATE_LIMIT_MIN, "from": "the completed quick run" if quick else "the quick run"}
        if not quick:
            qdirs = glob.glob(str(fc.output_root(IDEA, "quick") / "*_estimate" / "estimate.json"))
            if not qdirs:
                raise Incomplete("the full run's estimate needs a completed quick run: none found; run the quick run first")
        if not quick and minutes > ESTIMATE_LIMIT_MIN * ESTIMATE_STOP_FACTOR:
            raise Incomplete(f"FULL RUN ESTIMATED {minutes:.0f} MIN, over the {ESTIMATE_LIMIT_MIN:.0f} MIN limit: "
                             "trim the reported arms or wait for the owner")
        if quick:
            print(f"  ESTIMATE FOR THE FULL RUN: about {minutes:.0f} minutes"
                  + ("  (OVER 3 HOURS: the full run would wait for the owner)" if minutes > ESTIMATE_LIMIT_MIN else ""))
        (ctx.stage_dir / "estimate.json").write_text(json.dumps(est, indent=1, sort_keys=True), encoding="utf-8")
        return {"estimate": est}
    return Stage("estimate", guarded(fn), "full-run minutes scaled from the quick run; over 3 hours stops loudly")


def timing_stage() -> Stage:
    def fn(ctx: Context):
        from onion_rule import verify_frozen
        digest = verify_frozen(ctx.out["frozen_file"])
        if digest != ctx.out["frozen_sha256"]:
            raise fc.StepFailed("the frozen settings changed before timing")
        chosen = ctx.out["chosen"]
        quick = ctx.mode == "quick"
        seeds = list(ctx.p["seeds"])
        views_n = int(ctx.p["views"])
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            rows_all = info["held"][:views_n]
            for seed in seeds:
                for protocol in ("per_view", "tour"):
                    rows = rows_all if protocol == "per_view" else R.split_tour_order(rows_all, TOUR_SEED)
                    base_arms = ["whole=whole", f"base=onion:{_net(m, seed)}", f"base_b=onion:{_net(m, seed)}"]
                    base_args = _setting_args({"K": 1, "zone_deg": 2.0, "search": "linear"}, protocol)
                    d = ctx.stage_dir / m / f"s{seed}" / protocol
                    base = _run_time(ctx, str(TOOL), m, rows, str(fc.REPO / CFG["poses"][m]["path"]),
                                     base_arms, base_args, d / "base", "base", rig=info["rig"], unit=info["unit"],
                                     frames=int(CFG["frames"]), repeats=int(ctx.p["repeats"]), warmup=int(ctx.p["warmup"]))
                    tuned = _run_time(ctx, str(TOOL), m, rows, str(fc.REPO / CFG["poses"][m]["path"]),
                                      ["whole=whole", f"tuned=onion:{_net(m, seed)}"],
                                      _setting_args(chosen[protocol], protocol), d / "tuned", "tuned", rig=info["rig"],
                                      unit=info["unit"], frames=int(CFG["frames"]), repeats=int(ctx.p["repeats"]),
                                      warmup=int(ctx.p["warmup"]))
                    reported = {}
                    if not quick:
                        two = CFG["reported_arms"]["two_layer"]
                        rep = _run_time(ctx, str(TOOL), m, rows, str(fc.REPO / CFG["poses"][m]["path"]),
                                        [f"two_layer=onion:{_net(m, seed)}"], _setting_args(two, protocol),
                                        d / "two_layer", "two_layer", rig=info["rig"], unit=info["unit"],
                                        frames=int(CFG["frames"]), repeats=int(ctx.p["repeats"]), warmup=int(ctx.p["warmup"]))
                        reported = {"csv": rep["csv"]}
                    out[f"{m}|{seed}|{protocol}"] = {"rows": rows, "base": base["csv"], "tuned": tuned["csv"],
                                                    "reported": reported}
        return {"timing": out}
    return Stage("timing", guarded(fn), "held-out views: the V2 setting (with its A/A twin), the tuned onion, the whole mesh")


def score_stage() -> Stage:
    def fn(ctx: Context):
        tiers: Dict[str, List[str]] = {}
        for m in ctx.out["order"]:
            tiers.setdefault(ctx.out["meshes"][m]["tier"], []).append(m)
        units: Dict[str, Any] = {}
        for tier, meshes in sorted(tiers.items()):
            res: Dict[str, Any] = {"meshes": meshes}
            for protocol in ("per_view", "tour"):
                onion, base, base_b, whole, holes = [], [], [], [], []
                for seed in ctx.p["seeds"]:
                    o_s, b_s, bb_s, w_s = [], [], [], []
                    for m in meshes:
                        t = ctx.out["timing"][f"{m}|{seed}|{protocol}"]
                        b = _parse_time(Path(t["base"]))["rows"]
                        tu = _parse_time(Path(t["tuned"]))["rows"]
                        views = t["rows"]
                        o_s.append([_frame(tu[(v, "tuned")]) for v in views])
                        b_s.append([_frame(b[(v, "base")]) for v in views])
                        bb_s.append([_frame(b[(v, "base_b")]) for v in views])
                        w_s.append([_frame(b[(v, "whole")]) for v in views])
                        holes += [_holes(tu[(v, "tuned")]) for v in views]
                    onion.append(o_s); base.append(b_s); base_b.append(bb_s); whole.append(w_s)
                o, b, bb, w = (np.asarray(x, np.float64) for x in (onion, base, base_b, whole))
                vs_base = G.gate_tier(o, b)
                vs_whole = G.gate_tier(o, w)
                aa = G.aa_check(b, bb)
                res[protocol] = {
                    "vs_base": {"median": vs_base["median"], "ci_upper": vs_base["ci"]["hi"]},
                    "vs_whole": {"median": vs_whole["median"], "ci_upper": vs_whole["ci"]["hi"]},
                    "aa": aa, "holes_share_mean": float(np.mean(holes)) if holes else 0.0,
                    "per_mesh_vs_base": vs_base["per_mesh"], "views": int(o.shape[2]),
                }
            units[tier] = res
        return {"units": units}
    return Stage("score", guarded(fn), "per tier: worst of 3 seeds, medians, bootstrap, A/A control, holes")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        units = ctx.out["units"]
        lines = ["# gate summary (idea 165)", "", f"mode: {ctx.mode}", "", "| tier | protocol | vs V2 median | vs V2 CI upper | "
                 "vs whole median | vs whole CI upper | A/A ratio | A/A half-width | holes (reported) |",
                 "|---|---|---|---|---|---|---|---|---|"]
        rows = []
        aa_bad = []
        for tier, u in sorted(units.items()):
            for protocol in ("per_view", "tour"):
                r = u[protocol]
                lines.append(f"| {tier} | {protocol} | {r['vs_base']['median']:.4f} | {r['vs_base']['ci_upper']:.4f} | "
                             f"{r['vs_whole']['median']:.4f} | {r['vs_whole']['ci_upper']:.4f} | {r['aa']['ratio']:.5f} | "
                             f"{r['aa']['half_width']:.5f} | {100.0 * r['holes_share_mean']:.3f} % |")
            if not u["per_view"]["aa"]["ok"]:
                aa_bad.append(tier)
            rows.append({"unit": tier, "median_ratio_vs_v2": u["per_view"]["vs_base"]["median"],
                         "ci_upper_vs_v2": u["per_view"]["vs_base"]["ci_upper"],
                         "median_ratio_vs_whole": u["per_view"]["vs_whole"]["median"],
                         "ci_upper_vs_whole": u["per_view"]["vs_whole"]["ci_upper"]})
        (ctx.stage_dir / "gate_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        if ctx.mode == "quick":
            raise Incomplete("quick run: no decision (smoke test of the wiring; one mesh)")
        if aa_bad:
            raise Incomplete(f"A/A control failed in {aa_bad}: INCOMPLETE, not a verdict on the onion")
        result = GATE_SPEC.evaluate(rows, expected=3)
        return Context.decide_gate(result, report=str(ctx.stage_dir / "gate_summary.md"))
    return Stage("summary", guarded(fn), "gate_summary.md; the decision by GATE_SPEC per tier; quick never decides")


STAGES = [source_stage(), tool_stage(), split_stage(), tune_stage(), estimate_stage(), timing_stage(), score_stage(),
          summary_stage()]

PARAMS = Params(
    common=dict(config=CFG, pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                                           for rel in [CFG["tool"], CFG["reference_tool"]]}),
    full=dict(meshes=list(CFG["meshes"]), tune_meshes=[m for m in CFG["meshes"] if m.endswith("_1")], views=int(CFG["full_views"]),
              seeds=SEEDS, repeats=int(CFG["repeats"]["full"]), warmup=int(CFG["warmup"]["full"])),
    quick=dict(meshes=[CFG["quick_mesh"]], tune_meshes=[CFG["quick_mesh"]], views=int(CFG["quick_views"]),
               seeds=list(CFG["quick_seeds"] if "quick_seeds" in CFG else [1337]),
               repeats=int(CFG["repeats"]["quick"]), warmup=int(CFG["warmup"]["quick"])),
)

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)


def main() -> None:
    PIPE.main()


if __name__ == "__main__":
    main()
