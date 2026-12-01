"""Ideas 233, 234 and 235 -- ceiling runs of three splat knobs on top of winner 232's rule (CPU renderer, one thread).

Plan: .ignore/implementation/plan_233_235_splat_knobs.md (decision 407). One flow for the three ideas: each idea folder
has its own configs/knobs.json and a thin run_flow.py that calls main() here. The flow reads winner 232's stored outputs
(views, policy, quality rows, timing rows), calls the tool nosp_x233_splat_knobs, and writes only under
playground/_output/<idea folder>/.

Per view the best setting of the idea's knob that keeps the frame at the floor is found from a truth pass on that same
view (an oracle; no cache, no model). The result is a ceiling, never a method, and is never graduated.
"""
from __future__ import annotations

import csv
import json
import math
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

_scripts = Path(__file__).resolve().parent
_playground = _scripts.parents[1]
for _p in (_playground / "_shared", _scripts, _playground / "220_opacity_stop_real_scenes" / "scripts",
           _playground / "219_constant_splat_cutoff_real_scenes" / "scripts", _playground.parent / "tools" / "runq"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import stop_core as STOP  # noqa: E402
import scene_core as SC  # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
import power_guard  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402
import knob_core as KC  # noqa: E402

KNOBS = ("prefix", "region_stop", "region_cap")
PART_KEYS = ("decide_ns", "frustum_ns", "emit_ns", "sort_ns", "blend_ns")
CFG: Dict[str, Any] = {}
_STAGE: Dict[str, float] = {"deadline": float("inf")}


def _c(key: str) -> Any:
    return CFG[key]


def limit(stage: str) -> float:
    """The time limit of a stage, from the config."""
    return float(CFG["stages"][stage]["timeout_seconds"])


def with_timeout(name: str, body: Callable[[], Dict[str, Any]], timeout_s: float) -> Dict[str, Any]:
    """Run a stage body in a thread and stop waiting after its limit."""
    box: Dict[str, Any] = {}

    def target() -> None:
        try:
            box["out"] = body()
        except BaseException as exc:
            box["exc"] = exc

    worker = threading.Thread(target=target, name=f"stage-{name}", daemon=True)
    worker.start()
    worker.join(float(timeout_s))
    if worker.is_alive():
        raise fc.StepFailed(f"stage {name} passed its {timeout_s:.0f} s timeout")
    if "exc" in box:
        raise box["exc"]
    return box.get("out", {})


def _stage(name: str, body: Callable[[Context], Dict[str, Any]], doc: str) -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        t0 = time.time()
        _STAGE["deadline"] = t0 + limit(name)
        out = with_timeout(name, lambda: body(ctx), limit(name))
        out[f"elapsed_{name}_s"] = round(time.time() - t0, 2)
        return out
    return Stage(name, fn, doc)


def _scenes(mode: str) -> List[Dict[str, Any]]:
    return [CFG["quick_scene"]] if mode == "quick" else list(CFG["scenes"])


def _scene_or_none(mode: str, slot: int) -> Optional[Dict[str, Any]]:
    scs = _scenes(mode)
    return scs[slot] if slot < len(scs) else None


def _tool() -> Path:
    return fc.REPO / CFG["tool"]


def _power(mode: str) -> Dict[str, Any]:
    g = power_guard.check(mode)
    return {"ok": bool(g["ok"]) and not g.get("override"), "override": bool(g.get("override")),
            "message": str(g.get("message", "")), "plan": str(g.get("plan", ""))}


def _vec(xs: Any) -> str:
    return ",".join(f"{float(x):.9g}" for x in xs)


def _scene_args(ctx: Context, sc: Dict[str, Any]) -> List[str]:
    """The tool arguments that name one scene, its camera, the cells and the region grid."""
    return [str(_tool()), "--scene", str(fc.REPO / sc["file"]), "--res", str(int(ctx.p["res"])),
            "--look-at", _vec(sc["look_at"]), "--up", _vec(sc["up"]), "--demo-pos", _vec(sc["position"]),
            "--rot-order", "wxyz", "--colour", "display", "--max-keys", str(int(CFG["max_tile_keys"])),
            "--cells-depth", str(int(ctx.p["cells_depth"])), "--cell-order", str(CFG["cell_order"]),
            "--region-tiles", str(int(CFG["region_tiles"]))]


def _arm_pairs(const_level: float) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    for a in CFG["arms"]:
        spec = a["spec"]
        if spec == "const":
            spec = f"stop:{float(const_level):.9g}"
        out.append((a["name"], spec))
    return out


def _arm_args(pairs: Sequence[Tuple[str, str]]) -> List[str]:
    args: List[str] = []
    for name, spec in pairs:
        args += ["--arm", f"{name}={spec}"]
    return args


def _run_tool(args: List[str], log: Path) -> None:
    """Run the tool once with its output in log. A non-zero exit code or a timeout fails the stage."""
    tool = _tool()
    if not tool.is_file():
        raise Incomplete(f"{CFG['tool']} is not built (playground/233_splat_cell_prefix_lod/cpp/build_tool.bat)")
    fc._record_binary(str(tool))
    log.parent.mkdir(parents=True, exist_ok=True)
    timeout_s = max(5.0, _STAGE["deadline"] - time.time() - 5.0)
    with log.open("w", encoding="utf-8", errors="replace") as fh:
        try:
            proc = subprocess.run([str(a) for a in args], cwd=str(fc.REPO), stdout=fh, stderr=subprocess.STDOUT,
                                  timeout=timeout_s)
        except subprocess.TimeoutExpired as exc:
            raise fc.StepFailed(f"timeout: {tool.name} passed its {timeout_s:.0f} s limit (see {log.name})") from exc
    if proc.returncode != 0:
        raise fc.StepFailed(f"{tool.name} exit {proc.returncode}; see {log}")


def _read_rows(path: Path) -> List[Dict[str, str]]:
    with Path(path).open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _slot_out(ctx: Context, prefix: str, name: str) -> Dict[str, Any]:
    for i in range(len(CFG["scenes"])):
        rec = ctx.out.get(f"{prefix}_slot_{i}")
        if rec and rec.get("scene") == name:
            return rec
    raise fc.StepFailed(f"{name}: no {prefix} stage output for it")


def _load_f32(path: Path, res: int) -> np.ndarray:
    data = np.fromfile(path, dtype=np.float32)
    if data.size != res * res * 3:
        raise fc.StepFailed(f"{Path(path).name} holds {data.size} values, expected {res * res * 3}")
    return data.reshape(res, res, 3)


def _save_png(path: Path, image: np.ndarray) -> None:
    arr = np.clip(np.asarray(image, dtype=np.float32), 0.0, 1.0)
    raw = (arr * 255.0 + 0.5).astype(np.uint8).tobytes()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(SC.png_bytes_raw(raw, int(arr.shape[1]), int(arr.shape[0])))


def _three_panels(full: np.ndarray, arm: np.ndarray) -> np.ndarray:
    """Full sort, arm, and the difference x 4."""
    res = int(full.shape[0])
    diff = np.clip(np.abs(arm - full) * 4.0, 0.0, 1.0)
    gap = np.full((res, 4, 3), 0.35, dtype=np.float32)
    return np.concatenate([full, gap, arm, gap, diff], axis=1)


def _one(root: Path, pattern: str) -> Path:
    hits = sorted(root.glob(pattern))
    if len(hits) != 1:
        raise Incomplete(f"winner 232's outputs: {len(hits)} files match {pattern} under {root} (expected 1)")
    return hits[0]


def _policy_rec(stages: Dict[str, Any], scene: str) -> Dict[str, Any]:
    for stage_name, stage in stages.items():
        if not str(stage_name).startswith("policy_") or not isinstance(stage, dict):
            continue
        for key, rec in (stage.get("outputs") or {}).items():
            if str(key).startswith("policy_slot_") and isinstance(rec, dict) and rec.get("scene") == scene:
                return rec
    raise Incomplete(f"winner 232's state.json has no policy record for {scene}")


def region_pixels(res: int, region_tiles: int) -> np.ndarray:
    """Pixels of every region of the grid (plan section 2), in region order."""
    tiles = (res + 15) // 16
    regions_side = (tiles + region_tiles - 1) // region_tiles
    counts = np.zeros(regions_side * regions_side, dtype=np.float64)
    for ty in range(tiles):
        for tx in range(tiles):
            w = min(res, (tx + 1) * 16) - tx * 16
            h = min(res, (ty + 1) * 16) - ty * 16
            counts[(ty // region_tiles) * regions_side + tx // region_tiles] += w * h
    return counts


# -- source -----------------------------------------------------------------------------------------------------------

def body_source(ctx: Context) -> Dict[str, Any]:
    """Pins of the tool and the scene files; winner 232's outputs found and pinned; the power plan."""
    mode = ctx.mode
    scs = _scenes(mode)
    if CFG["knob"] not in KNOBS:
        raise fc.StepFailed(f"unknown knob {CFG['knob']}")
    names = [a["name"] for a in CFG["arms"]]
    for key in ("full_arm", "const_arm", "const_twin_arm", "parent_arm", "uniform_arm", "idea_arm"):
        if CFG[key] not in names:
            raise fc.StepFailed(f"{key} {CFG[key]} is not an arm")
    parent_root = fc.REPO / CFG["parent_output"][mode]
    state_path = parent_root / "state.json"
    if not state_path.is_file():
        raise Incomplete(f"winner 232's state.json is missing ({state_path})")
    stages = json.loads(state_path.read_text(encoding="utf-8"))
    stages = stages.get("stages", stages)

    parent: Dict[str, Dict[str, Any]] = {}
    for sc in scs:
        name = sc["name"]
        pol = _policy_rec(stages, name)
        parent[name] = {
            "policy": str(_one(parent_root, f"*_policy_*/{name}/policy.bin")),
            "policy_sha256": str(pol["policy_sha256"]),
            "const_level": float(pol["const_level"]), "const_rung": int(pol["const_rung"]),
            "quality_csv": str(_one(parent_root, f"*_quality_*/{name}/quality.csv")),
            "judged_csv": str(_one(parent_root, f"*_views/{name}/judged.csv")),
            "timed_csv": str(_one(parent_root, f"*_views/{name}/timed.csv")),
            "timing_csv": str(_one(parent_root, f"*_time_*/timing_{name}.csv")),
        }
        if fc.sha256_file(Path(parent[name]["policy"])) != parent[name]["policy_sha256"]:
            raise Incomplete(f"INCOMPLETE: {name}: winner 232's policy.bin differs from its recorded sha256")

    targets: Dict[str, Path] = {"tool": _tool()}
    pins: Dict[str, str] = {"tool": str(CFG["tool_sha256"])}
    for sc in scs:
        targets[f"scene {sc['name']}"] = fc.REPO / sc["file"]
        pins[f"scene {sc['name']}"] = sc["sha256"]
    if mode != "quick":
        for sc in scs:
            for key, sha in CFG["parent_output_pins"].get(sc["name"], {}).items():
                targets[f"232 {sc['name']} {key}"] = Path(parent[sc["name"]][key])
                pins[f"232 {sc['name']} {key}"] = sha
            rec = CFG["parent_record"].get(sc["name"])
            if not rec or abs(parent[sc["name"]]["const_level"] - float(rec["const_level"])) > 1e-12:
                raise Incomplete(f"INCOMPLETE: {sc['name']}: winner 232's constant differs from the recorded one")
    bad: List[str] = []
    for key, path in targets.items():
        want = str(pins.get(key, "")).strip()
        if not want:
            if mode != "quick":
                bad.append(f"{key} is not pinned")
        elif not path.is_file():
            bad.append(f"{key} is missing ({path.name})")
        elif fc.sha256_file(path) != want:
            bad.append(f"{key} differs from its pin")
    if bad:
        raise Incomplete("INCOMPLETE: pins: " + "; ".join(bad))
    power = _power(mode)
    print(f"  source: {len(scs)} scene(s); winner 232's outputs found; power plan {power['plan']}", flush=True)
    return {"tool": str(_tool()), "pins_match": True, "power_source": power, "parent": parent}


# -- truth ------------------------------------------------------------------------------------------------------------

def _ladder_arg(values: Sequence[float]) -> str:
    return ",".join(f"{float(v):.9g}" for v in values)


def body_truth_slot(ctx: Context, slot: int) -> Dict[str, Any]:
    """Per scene: the knob truth file on winner 232's judged views."""
    sc = _scene_or_none(ctx.mode, slot)
    if sc is None:
        return {f"truth_slot_{slot}": None}
    name = sc["name"]
    par = ctx.out["parent"][name]
    work = ctx.stage_dir / name
    work.mkdir(parents=True, exist_ok=True)
    truth = work / "knob_truth.bin"
    args = _scene_args(ctx, sc) + ["--views", par["judged_csv"], "--ladder", _ladder_arg(CFG["ladder"]),
                                   "--knob-truth-out", str(truth)]
    if CFG["knob"] == "region_cap":
        args += ["--cap-ladder", _ladder_arg(CFG["cap_ladder"])]
    if CFG["knob"] == "prefix":
        args += ["--prefix-ladder", _ladder_arg(CFG["prefix_ladder"])]
    _run_tool(args, work / "truth.log")
    tr = KC.read_truth(truth)
    judged = [int(r["view_id"]) for r in _read_rows(Path(par["judged_csv"]))]
    if [int(v) for v in tr["view_ids"]] != judged:
        raise fc.StepFailed(f"{name}: the truth file's views differ from winner 232's judged views")
    # the tool keeps the ladder as 32-bit floats, so the values are compared with a tolerance
    if tr["width"] != int(ctx.p["res"]) or len(tr["ladder"]) != len(CFG["ladder"]) or any(
            abs(float(a) - float(b)) > 1e-6 for a, b in zip(tr["ladder"], CFG["ladder"])):
        raise fc.StepFailed(f"{name}: the truth file's size or ladder differs from the config")
    print(f"  truth: {name}: {len(judged)} views, {tr['regions']} regions, {len(tr['ladder'])} stop rungs, "
          f"{len(tr['cap_ladder'])} cap rungs, {len(tr['prefix_ladder'])} prefix rungs", flush=True)
    return {f"truth_slot_{slot}": {"scene": name, "truth": str(truth), "truth_sha256": fc.sha256_file(truth),
                                   "views": len(judged), "regions": int(tr["regions"])}}


# -- oracle -----------------------------------------------------------------------------------------------------------

def _weights(par: Dict[str, Any], tr: Dict[str, Any], const_rung: int, warm: int) -> Dict[str, float]:
    """Cost of a tile key and of a walked splat in blend iterations, from winner 232's timing rows of const_best."""
    rows = [r for r in _read_rows(Path(par["timing_csv"])) if r["arm"] == CFG["const_arm"] and int(r["repeat"]) >= warm]
    index = {int(v): i for i, v in enumerate(tr["view_ids"])}
    last_p, last_c = tr["se"].shape[1] - 1, tr["se"].shape[4] - 1
    per_iter: List[float] = []
    per_key: List[float] = []
    per_walk: List[float] = []
    for r in rows:
        v = index.get(int(r["view_id"]))
        if v is None:
            continue
        iters = float(tr["iters"][v, last_p, :, const_rung, last_c].sum())
        if iters > 0 and float(r["tile_keys"]) > 0 and float(r["splats_walked"]) > 0:
            per_iter.append(float(r["blend_ns"]) / iters)
            per_key.append((float(r["emit_ns"]) + float(r["sort_ns"])) / float(r["tile_keys"]))
            per_walk.append(float(r["frustum_ns"]) / float(r["splats_walked"]))
    if not per_iter:
        raise fc.StepFailed("no timing row of winner 232 matches a truth view (weights of the prefix knob)")
    a = SC.median(per_iter)
    return {"ns_per_iter": a, "w_key": SC.median(per_key) / a, "w_walk": SC.median(per_walk) / a,
            "rows": float(len(per_iter))}


def body_oracle_slot(ctx: Context, slot: int) -> Dict[str, Any]:
    """Per scene: the best setting per view from the truth file; the knob files of the arms."""
    sc = _scene_or_none(ctx.mode, slot)
    if sc is None:
        return {f"oracle_slot_{slot}": None}
    name = sc["name"]
    par = ctx.out["parent"][name]
    t_rec = _slot_out(ctx, "truth", name)
    if fc.sha256_file(Path(t_rec["truth"])) != t_rec["truth_sha256"]:
        raise fc.StepFailed(f"{name}: the truth file changed since the truth stage")
    tr = KC.read_truth(Path(t_rec["truth"]))
    work = ctx.stage_dir / name
    work.mkdir(parents=True, exist_ok=True)
    knob = CFG["knob"]
    w, h = int(tr["width"]), int(tr["height"])
    ladder = [float(v) for v in tr["ladder"]]
    caps = [float(v) for v in tr["cap_ladder"]]
    prefixes = [float(v) for v in tr["prefix_ladder"]]
    se, it = tr["se"], tr["iters"]
    V, P, R, T, C = se.shape
    budget = KC.budget_se(float(CFG["quality"]["level_db"]) + float(CFG["quality"]["oracle_slack_db"]), w, h)
    pix = region_pixels(w, int(tr["region_tiles"]))
    weights = _weights(par, tr, int(par["const_rung"]), int(CFG["timing"]["warm_repeats"])) if knob == "prefix" else {}

    rows_uniform: List[Tuple[int, float, np.ndarray, np.ndarray]] = []
    rows_idea: List[Tuple[int, float, np.ndarray, np.ndarray]] = []
    rows_extra: List[Tuple[int, float, np.ndarray, np.ndarray]] = []
    per_view: List[Dict[str, Any]] = []
    ones = np.ones(R, dtype=np.float32)
    for v in range(V):
        vid = int(tr["view_ids"][v])
        se_rt, it_rt = se[v, P - 1, :, :, C - 1], it[v, P - 1, :, :, C - 1]
        tu = KC.pick_uniform(se_rt, it_rt, budget)
        fits = tu >= 0
        tu = max(tu, 0)
        cost_u = float(it_rt[:, tu].sum())
        rows_uniform.append((vid, 1.0, np.full(R, ladder[tu], dtype=np.float32), ones))
        rec: Dict[str, Any] = {"view_id": vid, "uniform_rung": int(tu), "uniform_cost": cost_u, "fits": bool(fits),
                               "full_cost": float(it_rt[:, 0].sum())}
        if knob == "region_stop":
            pk = KC.pick_region_stop(se_rt, it_rt, budget)
            rungs = np.asarray(pk["rungs"], dtype=np.int64)
            rows_idea.append((vid, 1.0, np.asarray([ladder[int(t)] for t in rungs], dtype=np.float32), ones))
            se_r = se_rt[np.arange(R), rungs]
            rec.update({"rungs": [int(t) for t in rungs], "cost": float(pk["cost"])})
        elif knob == "region_cap":
            pk = KC.pick_region_cap(se[v, P - 1], it[v, P - 1], budget)
            t = int(pk["rung"])
            cc = np.asarray(pk["caps"], dtype=np.int64)
            rows_idea.append((vid, 1.0, np.full(R, ladder[t], dtype=np.float32),
                              np.asarray([caps[int(c)] for c in cc], dtype=np.float32)))
            se_r = se[v, P - 1, np.arange(R), t, cc]
            rec.update({"rung": t, "caps": [int(c) for c in cc], "cost": float(pk["cost"])})
            pj = KC.pick_region_stop_cap(se[v, P - 1], it[v, P - 1], budget)
            tj = np.asarray(pj["rungs"], dtype=np.int64)
            cj = np.asarray(pj["caps"], dtype=np.int64)
            rows_extra.append((vid, 1.0, np.asarray([ladder[int(x)] for x in tj], dtype=np.float32),
                               np.asarray([caps[int(x)] for x in cj], dtype=np.float32)))
            rec.update({"joint_rungs": [int(x) for x in tj], "joint_caps": [int(x) for x in cj],
                        "joint_cost": float(pj["cost"])})
        else:
            pk = KC.pick_prefix(se[v], it[v], tr["keys"][v].astype(np.float64), tr["walked"][v].astype(np.float64),
                                budget, float(weights["w_key"]), float(weights["w_walk"]))
            p, t = int(pk["prefix"]), int(pk["rung"])
            rows_idea.append((vid, float(prefixes[p]), np.full(R, ladder[t], dtype=np.float32), ones))
            se_r = se[v, p, :, t, C - 1]
            extra = float(weights["w_key"]) * float(tr["keys"][v, P - 1]) + float(weights["w_walk"]) * float(tr["walked"][v, P - 1])
            rec.update({"prefix": p, "rung": t, "cost": float(pk["cost"]), "uniform_cost": cost_u + extra})
        with np.errstate(divide="ignore"):
            region_db = np.where(se_r > 0, 10.0 * np.log10(3.0 * pix / np.maximum(se_r, 1e-300)), 100.0)
        rec.update({"predicted_db": KC.psnr_of_se(float(se_r.sum()), w, h), "worst_region_db": float(region_db.min())})
        per_view.append(rec)

    files = {"uniform": work / "knobs_uniform.bin", "idea": work / "knobs_idea.bin"}
    KC.write_knobs(files["uniform"], int(tr["region_tiles"]), R, rows_uniform)
    KC.write_knobs(files["idea"], int(tr["region_tiles"]), R, rows_idea)
    if rows_extra:
        files["extra"] = work / "knobs_extra.bin"
        KC.write_knobs(files["extra"], int(tr["region_tiles"]), R, rows_extra)
    stats = work / "oracle.json"
    stats.write_text(json.dumps({"scene": name, "knob": knob, "budget_se": budget, "weights": weights,
                                 "ladder": ladder, "cap_ladder": caps, "prefix_ladder": prefixes,
                                 "views": per_view}, indent=1), encoding="utf-8")
    ratio = [r["cost"] / r["uniform_cost"] for r in per_view if r["uniform_cost"] > 0]
    unfit = sum(1 for r in per_view if not r["fits"])
    print(f"  oracle: {name}: predicted cost of the idea's arm against the uniform oracle, median "
          f"{SC.median(ratio):.4f} over {len(ratio)} views; {unfit} views where no setting fits the floor", flush=True)
    return {f"oracle_slot_{slot}": {"scene": name, "stats": str(stats), "unfit_views": unfit,
                                    "predicted_ratio_median": SC.median(ratio),
                                    "knobs": {k: str(p) for k, p in files.items()},
                                    "knobs_sha256": {k: fc.sha256_file(p) for k, p in files.items()}}}


# -- quality ----------------------------------------------------------------------------------------------------------

def _knob_args(ctx: Context, name: str) -> List[str]:
    orc = _slot_out(ctx, "oracle", name)
    args: List[str] = []
    for key in ("uniform", "idea", "extra"):
        if key in orc["knobs"]:
            if fc.sha256_file(Path(orc["knobs"][key])) != orc["knobs_sha256"][key]:
                raise fc.StepFailed(f"{name}: knob file {key} changed since the oracle stage")
            args += ["--knobs", orc["knobs"][key]]
    return args


def _knob_arms() -> List[str]:
    return [a["name"] for a in CFG["arms"] if str(a["spec"]).startswith("knobs:")]


def body_quality_slot(ctx: Context, slot: int) -> Dict[str, Any]:
    """Per scene: every arm on the judged views (untimed), the replay check against winner 232, pictures."""
    sc = _scene_or_none(ctx.mode, slot)
    if sc is None:
        return {f"quality_slot_{slot}": None}
    name = sc["name"]
    par = ctx.out["parent"][name]
    work = ctx.stage_dir / name
    work.mkdir(parents=True, exist_ok=True)
    res = int(ctx.p["res"])
    level = float(CFG["quality"]["level_db"])
    tol = float(CFG["quality"]["replay_tolerance_db"])
    pairs = _arm_pairs(float(par["const_level"]))
    base = _scene_args(ctx, sc) + ["--views", par["judged_csv"], "--policy", par["policy"]] + _knob_args(ctx, name) \
        + _arm_args(pairs)
    qcsv = work / "quality.csv"
    _run_tool(base + ["--quality-out", str(qcsv), "--bad-level", f"{float(CFG['quality']['bad_level']):.9g}"],
              work / "quality.log")
    rows = _read_rows(qcsv)
    judged = [int(r["view_id"]) for r in _read_rows(Path(par["judged_csv"]))]
    full, const, twin, parent_arm, idea = (CFG["full_arm"], CFG["const_arm"], CFG["const_twin_arm"], CFG["parent_arm"],
                                           CFG["idea_arm"])
    problems: List[str] = []
    if len(rows) != len(judged) * len(pairs):
        problems.append(f"{len(rows)} rows, expected {len(judged) * len(pairs)}")
    if any(str(r.get("ok", "")).strip() != "1" for r in rows):
        problems.append("a row has ok != 1")
    psn: Dict[Tuple[int, str], float] = {(int(r["view_id"]), r["arm"]): float(r["psnr_vs_full"]) for r in rows}

    # replay: this tool's const_best and frustum_level against winner 232's recorded rows of the same views
    old = {(int(r["view_id"]), r["arm"]): r for r in _read_rows(Path(par["quality_csv"]))}
    new = {(int(r["view_id"]), r["arm"]): r for r in rows}
    replay: List[str] = []
    parent_names = {const: "const_best", parent_arm: "frustum_level"}
    for vid in judged:
        for arm, old_arm in parent_names.items():
            a, b = new.get((vid, arm)), old.get((vid, old_arm))
            if a is None or b is None:
                replay.append(f"view {vid} arm {arm}: row missing")
            elif abs(float(a["psnr_vs_full"]) - float(b["psnr_vs_full"])) > tol:
                replay.append(f"view {vid} arm {arm}: {a['psnr_vs_full']} dB against {b['psnr_vs_full']} dB")
            elif arm == parent_arm and (int(float(a["hit"])) != int(float(b["hit"]))
                                        or int(float(a["rung"])) != int(float(b["rung"]))):
                replay.append(f"view {vid} arm {arm}: hit or rung differs")
    twins = [vid for vid in judged if abs(psn.get((vid, const), 0.0) - psn.get((vid, twin), -1.0)) > 1e-9]
    under: Dict[str, List[int]] = {arm: sorted(v for v in judged if not (psn.get((v, arm), -1.0) >= level))
                                   for arm in _knob_arms()}

    by = sorted(judged, key=lambda v: psn.get((v, idea), 0.0))
    ids = sorted({by[0], by[len(by) // 2]})
    dumps = work / "dumps"
    dumps.mkdir(parents=True, exist_ok=True)
    _run_tool(base + ["--dump-views", ",".join(str(i) for i in ids), "--dump-dir", str(dumps)], work / "dump.log")
    shots: List[str] = []
    review: List[np.ndarray] = []
    for label, vid in (("worst", by[0]), ("median", by[len(by) // 2])):
        panels = _three_panels(_load_f32(dumps / f"view{vid}_{full}.f32", res),
                               _load_f32(dumps / f"view{vid}_{idea}.f32", res))
        path = work / "screenshots" / f"{name}_{idea}_{label}_view{vid}_full_arm_difference.png"
        _save_png(path, panels)
        shots.append(str(path))
        review.append(panels)
    review_file = ctx.stage_dir / f"review_{name}.png"
    _save_png(review_file, np.concatenate(review, axis=0))
    print(f"  quality: {name}: {len(rows)} rows; replay problems {len(replay)}; views under {level:g} dB per knobs arm "
          f"{ {k: len(v) for k, v in under.items()} }", flush=True)
    return {f"quality_slot_{slot}": {"scene": name, "quality_csv": str(qcsv), "rows": len(rows),
                                     "render_problems": problems, "replay_problems": replay[:20],
                                     "replay_equal": not replay, "twin_differs": twins, "under": under,
                                     "screenshots": shots, "review_sheet": str(review_file),
                                     "picture_ids": {"worst": by[0], "median": by[len(by) // 2]}}}


# -- time -------------------------------------------------------------------------------------------------------------

def body_time_slot(ctx: Context, slot: int) -> Dict[str, Any]:
    """Per scene: every arm on winner 232's timed views, shuffled arm order, Turbo before and after."""
    sc = _scene_or_none(ctx.mode, slot)
    if sc is None:
        return {f"time_slot_{slot}": None}
    name = sc["name"]
    before = _power(ctx.mode)
    if not before["ok"]:
        raise Incomplete("BLOCKED: power plan: " + before["message"] + " (a timed stage needs Turbo)")
    par = ctx.out["parent"][name]
    q = _slot_out(ctx, "quality", name)
    work = ctx.stage_dir
    pairs = _arm_pairs(float(par["const_level"]))
    timing = work / f"timing_{name}.csv"
    repeats = int(ctx.p["repeats"])
    order_seed = int(CFG["timing"]["order_seed"]) + slot
    _run_tool(_scene_args(ctx, sc) + ["--views", par["timed_csv"], "--policy", par["policy"]] + _knob_args(ctx, name)
              + _arm_args(pairs) + ["--timing-out", str(timing), "--repeats", str(repeats),
                                    "--order-seed", str(order_seed)], work / f"time_{name}.log")
    rows = _read_rows(timing)
    timed_ids = {int(r["view_id"]) for r in _read_rows(Path(par["timed_csv"]))}
    n_expected = len(timed_ids) * repeats * len(pairs)
    if len(rows) != n_expected:
        raise fc.StepFailed(f"{name}: {len(rows)} timed frames, expected {n_expected}")
    qrows = [r for r in _read_rows(Path(q["quality_csv"])) if int(r["view_id"]) in timed_ids]
    problems = SC.timing_problems(rows, qrows, [a["name"] for a in CFG["arms"]])
    if problems:
        raise fc.StepFailed(f"{name}: " + "; ".join(problems))
    after = _power(ctx.mode)
    if not after["ok"]:
        raise Incomplete("INCOMPLETE: power plan changed during timing: " + after["message"])
    return {f"time_slot_{slot}": {"scene": name, "timing_csv": str(timing), "frames": len(rows),
                                  "order_seed": order_seed, "power_before": before, "power_after": after}}


# -- summary ----------------------------------------------------------------------------------------------------------

def _pct(x: Any, nd: int = 2) -> str:
    return "n/a" if not isinstance(x, (int, float)) or not math.isfinite(float(x)) else f"{float(x):.{nd}f} %"


def _ratio_stats(rs: Sequence[float]) -> Tuple[float, float, float]:
    if not rs:
        return float("nan"), float("nan"), float("nan")
    lo, hi = STOP.split_bootstrap_ci(list(rs), resamples=int(CFG["timing"]["bootstrap_resamples"]),
                                     seed=int(CFG["timing"]["bootstrap_seed"]),
                                     alpha=float(CFG["timing"]["bootstrap_alpha"]))
    return SC.median(rs), lo, hi


def _scene_numbers(ctx: Context, sc: Dict[str, Any]) -> Dict[str, Any]:
    name = sc["name"]
    warm = int(CFG["timing"]["warm_repeats"])
    q = _slot_out(ctx, "quality", name)
    t = _slot_out(ctx, "time", name)
    orc = _slot_out(ctx, "oracle", name)
    par = ctx.out["parent"][name]
    qrows = _read_rows(Path(q["quality_csv"]))
    trows = _read_rows(Path(t["timing_csv"]))
    per_view = SC.view_medians(trows, warm_repeats=warm)
    arm_names = [a["name"] for a in CFG["arms"]]
    views = sorted({v for v, _ in per_view})
    level = float(CFG["quality"]["level_db"])

    def ratios(arm: str, base: str) -> List[float]:
        return [per_view[(v, arm)] / per_view[(v, base)] for v in views
                if (v, arm) in per_view and per_view.get((v, base), 0.0) > 0]

    arms: Dict[str, Any] = {}
    for arm in arm_names:
        rec: Dict[str, Any] = {}
        for label, base in (("const", CFG["const_arm"]), ("parent", CFG["parent_arm"]), ("uniform", CFG["uniform_arm"])):
            med, lo, hi = _ratio_stats(ratios(arm, base)) if arm != base else (1.0, 1.0, 1.0)
            rec[f"ratio_vs_{label}"] = med
            rec[f"ci_lo_vs_{label}"] = lo
            rec[f"ci_hi_vs_{label}"] = hi
        psn = [float(r["psnr_vs_full"]) for r in qrows if r["arm"] == arm]
        mine = [r for r in trows if r["arm"] == arm and int(r["repeat"]) >= warm]
        rec.update({"views": len(psn), "at_level": sum(1 for p in psn if p >= level),
                    "worst_db": min(psn) if psn else float("nan"),
                    "median_db": SC.median(psn) if psn else float("nan"),
                    "ms_per_frame": (sum(float(r["total_ns"]) for r in mine) / len(mine) / 1e6) if mine else float("nan"),
                    "part_ns": {p: (sum(float(r[p]) for r in mine) / len(mine) if mine else float("nan"))
                                for p in PART_KEYS},
                    "tile_keys": (sum(float(r["tile_keys"]) for r in mine) / len(mine)) if mine else float("nan"),
                    "splats_walked": (sum(float(r["splats_walked"]) for r in mine) / len(mine)) if mine else float("nan")})
        arms[arm] = rec
    stats = json.loads(Path(orc["stats"]).read_text(encoding="utf-8"))
    timed = set(views)
    ov = stats["views"]
    pred = [r["cost"] / r["uniform_cost"] for r in ov if r["view_id"] in timed and r["uniform_cost"] > 0]
    idea, uni = CFG["idea_arm"], CFG["uniform_arm"]
    blend = [pv_i / pv_u for pv_i, pv_u in (
        (SC.median([float(r["blend_ns"]) for r in trows if r["arm"] == idea and int(r["view_id"]) == v and int(r["repeat"]) >= warm]),
         SC.median([float(r["blend_ns"]) for r in trows if r["arm"] == uni and int(r["view_id"]) == v and int(r["repeat"]) >= warm]))
        for v in views) if pv_u > 0]
    twin = arms[CFG["const_twin_arm"]]["ratio_vs_const"]
    valid = (not q["render_problems"] and q["replay_equal"] and not q["twin_differs"]
             and STOP.check_twin(twin, float(CFG["twin_tolerance"]))
             and all(not v for v in q["under"].values()))
    headroom = arms[idea]["ratio_vs_uniform"]
    return {"scene": name, "arms": arms, "const_level": float(par["const_level"]), "const_rung": int(par["const_rung"]),
            "valid": bool(valid), "twin_ratio": twin, "quality": {k: q[k] for k in ("render_problems", "replay_equal",
                                                                                  "twin_differs", "under")},
            "replay_problems": q["replay_problems"], "review_sheet": q["review_sheet"], "screenshots": q["screenshots"],
            "predicted_iter_ratio_timed": SC.median(pred) if pred else float("nan"),
            "measured_blend_ratio_timed": SC.median(blend) if blend else float("nan"),
            "predicted_iter_ratio_judged": float(orc["predicted_ratio_median"]), "unfit_views": int(orc["unfit_views"]),
            "worst_region_db": min((r["worst_region_db"] for r in ov), default=float("nan")),
            "median_worst_region_db": SC.median([r["worst_region_db"] for r in ov]),
            "settings": _settings(stats), "weights": stats.get("weights", {}),
            "headroom_ratio": headroom, "has_headroom": bool(math.isfinite(headroom)
                                                             and headroom <= float(CFG["headroom_ratio_max"])),
            "timing_csv": t["timing_csv"], "quality_csv": q["quality_csv"]}


def _settings(stats: Dict[str, Any]) -> Dict[str, Any]:
    """Histograms of the settings the oracle chose."""
    views = stats["views"]
    T = len(stats["ladder"])
    out: Dict[str, Any] = {"uniform_rungs": [sum(1 for r in views if r["uniform_rung"] == k) for k in range(T)]}
    if stats["knob"] == "region_stop":
        flat = [t for r in views for t in r["rungs"]]
        out["region_rungs"] = [flat.count(k) for k in range(T)]
        out["views_with_mixed_rungs"] = sum(1 for r in views if len(set(r["rungs"])) > 1)
    elif stats["knob"] == "region_cap":
        C = len(stats["cap_ladder"])
        flat = [c for r in views for c in r["caps"]]
        out["region_caps"] = [flat.count(k) for k in range(C)]
        out["rungs"] = [sum(1 for r in views if r["rung"] == k) for k in range(T)]
        out["views_with_a_cap"] = sum(1 for r in views if any(c < C - 1 for c in r["caps"]))
    else:
        P = len(stats["prefix_ladder"])
        out["prefix"] = [sum(1 for r in views if r["prefix"] == k) for k in range(P)]
        out["rungs"] = [sum(1 for r in views if r["rung"] == k) for k in range(T)]
        out["views_with_a_prefix"] = sum(1 for r in views if r["prefix"] < P - 1)
    return out


def body_summary(ctx: Context) -> Dict[str, Any]:
    """Ratios per scene, validity lines, the headroom statement, summary.md and summary.json; the gate decision."""
    scs = _scenes(ctx.mode)
    numbers = [_scene_numbers(ctx, sc) for sc in scs]
    idea, uni, parent_arm, const = CFG["idea_arm"], CFG["uniform_arm"], CFG["parent_arm"], CFG["const_arm"]
    level = float(CFG["quality"]["level_db"])
    power_ok = all(_slot_out(ctx, "time", n["scene"])["power_before"]["ok"]
                   and _slot_out(ctx, "time", n["scene"])["power_after"]["ok"] for n in numbers)
    validity: Dict[str, Optional[bool]] = {
        "pins of the tool, the scene files and winner 232's files equal their pins": True,
        "every quality row ok, every view and arm rendered": all(not n["quality"]["render_problems"] for n in numbers),
        "replay of const_best and frustum_level equals winner 232's rows": all(n["quality"]["replay_equal"] for n in numbers),
        "const_twin: picture equal and time within 1.5 % of const_best":
            all(not n["quality"]["twin_differs"] and STOP.check_twin(n["twin_ratio"], float(CFG["twin_tolerance"]))
                for n in numbers),
        f"every view of every knobs arm at {level:g} dB or more": all(all(not v for v in n["quality"]["under"].values())
                                                                     for n in numbers),
        "Turbo before and after each timed stage": power_ok,
    }
    broken = [k for k, v in validity.items() if v is False]
    gate_rows = [{"unit": n["scene"], "valid": 1.0 if n["valid"] and power_ok else 0.0} for n in numbers]
    result = GATE_SPEC.evaluate(gate_rows)
    with_headroom = [n["scene"] for n in numbers if n["has_headroom"]]
    need = int(CFG["headroom_min_scenes"])

    lines: List[str] = [f"# Idea {CFG['idea']}: {CFG['title']} ({ctx.mode} run)", "",
                        "A ceiling run: per view the best setting of the knob that keeps the frame at "
                        f"{level:g} dB, found from a truth pass on that view. No cache, no model. Never graduated.", "",
                        f"## Deciding numbers (arm {idea} against arm {uni}, the ceiling of winner 232's own knob)", ""]
    for n in numbers:
        a = n["arms"][idea]
        lines.append(f"- **{n['scene']}**: {idea} is {_pct((1.0 - a['ratio_vs_uniform']) * 100.0)} faster than {uni} "
                     f"(median per-view ratio {a['ratio_vs_uniform']:.4f}, 95 % range {a['ci_lo_vs_uniform']:.4f} to "
                     f"{a['ci_hi_vs_uniform']:.4f}); {_pct((1.0 - a['ratio_vs_parent']) * 100.0)} faster than winner "
                     f"232's rule ({parent_arm}); {_pct((1.0 - a['ratio_vs_const']) * 100.0)} faster than the best "
                     f"constant; {a['at_level']} of {a['views']} judged views at {level:g} dB or more (worst "
                     f"{a['worst_db']:.2f} dB)")
    lines += ["", f"Headroom (stated before the run: more than {(1.0 - float(CFG['headroom_ratio_max'])) * 100.0:g} % "
                  f"faster than {uni} on at least {need} scenes): "
                  f"{'YES' if len(with_headroom) >= need else 'NO'} ({len(with_headroom)} of {len(numbers)} scenes: "
                  f"{', '.join(with_headroom) or 'none'}).", ""]
    lines.append("Validity: " + ", ".join(f"{k}: {'yes' if v else ('NO' if v is False else 'not run')}"
                                          for k, v in validity.items()) + ".")
    lines += ["", f"Gate ({result.verdict}): {result.detail}.", "", "## Arms (per scene)"]
    for n in numbers:
        lines += ["", f"### {n['scene']} (best constant stop {n['const_level']:g})", "",
                  "| arm | ms per frame | ratio vs const_best | 95 % range | ratio vs frustum_level | ratio vs oracle_uniform "
                  f"| at {level:g} dB | worst dB | median dB |", "|---|---|---|---|---|---|---|---|---|"]
        for arm, a in n["arms"].items():
            lines.append(f"| {arm} | {a['ms_per_frame']:.2f} | {a['ratio_vs_const']:.4f} | {a['ci_lo_vs_const']:.4f} to "
                         f"{a['ci_hi_vs_const']:.4f} | {a['ratio_vs_parent']:.4f} | {a['ratio_vs_uniform']:.4f} | "
                         f"{a['at_level']}/{a['views']} | {a['worst_db']:.2f} | {a['median_db']:.2f} |")
    lines += ["", "## Time by part (ms per frame; share of the frame)"]
    for n in numbers:
        lines += ["", f"### {n['scene']}", "",
                  "| arm | decide | frustum | projection and emit | sort | blend | tile keys | splats walked |",
                  "|---|---|---|---|---|---|---|---|"]
        for arm, a in n["arms"].items():
            tot = sum(a["part_ns"][p] for p in PART_KEYS) or float("nan")
            lines.append(f"| {arm} | " + " | ".join(f"{a['part_ns'][p] / 1e6:.2f} ({100 * a['part_ns'][p] / tot:.1f} %)"
                                                    for p in PART_KEYS)
                         + f" | {a['tile_keys']:.0f} | {a['splats_walked']:.0f} |")
    lines += ["", "## What the oracle chose, and predicted against measured", ""]
    for n in numbers:
        lines.append(f"- {n['scene']}: settings {json.dumps(n['settings'])}; predicted cost ratio against {uni} "
                     f"{n['predicted_iter_ratio_timed']:.4f} on the timed views ({n['predicted_iter_ratio_judged']:.4f} "
                     f"on all judged views); measured blend time ratio {n['measured_blend_ratio_timed']:.4f}; views "
                     f"where no setting fits the floor: {n['unfit_views']}; worst region of a frame "
                     f"{n['worst_region_db']:.2f} dB (median over views {n['median_worst_region_db']:.2f} dB)"
                     + (f"; weights {json.dumps(n['weights'])}" if n["weights"] else ""))
    lines += ["", "## Pictures to read before any result is accepted", ""]
    for n in numbers:
        lines.append(f"- {n['scene']}: review sheet `{n['review_sheet']}`; {len(n['screenshots'])} pictures")
    lines += ["", "## Not claimed", "",
              "Not a method: every setting comes from a truth pass on the view itself. No cache, no model, no GPU or "
              "multi-thread renderer, orbit views looking at the scene centre only.", ""]

    report_dir = ctx.root / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    md_path = report_dir / "summary.md"
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    js_path = report_dir / "summary.json"
    js_path.write_text(json.dumps({"validity": validity, "broken": broken, "gate_rows": gate_rows, "scenes": numbers,
                                   "headroom_scenes": with_headroom, "has_headroom": len(with_headroom) >= need,
                                   "verdict": result.verdict}, indent=2, default=str), encoding="utf-8")
    arms_path = ctx.root / "reported_arms.json"
    arms_path.write_text(json.dumps({
        "gated": const, "ceiling_run": True,
        "arms": [{"name": a["name"], "spec": a["spec"], "role": a["role"],
                  "ratio_vs_const": {n["scene"]: n["arms"][a["name"]]["ratio_vs_const"] for n in numbers},
                  "ratio_vs_uniform": {n["scene"]: n["arms"][a["name"]]["ratio_vs_uniform"] for n in numbers}}
                 for a in CFG["arms"]]}, indent=2, default=str), encoding="utf-8")
    for n in numbers:
        ctx.metrics[f"ratio_{idea}_vs_{uni}_{n['scene']}"] = float(n["arms"][idea]["ratio_vs_uniform"])
    if ctx.mode == "quick":
        raise Incomplete("quick run: wiring only; nothing is judged (one scene, few views). Report: " + str(md_path))
    if broken:
        raise Incomplete("INCOMPLETE: validity line(s) broken: " + ", ".join(broken) + f" (see {md_path})")
    return {**Context.decide_gate(result, report=str(md_path),
                                  note="validity lines decide; speed is reported only (a ceiling run); see summary.md"),
            "summary_json": str(js_path), "summary_md": str(md_path), "reported_arms": str(arms_path)}


# -- entry ------------------------------------------------------------------------------------------------------------

GATE_SPEC: Any = None


def _slot_body(fn: Callable[[Context, int], Dict[str, Any]], slot: int) -> Callable[[Context], Dict[str, Any]]:
    return lambda ctx: fn(ctx, slot)


def build(idea: Path) -> Pipeline:
    """The pipeline of an idea folder; also read at module level of its run_flow.py by the idea cards."""
    global GATE_SPEC
    CFG.clear()
    CFG.update(json.loads((Path(idea) / "configs" / "knobs.json").read_text(encoding="utf-8")))
    names = [s["name"] for s in CFG["scenes"]]
    GATE_SPEC = GateSpec(
        quantifier="every", unit="scene", criteria=(Criterion("valid", "==", 1),),
        quantifier_phrase=CFG["gate_quantifier_phrase"], min_units=len(names), model_scored=False,
        baseline=CFG["gate_baseline"], notes=CFG["gate_notes"])
    stages = [
        _stage("source", body_source, "tool and scene files pinned, winner 232's outputs found and pinned, power plan"),
        *[_stage(f"truth_{nm}", _slot_body(body_truth_slot, i), f"{nm}: knob truth pass on winner 232's judged views")
          for i, nm in enumerate(names)],
        *[_stage(f"oracle_{nm}", _slot_body(body_oracle_slot, i), f"{nm}: best setting per view, knob files")
          for i, nm in enumerate(names)],
        *[_stage(f"quality_{nm}", _slot_body(body_quality_slot, i), f"{nm}: every arm untimed, replay check, pictures")
          for i, nm in enumerate(names)],
        *[_stage(f"time_{nm}", _slot_body(body_time_slot, i), f"timed frames of {nm}: shuffled arm order, Turbo")
          for i, nm in enumerate(names)],
        _stage("summary", body_summary, "ratios, validity lines, headroom statement, reports; the gate decision"),
    ]
    params = Params(
        common=dict(config={k: v for k, v in CFG.items() if not k.startswith("_") and k != "stages"}),
        full=dict(res=int(CFG["res"]), cells_depth=int(CFG["cells_depth"]), repeats=int(CFG["timing"]["repeats"])),
        quick=dict(res=int(CFG["quick"]["res"]), cells_depth=int(CFG["quick"]["cells_depth"]),
                   repeats=int(CFG["quick"]["repeats"])))
    pipe = Pipeline(Path(idea), gate=CFG["gate_text"], params=params, stages=stages, gate_spec=GATE_SPEC,
                    timed_stages=[f"time_{nm}" for nm in names])
    return pipe


def main(idea: Path, argv: List[str]) -> int:
    """Command line of an idea folder: --quick, --full, --list or --describe-gate."""
    pipe = build(idea)
    introspect ="--list" in argv or "--describe-gate" in argv
    full, quick = "--full" in argv, "--quick" in argv
    if full and quick:
        print("use --quick (smoke) or --full (long), not both", flush=True)
        return 1
    if not introspect and not (full or quick):
        print("usage: run_all.bat --quick | --full   (--full is required for the long run; --list shows the stages)",
              flush=True)
        return 1
    if full:
        print(f"FULL RUN: CPU renderer, one thread, Turbo plan required, {int(CFG['res'])} x {int(CFG['res'])}.",
              flush=True)
        for name, rec in CFG["stages"].items():
            if isinstance(rec, dict):
                print(f"  estimate: {name}: about {rec['estimate_seconds']} s (limit {rec['timeout_seconds']} s, "
                      f"{rec['device']})", flush=True)
    pipe.main([a for a in argv if a != "--full"])
    return 0
