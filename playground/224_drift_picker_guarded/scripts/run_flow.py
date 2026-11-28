"""
Idea 224 - the drift picker with a safety net (variant of ideas 217 and 221; owner pick decision 366). Plan:
.ignore/implementation/plan_224_drift_picker_guarded.md, section "Design of the net".

Idea 221's picker (the small network mlp_ratio_h8_k0 at 0.4055, three seed models, nothing trained) with a run-time net in C++
(cpp/src/nosp_x224_drift_picker.cpp): every subtree rebuild is checked (the subtree's SAH read before and after) and a poor one is
retried. The count picks (M, K) on idea 217's validation meshes and paths by guard_core.pick_setting; the timed run on fresh held
meshes is gate C with four legs, unchanged from idea 221.

Stages: source, meshes, motion, count, inference, timing, score, summary.
Idea 221's flow is loaded by path (importlib, a private module name) for its helpers: the tool call, the readers, the pin check. Its
module constants that name the tool are re-pointed at the x224 tool here; nothing of idea 221's files is edited.

    python -B scripts/run_flow.py --quick          wiring only (INCOMPLETE by design)
    python -B scripts/run_flow.py                  full run
    python -B scripts/run_flow.py --describe-gate  the declarations as one JSON line; nothing runs
"""
from __future__ import annotations

import importlib.util
import json
import math
import shutil
import sys
import time
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any, Callable, Dict, List, Sequence

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_scripts = Path(__file__).resolve().parent
_playground = IDEA.parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import flow_common as fc  # type: ignore # noqa: E402
import guard_core as GC  # noqa: E402  (this idea's pure rules; loads idea 221's cautious_core by path)
import power_guard  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "guarded_picker.json").read_text(encoding="utf-8"))
REPO = fc.REPO


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name (read only, by path). A plain import of a flow clashes between ideas."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


def _json(rel: str) -> Dict[str, Any]:
    return json.loads((REPO / rel).read_text(encoding="utf-8"))


F221 = _load("idea221_flow_for_224", "playground/221_drift_picker_cautious/scripts/run_flow.py")  # helpers, read by path
CC = GC.CC221                      # idea 221's cautious_core (arm_row and the rest), loaded by path in guard_core
F184, F205, G205, LM, Q118, PC217 = F221.F184, F221.F205, F221.G205, F221.LM, F221.Q118, F221.PC217
R184 = F221.R184

TOOL = REPO / CFG["tool"]
F221.TOOL = TOOL                   # idea 221's _tool() calls its module-level TOOL: it now calls the x224 tool
TAU = float(CFG["tau"])
SAFETY = float(CFG["safety_area_ratio"])
MAX_DEPTH = int(CFG["max_root_depth"])
for _name, _mine, _theirs in (("tau", TAU, F221.TAU), ("safety", SAFETY, F221.SAFETY), ("max depth", MAX_DEPTH, F221.MAX_DEPTH)):
    assert _mine == _theirs, f"{_name} differs from idea 221's"
SEEDS = [str(s) for s in F221.SEEDS]
GATE = CFG["gate_text"]
GATE_SPEC = GateSpec(
    quantifier="every", unit="run",
    criteria=tuple(Criterion(metric=k, op="==", threshold=1) for k in CFG["gate_criteria"]),
    quantifier_phrase=CFG["gate_quantifier_phrase"], min_units=1,
    baseline="the growth rule at tau 2.5 (the engine rule for the below-engine leg and the A/A control)",
    notes="four legs of gate C (decision 358), unchanged from idea 221; each is a 0/1 value from guard_core.gate_legs",
)
TOL_MED = float(CFG["tree_tolerance_median_pct"])
TOL_MESH = float(CFG["tree_tolerance_mesh_pct"])
DECLARED = ("Gate C with four legs (decision 358), unchanged from idea 221. Held paths of fresh meshes; the gated arm is idea 221's "
            "picker with the safety net, (M, K) picked on validation meshes and paths by a rule fixed before the run.")
DEADLINE = F221.DEADLINE           # the same dict: idea 221's _run_exe() reads the deadline this flow sets per stage
GATED = CFG["gated_picker"]
PHASES = ("refit", "sah_terms", "features", "inference", "roots", "rebuild", "second_refit", "net")
PHASE_LABELS = dict(F221.PHASE_LABELS, net="the safety net (two SAH reads)")
NET_COLS = ("net_checks", "net_poor", "net_retries", "net_repaired", "net_gave_up")

_tool, _replay_args, _bad_models, _power_check = F221._tool, F221._replay_args, F221._bad_models, F221._power_check
_reading, _same_power, _f, _check_pins = F221._reading, F221._same_power, F221._f, F221._check_pins
_all_ints_over, _ids, _spec, _rel = F221._all_ints_over, F221._ids, F221._spec, F221._rel
_read_mesh, _header_problems, run_timed = F221._read_mesh, F221._header_problems, F221.run_timed


# -- helpers -----------------------------------------------------------------------------------------------------------

def _full(ctx: Context) -> bool:
    return ctx.mode != "quick"


def _check_deadline(what: str) -> None:
    if time.time() > DEADLINE["t"]:
        raise fc.StepFailed(f"timeout: {what} passed the stage deadline")


def _cal(ctx: Context) -> List[str]:
    names = [n for n in CFG["calibration_meshes"] if not n.startswith("_")]
    return names if _full(ctx) else names[: int(ctx.p["meshes"])]


def _path_ids(ctx: Context, split: str) -> List[int]:
    """Validation: idea 217's ids 116 to 123 (a quick run: the first `paths`). Held: ids 162 to 177 (a quick run: 178, 179)."""
    if split == "validation":
        lo, hi = CFG["splits"]["validation"]["path_ids"]
        ids = list(range(int(lo), int(hi) + 1))
        return ids if _full(ctx) else ids[: int(ctx.p["paths"])]
    if _full(ctx):
        lo, hi = CFG["splits"][split]["path_ids"]
        return list(range(int(lo), int(hi) + 1))
    return [int(i) for i in CFG["quick"]["path_ids"][split]][: int(ctx.p["paths"])]


def _settings(ctx: Context) -> List[Any]:
    n = CFG["net"]
    grid = GC.settings(n["margins"], n["gaps"], int(n["retries"]))
    return grid if _full(ctx) else grid[: int(CFG["quick"]["settings"])]


def _seed_files() -> Dict[str, Path]:
    return {s: REPO / p for s, p in CFG["candidates"]["settings"][GATED["setting"]]["seed_files"].items()}


def _mlp_spec(seed: str) -> str:
    return _spec(None, "mlp", _seed_files()[seed], float(GATED["tau"]))  # type: ignore[arg-type]


def _arm_groups(net: Any) -> Dict[str, Any]:
    ref = CFG["idea217_reported_arm"]
    seed = str(CFG["reported_single_seed"])
    ref_file = REPO / CFG["candidates"]["settings"][ref["setting"]]["seed_files"][seed]
    return GC.timed_arm_specs({s: str(p) for s, p in _seed_files().items()}, float(GATED["tau"]), str(ref_file), float(ref["tau"]),
                              net, TAU)


def _mesh_tree(ctx: Context, m: str) -> Path:
    if m in CFG["calibration_meshes"]:
        return REPO / CFG["calibration_meshes"][m]["tree"]
    return ctx.root / ctx.out["held_info"][m]["tree"]


def _mesh_groups(ctx: Context, m: str) -> Path:
    if m in CFG["calibration_meshes"]:
        return REPO / CFG["calibration_meshes"][m]["groups"]
    return ctx.root / ctx.out["held_info"][m]["groups"]


def _val_motion(m: str) -> Path:
    return REPO / CFG["idea217_validation_motion"].format(mesh=m)


def _motion_file(ctx: Context, m: str) -> Path:
    return ctx.root / ctx.out["motions"][m]["held"]["file"]


def _path_totals(prefix: Path) -> Dict[str, Dict[int, Dict[str, float]]]:
    """Per arm and per path of one tool call: rebuilt roots and nodes, SAH sum, frames with a rebuild, and the net counters (the
    columns at the end of PREFIX_totals.csv; an arm without a net reads zeros)."""
    _, rows = F184.read_tool_csv(Path(f"{prefix}_totals.csv"))
    out: Dict[str, Dict[int, Dict[str, float]]] = {}
    for r in rows:
        d = {"roots": float(r["rebuilt_roots"]), "nodes": float(r["rebuilt_nodes"]), "sah": float(r["sah_total"]),
             "frames_rebuilt": float(r["frames_rebuilt"])}
        for c in NET_COLS:
            if c not in r:
                raise fc.StepFailed(f"{prefix.name}_totals.csv has no {c} column: the tool is not the x224 tool")
            d[c] = float(r[c])
        out.setdefault(r["arm"], {})[int(r["path"])] = d
    return out


def _sum_paths(by_path: Dict[int, Dict[str, float]], key: str) -> float:
    return float(sum(v[key] for v in by_path.values()))


# -- stages ------------------------------------------------------------------------------------------------------------

def body_source(ctx: Context) -> Dict[str, Any]:
    """Pins (all filled, all matching), the tool, the seeds and path ids (none used by ideas 217 or 221), the stage limits."""
    if not TOOL.is_file():
        raise Incomplete(f"INCOMPLETE: the tool {CFG['tool']} is not built")
    pins = dict(CFG["pins"])
    pins[CFG["tool"]] = CFG["tool_sha256"]
    for v in CFG["calibration_meshes"].values():
        pins[v["tree"]] = v["tree_sha256"]
        pins[v["groups"]] = v["groups_sha256"]
    _check_pins(pins)  # empty pins stop the run INCOMPLETE, quick included (as ideas 217 and 221 do)
    if CFG["mesh_sources"]["prepare_tool_sha256"] != F205.CFG["prepare_tool_sha256"]:
        raise fc.StepFailed("the prepare tool's pin differs from winner 205's")
    rec = _json(CFG["idea217_count"])
    if float(rec["r_star"]) != float(CFG["r_star"]) or float(rec["tau_drift"]) != TAU:
        raise fc.StepFailed("r_star or tau_drift of idea 217's record differs from this config")
    missing = [m for m in CFG["calibration_meshes"] if not (REPO / CFG["idea217_validation_motion"].format(mesh=m)).is_file()]
    if missing:
        raise fc.StepFailed(f"idea 217's validation motion files are missing for: {missing}")
    ms = CFG["mesh_sources"]
    mine = {"held": list(ms["held_fresh_merge_seeds"]) + list(ms["held_spare_merge_seeds"]),
            "quick": [int(CFG["quick"]["mesh_seed"])]}
    earlier: Dict[str, List[int]] = {}
    for rel in ["playground/184_refit_or_rebuild_reset/configs/refit_reset.json", CFG["idea217_config"],
                "playground/194_growth_rule_small_meshes/configs/growth_rule.json",
                "playground/205_growth_rule_five_percent/configs/growth_rule.json",
                "playground/214_growth_rule_longer_motion/configs/longer_motion.json",
                "playground/221_drift_picker_cautious/configs/cautious_picker.json"]:
        earlier[rel] = _all_ints_over(REPO / rel)
    earlier["retired seed"] = [int(s) for s in ms["retired_mesh_seeds"]]
    problems = GC.new_seed_problems(mine, earlier)
    problems += GC.stage_limit_problems(CFG["stage_limits"])
    lo, hi = CFG["splits"]["held"]["path_ids"]
    problems += GC.path_overlap_problems(list(range(int(lo), int(hi) + 1)), {"idea 217 (104 to 145)": [(104, 145)],
                                                                             "idea 221 held (146 to 161)": [(146, 161)]})
    problems += GC.path_overlap_problems([int(i) for i in CFG["quick"]["path_ids"]["held"]],
                                         {"idea 217 (104 to 145)": [(104, 145)], "idea 221 held (146 to 161)": [(146, 161)],
                                          "the full held ids of this idea": [(int(lo), int(hi))]})
    if problems:
        raise fc.StepFailed("seed, path id or limit problems: " + "; ".join(problems))
    for name, spec in _arm_groups((0.25, 16, 3))["gated"].items():  # the arm strings parse the way the tool parses them
        if GC.parse_net_suffix(spec) != (0.25, 16, 3):
            raise fc.StepFailed(f"{name}: the net suffix does not round trip")
    return {"pins_checked": len(pins), "seeds_checked": mine}


def body_meshes(ctx: Context) -> Dict[str, Any]:
    """Fresh held meshes through idea 205's own draw, fresh-mesh check and preparation (as idea 221's meshes stage). Banned as
    members: ideas 184, 194 and 205's meshes, idea 217's held meshes and idea 221's held meshes."""
    ms = CFG["mesh_sources"]
    want = int(ctx.p["meshes"])
    st205 = _json("playground/_output/205_growth_rule_five_percent/full/state.json")["stages"]
    src_out, mesh_out = st205["source"]["outputs"], st205["meshes"]["outputs"]
    banned: List[List[str]] = [list(v) for v in src_out["members184"].values()] + [list(v) for v in src_out["members194"]]
    banned += [list(mesh_out["merged"][m]["members"]) for m in list(mesh_out["calibration_kept"]) + list(mesh_out["kept"])]
    for label, rel in (("217", "playground/_output/217_drift_node_picker/full/state.json"),
                       ("221", "playground/_output/221_drift_picker_cautious/full/state.json")):
        try:
            held = json.loads((REPO / rel).read_text(encoding="utf-8"))["stages"]["meshes"]["outputs"]["held_info"]
            banned += [list(v["members"]) for v in held.values()]
        except (OSError, KeyError, TypeError, ValueError) as exc:
            raise Incomplete(f"INCOMPLETE: idea {label}'s full record of its held meshes is missing or unreadable ({rel}): {exc}")
    proxy = SimpleNamespace(stage_dir=ctx.stage_dir, root=ctx.root, mode=ctx.mode, out={})
    src = F205.F95.members_of_idea89()
    held: List[str] = []
    info: Dict[str, Any] = {}
    rounds = [("H", list(ms["held_fresh_merge_seeds"])), ("HS", list(ms["held_spare_merge_seeds"]))] if _full(ctx) \
        else [("Q", [int(CFG["quick"]["mesh_seed"])])]
    batch = 0
    for prefix, seeds in rounds:
        if len(held) >= want:
            break
        kept, _drop, made, members = F205._draw_meshes(proxy, src, seeds, prefix, banned)
        fresh = []
        for name in kept:
            if G205.fresh_mesh_problems(made[name]["triangles"], members[name], banned):
                continue
            fresh.append(name)
            banned.append(list(members[name]))
        while fresh and len(held) < want:
            take, fresh = fresh[: want - len(held)], fresh[want - len(held):]
            batch += 1
            prep_dir = ctx.stage_dir / "prepare" / f"batch{batch}"
            prep_dir.mkdir(parents=True, exist_ok=True)
            prep = F205.body_prepare(SimpleNamespace(stage_dir=prep_dir, root=ctx.root, mode=ctx.mode,
                                                     out={"calibration_kept": [], "kept": take, "merged": made}))
            for m in take:
                _check_deadline("the tree build")
                groups = ctx.root / prep["prepared"][m]["dir"] / "groups.csv"
                _, centre, area, triangles = F184.read_group_table(groups)
                boxes = Q118.group_boxes_from_table(centre, area)
                tree = Q118.build_tree(centre, triangles)
                if not PC217.top_all_inner(tree.left, tree.right, MAX_DEPTH):
                    continue
                bmin, bmax = Q118.refit_boxes(tree, boxes[:, :3], boxes[:, 3:])
                tree_bin = F184.write_tool_tree(ctx.stage_dir / "tree" / m / "tree.bin", tree, bmin, bmax, triangles)
                info[m] = {"tree": _rel(ctx, tree_bin), "groups": _rel(ctx, groups),
                           "triangles": int(made[m]["triangles"]), "members": list(made[m]["members"])}
                held.append(m)
    if len(held) < want:
        raise Incomplete(f"INCOMPLETE: {len(held)} held meshes kept, {want} are needed")
    return {"held": held, "held_info": info}


def body_motion(ctx: Context) -> Dict[str, Any]:
    """Idea 214's drift motion for the fresh meshes, held ids 162 to 177. Idea 217's validation files are read by path."""
    frames = int(ctx.p["frames"])
    base = int(CFG["motion_seed"])
    need = 0.0
    boxes: Dict[str, np.ndarray] = {}
    ids = _path_ids(ctx, "held")
    for m in ctx.out["held"]:
        _, centre, area, _ = F184.read_group_table(_mesh_groups(ctx, m))
        boxes[m] = Q118.group_boxes_from_table(centre, area)
        need += 12 + 4.0 * LM.BOX_FLOATS * boxes[m].shape[0] * frames * len(ids)
    free = shutil.disk_usage(ctx.root).free
    if free < float(CFG["disk_margin"]) * need:
        raise Incomplete(f"BLOCKED: the motion files need {need / 1e9:.1f} GB, {free / 1e9:.1f} GB is free")
    motions: Dict[str, Any] = {}
    for m in ctx.out["held"]:
        _check_deadline("the motion files")
        path = ctx.stage_dir / m / "held.bin"
        info = LM.write_motion(path, boxes[m], "drift", len(ids), frames, base + ids[0], CFG["motion"]["drift"])
        if info["bytes"] != info["expected_bytes"]:
            raise fc.StepFailed(f"{m} held: {info['bytes']} bytes written, {info['expected_bytes']} expected")
        motions[m] = {"held": {"file": _rel(ctx, path), "paths": len(ids), "first_id": ids[0], "frames": frames}}
        print(f"  {m} held: path ids {ids[0]} to {ids[-1]}, {frames} frames, {info['bytes'] / 1e6:.1f} MB")
    return {"motions": motions, "motion_bytes": need}


# -- count -------------------------------------------------------------------------------------------------------------

def _bench(ctx: Context, folder: Path, arms_by_name: Dict[str, str], reps: int) -> Dict[str, Dict[str, float]]:
    """The tool's --infer-bench on the first bench_paths validation paths of every calibration mesh: per arm the median over
    meshes and paths of the input build per frame and the model alone per frame (p50, p95, p99), microseconds."""
    acc: Dict[str, Dict[str, List[float]]] = {}
    arms = [f"{n}={s}" for n, s in arms_by_name.items()]
    n_paths = min(int(CFG["cost"]["bench_paths"]), len(_path_ids(ctx, "validation")))
    for m in _cal(ctx):
        _check_deadline("the inference bench")
        prefix = _tool(folder / m, "bench", _mesh_tree(ctx, m), _val_motion(m), arms,
                       ["--infer-bench", "--bench-reps", str(int(reps))], n_paths)
        _, rows = F184.read_tool_csv(Path(f"{prefix}_infer.csv"))
        for r in rows:
            if r["model_ok"] != "1":
                raise fc.StepFailed(f"{m}: the tool could not use the model of arm {r['arm']}")
            a = acc.setdefault(r["arm"], {"inputs": [], "p50": [], "p95": [], "p99": []})
            a["inputs"].append(float(r["inputs_ns_per_frame"]) / 1e3)
            for k in ("p50", "p95", "p99"):
                a[k].append(float(r[f"infer_ns_{k}"]) / 1e3)
    return {n: {k: float(np.median(v)) for k, v in a.items()} for n, a in acc.items()}


def body_count(ctx: Context) -> Dict[str, Any]:
    """Picks (M, K) on idea 217's validation meshes and paths ONLY (nothing held). The gated picker (mlp_ratio_h8_k0 at 0.4055)
    is replayed with each of the 9 (M, K) settings at R = 3, for each of the three timed seed models, and without the net, with
    the x224 tool, beside the growth rule. Per setting: the tree cost against the growth rule per mesh AND per path, the rebuilt
    nodes, the net counters and the predicted net saving (idea 221's formula; the two SAH reads of the net are not in it, the timing
    stage measures them). Eligible: guard_core.setting_eligible; the pick: guard_core.pick_setting. None eligible: no-go."""
    before = _power_check(ctx)
    cal = _cal(ctx)
    n_paths = len(_path_ids(ctx, "validation"))
    rebuild_us, frame_us = float(CFG["cost"]["rebuild_us"]), float(CFG["cost"]["frame_us"])
    med_max, mesh_max = float(CFG["pick_tolerance_median_pct"]), float(CFG["pick_tolerance_mesh_pct"])
    path_max = float(CFG["pick_path_max_pct"])
    sets = _settings(ctx)

    # 1. Cost of each seed model (inputs + model alone), natively, as idea 221's count.
    bench = _bench(ctx, ctx.stage_dir / "bench", {f"b__{s}": _mlp_spec(s) for s in SEEDS}, int(CFG["cost"]["bench_reps"]))
    cost = {s: bench[f"b__{s}"]["inputs"] + bench[f"b__{s}"]["p50"] for s in SEEDS}

    # 2. One replay per mesh: the growth rule, each seed without the net, each seed with each setting.
    arms = [f"growth=growth:{TAU:g}"]
    arms += [f"nonet__{s}={_mlp_spec(s)}" for s in SEEDS]
    for s in SEEDS:
        for m_, k_, r_ in sets:
            arms.append(f"net__{s}__{GC.setting_name(m_, k_, r_)}={GC.with_net(_mlp_spec(s), m_, k_, r_)}")
    per_mesh: Dict[str, Dict[str, Dict[int, Dict[str, float]]]] = {}
    frames_of: Dict[str, float] = {}   # frames per path of the motion file the tool read (idea 217's: 400)
    for m in cal:
        prefix = _tool(ctx.stage_dir / "replay" / m, "net_grid", _mesh_tree(ctx, m), _val_motion(m), arms, _replay_args(), n_paths)
        bad = _bad_models(prefix)
        if bad:
            raise fc.StepFailed(f"{m}: the tool could not use the models of {len(bad)} arms (first: {bad[0]})")
        per_mesh[m] = _path_totals(prefix)
        frames_of[m] = float(F184.read_tool_csv(Path(f"{prefix}_totals.csv"))[0]["frames"])
        print(f"  {m}: {len(arms)} arms replayed on {n_paths} validation paths")

    def stats(arm: str) -> Dict[str, Any]:
        mesh_pct = {m: PC217.tree_cost_pct(sum(v["sah"] for v in per_mesh[m][arm].values()),
                                           sum(v["sah"] for v in per_mesh[m]["growth"].values())) for m in cal}
        path_pct = {f"{m}/{p}": PC217.tree_cost_pct(per_mesh[m][arm][p]["sah"], per_mesh[m]["growth"][p]["sah"])
                    for m in cal for p in per_mesh[m][arm]}
        avoided = {m: PC217.avoided_share(_sum_paths(per_mesh[m][arm], "nodes"), _sum_paths(per_mesh[m]["growth"], "nodes")) for m in cal}
        usable = PC217.usable_picker([_sum_paths(per_mesh[m][arm], "roots") for m in cal],
                                     [_sum_paths(per_mesh[m][arm], "frames_rebuilt") for m in cal],
                                     [n_paths * frames_of[m] for m in cal])
        net = {c: float(sum(_sum_paths(per_mesh[m][arm], c) for m in cal)) for c in NET_COLS}
        return {"mesh": mesh_pct, "path": path_pct, "avoided": avoided, "usable": bool(usable), "net": net,
                "worst_path_pct": float(max(path_pct.values())), "tree_median_pct": PC217.median_of(list(mesh_pct.values())),
                "tree_max_mesh_pct": float(max(mesh_pct.values()))}

    nonet = {s: stats(f"nonet__{s}") for s in SEEDS}
    rows: List[Dict[str, Any]] = []
    for m_, k_, r_ in sets:
        name = GC.setting_name(m_, k_, r_)
        per_seed = {s: stats(f"net__{s}__{name}") for s in SEEDS}
        usable = all(v["usable"] for v in per_seed.values())
        avoided = min(PC217.median_of(list(v["avoided"].values())) for v in per_seed.values())
        cost_us = max(cost.values())
        saving = float(PC217.predicted_net_saving(avoided, rebuild_us, frame_us, cost_us)) \
            if math.isfinite(avoided) and math.isfinite(cost_us) else float("nan")
        eligible = bool(usable and GC.setting_eligible({s: {"mesh": v["mesh"], "path": v["path"]} for s, v in per_seed.items()},
                                                       med_max, mesh_max, path_max))
        rows.append({"setting": name, "margin": m_, "gap": k_, "retries": r_, "eligible": eligible, "usable": usable,
                     "net_saving": saving, "avoided": avoided, "cost_us": cost_us,
                     "tree_median_pct": max(v["tree_median_pct"] for v in per_seed.values()),
                     "tree_max_mesh_pct": max(v["tree_max_mesh_pct"] for v in per_seed.values()),
                     "worst_path_pct": max(v["worst_path_pct"] for v in per_seed.values()),
                     "net": {c: sum(v["net"][c] for v in per_seed.values()) for c in NET_COLS},
                     "per_seed": {s: {k: v[k] for k in ("tree_median_pct", "tree_max_mesh_pct", "worst_path_pct", "net", "mesh", "path")}
                                  for s, v in per_seed.items()}})
    after = power_guard.check(ctx.mode)
    if not _same_power(before, after):
        raise Incomplete("INCOMPLETE: power plan changed during the count: " + str(after.get("message", ""))
                         + ". The cost numbers are not valid; nothing was decided. Re-run from the count stage.")

    pick = GC.pick_setting(rows)
    notes: List[str] = []
    picked = pick["picked"]
    wiring_only = False
    if picked is None and not _full(ctx):
        r0 = rows[0]
        picked = {"margin": r0["margin"], "gap": r0["gap"], "retries": r0["retries"]}
        wiring_only = True
        notes.append("quick run only: the first setting is taken so the wiring can continue; it is NOT eligible and not a result")
    go = bool(pick["go"])
    result = {"picked": picked, "go": go, "reason": pick["reason"], "rows": rows, "cost_us": cost, "bench": bench, "notes": notes,
              "nonet": {s: {k: v[k] for k in ("tree_median_pct", "tree_max_mesh_pct", "worst_path_pct", "net")} for s, v in nonet.items()},
              "tolerance": {"median_pct": med_max, "mesh_pct": mesh_max, "path_pct": path_max},
              "validation_meshes": cal, "validation_paths": n_paths}
    path = ctx.stage_dir / "count.json"
    path.write_text(json.dumps(result, indent=1, default=float), encoding="utf-8")
    best = max((r for r in rows if r["eligible"]), key=lambda r: (r["net_saving"], r["margin"], r["gap"]), default=None)
    if picked is not None and best is not None and not wiring_only:
        deciding = (f"Deciding number: picked (M, K) = ({picked['margin']:g}, {picked['gap']}), R = {picked['retries']}; predicted net "
                    f"saving {100 * best['net_saving']:.2f} % of the update; worst validation path {best['worst_path_pct']:+.2f} % "
                    f"(guard {path_max:g} %).")
    elif wiring_only:
        deciding = "Deciding number: quick run only: wiring setting, NOT eligible, not a result."
    else:
        deciding = "Deciding number: no (M, K) is eligible on every seed model. NO GO."
    lines = [f"# {IDEA.name} - the count ({ctx.mode} run; validation meshes and paths of idea 217, nothing held)", "", deciding, "",
             f"Eligible: on every one of the three timed seed models, tree at most {med_max:g} % worse at the median over {len(cal)} "
             f"validation meshes, at most {mesh_max:g} % on the worst mesh (idea 221's half tolerance) AND the worst single path at most "
             f"{path_max:g} % worse than the growth rule's on that path (the main session's guard, not the owner's gate). Pick: "
             "among the eligible with a predicted net saving of at least 3 % (idea 221's go rule), those within half a point of the best saving are taken as equal (the validation paths may hold no poor rebuild, so the saving cannot tell the settings apart) and the most protective is picked: the smallest M, then the largest K (the one repair on record came 32 frames after the poor rebuild).", "",
             "## Eligibility table (worst seed model of each column)", "",
             "| M | K | R | eligible | tree median | tree worst mesh | worst path | checks | poor | retries | repaired | gave up | "
             "predicted net saving |", "|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        n = r["net"]
        lines.append(f"| {r['margin']:g} | {r['gap']} | {r['retries']} | {'yes' if r['eligible'] else ('no, unusable' if not r['usable'] else 'no')}"
                     f" | {r['tree_median_pct']:+.2f} % | {r['tree_max_mesh_pct']:+.2f} % | {r['worst_path_pct']:+.2f} % | {n['net_checks']:.0f} | "
                     f"{n['net_poor']:.0f} | {n['net_retries']:.0f} | {n['net_repaired']:.0f} | {n['net_gave_up']:.0f} | {100 * r['net_saving']:.2f} % |")
    lines += ["", "Without the net (the same three models, idea 221's arm): " + "; ".join(
        f"seed {s}: median {v['tree_median_pct']:+.2f} %, worst mesh {v['tree_max_mesh_pct']:+.2f} %, worst path {v['worst_path_pct']:+.2f} %"
        for s, v in nonet.items()), "", "Notes: " + ("; ".join(notes) or "none"), "",
        "The predicted net saving is a model from measured parts (idea 214's 6.16 and 20.40 microseconds), not a timed result; "
        "the cost of the net's two SAH reads is not in it.", ""]
    report = ctx.stage_dir / "count.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:3]))
    out = {"count": _rel(ctx, path), "count_report": _rel(ctx, report), "net": picked, "go": go, "wiring_only": wiring_only}
    if not go and _full(ctx):
        (ctx.root / "count_no_go.json").write_text(json.dumps(result, indent=1, default=float), encoding="utf-8")
        raise Incomplete("INCOMPLETE: count, no go: no (M, K) holds the tolerance and the path guard on every seed model. "
                         f"Held paths not read; see {_rel(ctx, report)}")
    return out


# -- inference and timing ----------------------------------------------------------------------------------------------

def _net(ctx: Context) -> Any:
    n = ctx.out["net"]
    return (float(n["margin"]), int(n["gap"]), int(n["retries"]))


def body_inference(ctx: Context) -> Dict[str, Any]:
    """CPU cost per call (inputs; model p50, p95, p99) of the three models and of idea 217's rf setting, as idea 221's inference
    stage. The net is not in this bench (it has no model); its time is the `net` part of the profile pass. GPU numbers are quoted
    from idea 217's record, not measured here."""
    if not ctx.out.get("net"):
        raise Incomplete("INCOMPLETE: the count picked no (M, K)")
    before = _power_check(ctx)
    groups = _arm_groups(_net(ctx))
    flat = {k: v for k, v in groups["reported"].items() if k.startswith("nonet_s") or k == "ref217_net"}
    flat["ref217_net"] = flat["ref217_net"].split(":net=")[0]   # the bench times the model alone
    cpu = _bench(ctx, ctx.stage_dir / "bench", flat, 3 * int(CFG["cost"]["bench_reps"]))
    quoted = _json(CFG["idea217_inference"])
    gpu = {fam: quoted["gpu"][fam] for fam in ("rf", "gbt", "mlp") if fam in quoted["gpu"]}
    after = power_guard.check(ctx.mode)
    out = {"cpu": cpu, "gpu_quoted": gpu, "gpu_source": CFG["idea217_inference"], "power_changed": not _same_power(before, after)}
    path = ctx.stage_dir / "inference.json"
    path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    for name, c in cpu.items():
        print(f"  {name}: CPU inputs {c['inputs']:.2f} us + model p50 {c['p50']:.2f} us (p95 {c['p95']:.2f}, p99 {c['p99']:.2f})")
    if out["power_changed"]:
        raise Incomplete("INCOMPLETE: the power plan changed during the inference bench")
    return {"inference": _rel(ctx, path)}


def body_timing(ctx: Context) -> Dict[str, Any]:
    """The timed run, the only stage that reads the held paths: baseline, its twin, the growth rule, the gated arm (one per seed
    model, with the picked net), the reported arms and `perfect`, all in the same rounds, with the net, the inputs and the
    inference inside the timed block. Same repeats, warm-up, order seed and block rule as idea 221."""
    if not ctx.out.get("net"):
        raise Incomplete("INCOMPLETE: the count picked no (M, K)")
    before = _power_check(ctx)
    t = CFG["timing"]
    frames, repeats = int(ctx.p["frames"]), int(ctx.p["repeats"])
    paths = len(_path_ids(ctx, "held"))
    groups = _arm_groups(_net(ctx))
    battery = ["--allow-battery"] if t["allow_battery"] else []
    timed: Dict[str, Any] = {}
    arm_names: List[str] = []
    for m in ctx.out["held"]:
        _check_deadline("the timed run")
        folder = ctx.stage_dir / m
        tree, motion = _mesh_tree(ctx, m), _motion_file(ctx, m)
        oracle = _tool(folder, "oracle", tree, motion, [f"oracle=oracle:{float(CFG['r_star']):g}"],
                       ["--replay-only", "--write-roots", "--no-update-csv", "--warmup", "0", "--repeats", "1",
                        "--order-seed", str(int(t["order_seed"]))], paths)
        roots = Path(f"{oracle}_roots_oracle.bin")
        arms = [f"{n}={s}" for grp in ("plain", "gated", "reported") for n, s in groups[grp].items()]
        arms += [f"perfect=replay:{roots.as_posix()}"]
        arm_names = [a.split("=", 1)[0] for a in arms]
        prefix = _tool(folder, "run", tree, motion, arms,
                       ["--profile", "--warmup", str(int(t["warmup"])), "--repeats", str(repeats),
                        "--order-seed", str(int(t["order_seed"])), *battery], paths)
        checks = {"timing": paths * len(arms), "update": paths * frames * len(arms), "profile": paths * len(arms)}
        for key, want in checks.items():
            path = Path(f"{prefix}_{key}.csv")
            if not path.is_file():
                raise fc.StepFailed(f"{m}: the tool wrote no {path.name}")
            header, rows = F184.read_tool_csv(path)
            problems = _header_problems(header, frames, repeats)
            if problems:
                raise fc.StepFailed(f"{m}: {path.name} header: " + "; ".join(problems))
            if len(rows) != want:
                raise fc.StepFailed(f"{m}: {path.name} has {len(rows)} rows, expected {want}")
            if key == "profile" and "net_ns" not in rows[0]:
                raise fc.StepFailed(f"{m}: {path.name} has no net_ns column: the tool is not the x224 tool")
        bad = _bad_models(prefix)
        if bad:
            raise fc.StepFailed(f"{m}: the tool could not use the model of {bad}; the arm would have timed the growth rule")
        totals = _path_totals(prefix)
        for a in groups["gated"]:
            if sum(_sum_paths(totals[a], c) for c in ("net_checks",)) <= 0.0:
                raise Incomplete(f"INCOMPLETE: {m}: the net of {a} checked no rebuild; the arm is not measured with its net")
        for a in ("baseline", "baseline_twin", "growth", *groups["reported"].keys() & {f"nonet_s{s}" for s in SEEDS}):
            if sum(_sum_paths(totals[a], c) for c in NET_COLS) != 0.0:
                raise fc.StepFailed(f"{m}: the arm {a} has no net but its net counters are not zero")
        key = lambda rows, arm: [(r["path"], r["rebuilt_roots"], r["rebuilt_nodes"], r["sah_total"]) for r in rows if r["arm"] == arm]  # noqa: E731
        if key(F184.read_tool_csv(Path(f"{oracle}_totals.csv"))[1], "oracle") != key(F184.read_tool_csv(Path(f"{prefix}_totals.csv"))[1], "perfect"):
            raise fc.StepFailed(f"{m}: the replay arm does not reproduce the oracle's tree")
        timed[m] = {k: _rel(ctx, Path(f"{prefix}_{k}.csv")) for k in ("timing", "update", "profile", "fallback", "totals")}
        print(f"  {m}: {len(arms)} arms timed on {paths} held paths")
    after = power_guard.check(ctx.mode)
    if not _same_power(before, after):
        raise Incomplete("INCOMPLETE: the power plan changed during the timing: " + str(after.get("message", "")))
    return {"timed": timed, "timed_arms": arm_names, "pickers": list(groups["gated"]), "nonet_arms": [a for a in groups["reported"] if a.startswith("nonet_s")],
            "other_arms": [a for a in groups["reported"] if not a.startswith("nonet_s")], "net_arms": [*groups["gated"], "ref217_net", "growth_net"],
            "power": {"before": _reading(before), "after": _reading(after)}, "rows_complete": True}


# -- score and summary -------------------------------------------------------------------------------------------------

def _phase_table(prows_list: List[Any], arm: str, frames: int) -> Dict[str, Any]:
    """Per-frame time of each part of one arm (summed over meshes and paths), with `net` as its own part, and the shares."""
    sums = {p: 0.0 for p in PHASES}
    total = denom = 0.0
    for prows in prows_list:
        for r in prows:
            if r["arm"] != arm:
                continue
            denom += float(r["k_repeats"]) * frames
            total += float(r["total_ns"])
            for p in PHASES:
                sums[p] += float(r[f"{p}_ns"])
    if denom <= 0:
        raise fc.StepFailed(f"no profile rows for {arm}")
    try:
        shares = R184.phase_shares(sums, total)
    except ValueError as exc:
        raise fc.StepFailed(f"{arm}: the phase timers do not add up: {exc}") from exc
    per_frame = {p: sums[p] / denom / 1e3 for p in PHASES}
    per_frame["rest"] = max(total - sum(sums.values()), 0.0) / denom / 1e3
    return {"per_frame_us": per_frame, "total_per_frame_us": total / denom / 1e3, "share": shares}


def body_score(ctx: Context) -> Dict[str, Any]:
    """From the timed files: per mesh the time of an arm over the growth rule's; the median over meshes with its 95 % range; the tree
    cost per mesh AND the worst single path; the A/A control; the net counters; the worst of the gated arm's models for every leg.
    Writes stats.json (the gate's numbers) and scores.json (everything reported)."""
    held = list(ctx.out["held"])
    arms = list(ctx.out["timed_arms"])
    pickers, nonet = list(ctx.out["pickers"]), list(ctx.out["nonet_arms"])
    frames, paths = int(ctx.p["frames"]), len(_path_ids(ctx, "held"))
    t = CFG["timing"]
    data = {m: _read_mesh(ctx, m, arms, paths, frames) for m in held}
    blk = {a: np.stack([data[m]["block"][a] for m in held]) for a in arms}
    sah = {a: np.stack([data[m]["sah"][a] for m in held]) for a in arms}        # (meshes, paths, frames)
    roots = {a: np.stack([data[m]["roots"][a] for m in held]) for a in arms}
    nodes = {a: np.stack([data[m]["nodes"][a] for m in held]) for a in arms}
    pd = PC217.split_bootstrap_draws(paths, int(t["ci_resamples"]), int(t["ci_seed"]))
    md = PC217.split_bootstrap_mesh_draws(len(held), int(t["ci_resamples"]), int(t["ci_seed"]))
    level = float(t["ci_level"])
    ratio = lambda a, b: PC217.median_ratio_range(blk[a], blk[b], pd, md, level)  # noqa: E731

    def tree(a: str, b: str) -> Dict[str, Any]:
        per = [PC217.tree_cost_pct(float(sah[a][i].sum()), float(sah[b][i].sum())) for i in range(len(held))]
        return {"median_pct": PC217.median_of(per), "max_mesh_pct": float(np.max(per)), "per_mesh": dict(zip(held, per))}

    def worst_path(a: str) -> Dict[str, Any]:
        """The worst single path of an arm against the growth rule: percent worse, and which mesh and path."""
        pa, pg = sah[a].sum(axis=2), sah["growth"].sum(axis=2)
        pct = 100.0 * (pa / np.where(pg > 0, pg, np.nan) - 1.0)
        i, j = np.unravel_index(int(np.nanargmax(pct)), pct.shape)
        return {"pct": float(pct[i, j]), "mesh": held[int(i)], "path_index": int(j),
                "paths_over_limit": int((pct > float(CFG["pick_path_max_pct"])).sum())}

    notes: List[str] = []
    degenerate = [m for i, m in enumerate(held) if not roots["growth"][i].any()]
    short = sum(1 for m in held for r in data[m]["blocks_raw"] if float(r["block_ns_median"]) < float(t["block_min_ns"]))
    if short:
        notes.append(f"{short} timed blocks are shorter than {float(t['block_min_ns']) / 1e6:.0f} ms (a precision note, not a gate rule)")
    per_seed = {p: {"vs_growth": ratio(p, "growth"), "vs_engine": ratio(p, "baseline"), "tree_vs_growth": tree(p, "growth"),
                    "tree_vs_engine": tree(p, "baseline"), "worst_path": worst_path(p)} for p in pickers}
    worst = max(pickers, key=lambda p: per_seed[p]["vs_growth"]["median"])
    aa = ratio("baseline_twin", "baseline")
    top = lambda f: float(max(f(per_seed[p]) for p in pickers))  # noqa: E731
    stats = {
        "time_vs_growth_med": top(lambda s: s["vs_growth"]["median"]), "time_vs_growth_hi": top(lambda s: s["vs_growth"]["hi"]),
        "time_vs_engine_med": top(lambda s: s["vs_engine"]["median"]),
        "tree_vs_growth_med_pct": top(lambda s: s["tree_vs_growth"]["median_pct"]),
        "tree_vs_growth_max_mesh_pct": top(lambda s: s["tree_vs_growth"]["max_mesh_pct"]),
        "aa_ratio": aa["median"], "aa_half_width": aa["half_width"],
    }
    reported = [a for a in arms if a not in ("growth", "baseline_twin")]
    arm_table = {a: {"time_vs_growth": ratio(a, "growth"), "tree_vs_growth": tree(a, "growth"), "worst_path": worst_path(a),
                     "us_per_frame": float(blk[a].sum() / (blk[a].size * frames) / 1e3),
                     "rebuilt_nodes_per_frame": float(nodes[a].mean()), "rebuilt_subtrees_per_frame": float(roots[a].mean())}
                 for a in reported + ["growth"]}
    no_net_paths = {a: worst_path(a) for a in nonet}
    counters: Dict[str, Dict[str, float]] = {}
    for m in held:
        for r in F184.read_tool_csv(ctx.root / ctx.out["timed"][m]["totals"])[1]:
            if r["arm"] in ctx.out["net_arms"]:
                c = counters.setdefault(r["arm"], {k: 0.0 for k in NET_COLS})
                for k in NET_COLS:
                    c[k] += float(r[k])
    fallback: Dict[str, Dict[str, float]] = {}
    for m in held:
        for r in data[m]["fallback"]:
            f = fallback.setdefault(r["arm"], {"growth_rule_frames": 0.0, "safety_frames": 0.0, "safety_nodes": 0.0,
                                               "nonfinite_frames": 0.0, "nonfinite_nodes": 0.0, "paths_without_model": 0.0})
            for k in ("growth_rule_frames", "safety_frames", "safety_nodes", "nonfinite_frames", "nonfinite_nodes"):
                f[k] += float(r[k])
            f["paths_without_model"] += 0.0 if r["model_ok"] == "1" else 1.0
    no_model = {p: fallback.get(p, {}).get("paths_without_model", 0.0) for p in pickers}
    no_model = {p: v for p, v in no_model.items() if v > 0}
    if no_model:
        notes.append("a gated model ran the growth rule instead of its model on some held paths ("
                     + ", ".join(f"{p}: {v:.0f} paths" for p, v in no_model.items()) + "); the picker is not measured there")
    us = lambda a: arm_table[a]["us_per_frame"]  # noqa: E731
    span = us("growth") - us("perfect")
    gap_closed = (us("growth") - us(worst)) / span if span > 0 else float("nan")
    prof = [data[m]["prof"] for m in held]
    shown = ["baseline", "growth", worst, f"nonet_s{worst.split('_s', 1)[1]}", *ctx.out["other_arms"], "perfect"]
    breakdown = {a: _phase_table(prof, a, frames) for a in dict.fromkeys(shown)}
    diffs = {p: breakdown[worst]["per_frame_us"][p] - breakdown["growth"]["per_frame_us"][p] for p in (*PHASES, "rest")}
    part = max(diffs, key=lambda p: abs(diffs[p]))
    verb = "slower" if breakdown[worst]["total_per_frame_us"] > breakdown["growth"]["total_per_frame_us"] else "faster"
    sentence = (f"The picker with the net (worst model) is {verb} than the growth rule ({breakdown[worst]['total_per_frame_us']:.2f} against "
                f"{breakdown['growth']['total_per_frame_us']:.2f} us per frame in the profile pass). The part that decides is "
                f"{PHASE_LABELS[part]}: {breakdown[worst]['per_frame_us'][part]:.2f} against {breakdown['growth']['per_frame_us'][part]:.2f} us. "
                f"The net itself costs {breakdown[worst]['per_frame_us']['net']:.2f} us per frame ({100 * breakdown[worst]['share']['net']:.1f} %).")
    pb = breakdown[worst]["per_frame_us"]
    inside = {"inputs_us": pb["sah_terms"] + pb["features"], "model_us": pb["inference"], "net_us": pb["net"],
              "total_us": pb["sah_terms"] + pb["features"] + pb["inference"]}
    aa_ok = bool(abs(aa["median"] - 1.0) <= float(CFG["aa_ratio_max"]) and aa["half_width"] <= float(CFG["aa_half_width_max"]))
    scores = {"held": held, "frames": frames, "paths": paths, "net": ctx.out["net"], "worst_model": worst, "aa_ok": aa_ok,
              "gated_paths_without_model": no_model, "per_seed": per_seed, "aa": aa, "arms": arm_table, "no_net_worst_path": no_net_paths,
              "net_counters": counters, "fallback": fallback, "gap_closed": gap_closed, "breakdown": breakdown, "sentence": sentence,
              "inference_inside_frame": inside, "notes": notes, "degenerate": degenerate, "stats": stats}
    path = ctx.stage_dir / "scores.json"
    path.write_text(json.dumps(scores, indent=1, default=float), encoding="utf-8")
    (ctx.root / "stats.json").write_text(json.dumps(stats, indent=1, default=float), encoding="utf-8")
    for k, v in stats.items():
        ctx.metrics[k] = round(float(v), 9) if np.isfinite(v) else float("nan")
    if _full(ctx):
        if degenerate:
            raise Incomplete("INCOMPLETE: the growth rule (the reference) rebuilt no subtree on: " + ", ".join(degenerate))
        if no_model:
            raise Incomplete("INCOMPLETE: a gated model ran the growth rule instead of its model on held paths ("
                             + ", ".join(f"{p}: {v:.0f} paths" for p, v in no_model.items()) + "); the picker is not measured")
        if not aa_ok:
            raise Incomplete(f"INCOMPLETE: the A/A control failed: ratio {_f(aa['median'])}, half-width {_f(aa['half_width'])} "
                             f"(limits {100 * float(CFG['aa_ratio_max']):.1f} %). Scores kept in {_rel(ctx, path)}.")
    return {"scores": _rel(ctx, path), "stats": "stats.json"}


def body_summary(ctx: Context) -> Dict[str, Any]:
    """Reads stats.json, builds one row of four 0/1 legs and decides through GateSpec. The report leads with the deciding number.
    A quick run is always INCOMPLETE and prints no decision."""
    stats_path = ctx.root / "stats.json"
    if not stats_path.is_file() or "scores" not in ctx.out:
        raise Incomplete("INCOMPLETE: no stats.json; the score stage has not run")
    stats = json.loads(stats_path.read_text(encoding="utf-8"))
    sc = json.loads((ctx.root / ctx.out["scores"]).read_text(encoding="utf-8"))
    count = json.loads((ctx.root / ctx.out["count"]).read_text(encoding="utf-8"))
    inf = json.loads((ctx.root / ctx.out["inference"]).read_text(encoding="utf-8"))
    legs = GC.gate_legs(stats, tree_max_pct=TOL_MED, mesh_max_pct=TOL_MESH, aa_ratio_max=float(CFG["aa_ratio_max"]),
                        aa_half_max=float(CFG["aa_half_width_max"]))
    result = GATE_SPEC.evaluate([{"unit": "run", **legs}], expected=1)
    worst, held, net = sc["worst_model"], sc["held"], sc["net"]
    pct = lambda r: 100.0 * (1.0 - r)  # noqa: E731
    wp = sc["per_seed"][worst]["worst_path"]
    lines = [f"# {IDEA.name} - summary ({ctx.mode} run)", "",
             f"Deciding number: the picker's update time over the growth rule's, worst of {len(sc['per_seed'])} timed seed models, median over "
             f"{len(held)} fresh meshes: {_f(stats['time_vs_growth_med'])} ({abs(pct(stats['time_vs_growth_med'])):.1f} % {'faster' if stats['time_vs_growth_med'] < 1 else 'slower'}; the 95 % range "
             f"ends at {_f(stats['time_vs_growth_hi'])}; both must be below 1). Tree cost against the growth rule: "
             f"{stats['tree_vs_growth_med_pct']:+.2f} % at the median (limit {TOL_MED:g} %), {stats['tree_vs_growth_max_mesh_pct']:+.2f} % on "
             f"the worst mesh (limit {TOL_MESH:g} %). Worst single path of the worst model: {wp['pct']:+.2f} % ({wp['mesh']}, path "
             f"{wp['path_index']}).", "", f"gate: {GATE}", "", DECLARED, ""]
    not_judged = ("quick run: wiring only, 2 meshes of the quick seed, never a result" if ctx.mode == "quick"
                  else ("the A/A control is not met, so the timed numbers are not valid" if not legs["aa_control_ok"] else ""))
    if not_judged:
        lines += [f"Decision: not judged ({not_judged}).", ""]
        lines += [f"- {k}: wiring only, not judged (the value reads {'met' if legs[k] else 'not met'})" for k in CFG["gate_criteria"]]
    else:
        lines += [f"Decision: {result.verdict} ({result.detail}).", ""]
        lines += [f"- {k}: {'met' if legs[k] else 'not met'}" for k in CFG["gate_criteria"]]
    lines += ["", f"The net: M = {net['margin']:g}, K = {net['gap']}, R = {net['retries']}, picked in the count on idea 217's validation meshes "
              f"and paths by a rule fixed before the run: eligible when, on every one of the three seed models, the tree is at most "
              f"{CFG['pick_tolerance_median_pct']:g} % worse at the median and {CFG['pick_tolerance_mesh_pct']:g} % on the worst validation mesh "
              f"(idea 221's half tolerance) AND the worst single validation path is at most {CFG['pick_path_max_pct']:g} % worse than the growth "
              "rule's on that path (the main session's guard, not the owner's gate); among the eligible with a predicted net saving of at least 3 % (idea 221's go rule), those within half a point of the best saving are taken as equal (the validation paths may hold no poor rebuild, so the saving cannot tell the settings apart) and the most protective is picked: the smallest M, then the largest K (the one repair on record came 32 frames after the poor rebuild). "
              "Oracle ratio R* " + f"{float(CFG['r_star']):g}. A/A control (engine rule twice): ratio "
              f"{_f(stats['aa_ratio'])}, half-width {_f(stats['aa_half_width'])}.", "",
              "## Every arm on the held paths (time over the growth rule: median over meshes, 95 % range; tree against growth)", "",
              "| arm | time / growth | 95 % range | tree median | tree worst mesh | worst path | us per frame | rebuilt nodes per frame |",
              "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for a, v in sc["arms"].items():
        tv, tr = v["time_vs_growth"], v["tree_vs_growth"]
        lines.append(f"| {a} | {_f(tv['median'])} | {_f(tv['lo'])} to {_f(tv['hi'])} | {tr['median_pct']:+.2f} % | {tr['max_mesh_pct']:+.2f} % | "
                     f"{v['worst_path']['pct']:+.1f} % | {v['us_per_frame']:.2f} | {v['rebuilt_nodes_per_frame']:.2f} |")
    lines += ["", (f"Gap closed between the growth rule and the perfect picker: {100 * sc['gap_closed']:.0f} %."
                   if np.isfinite(sc["gap_closed"]) else "Gap closed: n/a (the perfect picker is not faster)."),
              "", "## Per model of the gated arm and per mesh (time over growth / tree against growth)", "",
              "| model arm | median time | range end | tree median | worst path | " + " | ".join(held) + " |",
              "|---|---:|---:|---:|---:|" + "---:|" * len(held)]
    for p, s in sc["per_seed"].items():
        cells = [f"{t:.3f} / {s['tree_vs_growth']['per_mesh'][m]:+.1f} %" for m, t in zip(held, s["vs_growth"]["per_mesh"])]
        lines.append(f"| {p}{' (worst)' if p == worst else ''} | {_f(s['vs_growth']['median'])} | {_f(s['vs_growth']['hi'])} | "
                     f"{s['tree_vs_growth']['median_pct']:+.2f} % | {s['worst_path']['pct']:+.1f} % | " + " | ".join(cells) + " |")
    lines += ["", "## Worst single path (percent worse than the growth rule's tree on that path): with the net and without it", "",
              "| arm | worst path | mesh | path index | paths over the guard |", "|---|---:|---|---:|---:|"]
    for p, s in sc["per_seed"].items():
        w = s["worst_path"]
        lines.append(f"| {p} (net) | {w['pct']:+.2f} % | {w['mesh']} | {w['path_index']} | {w['paths_over_limit']} |")
    for a, w in sc["no_net_worst_path"].items():
        lines.append(f"| {a} (no net) | {w['pct']:+.2f} % | {w['mesh']} | {w['path_index']} | {w['paths_over_limit']} |")
    lines += ["", "## The net's counters on the held paths (summed over meshes and paths; from the untimed replay)", "",
              "| arm | rebuilds checked | marked poor | retries | repaired | gave up |", "|---|---:|---:|---:|---:|---:|"]
    for a, c in sc["net_counters"].items():
        lines.append(f"| {a} | {c['net_checks']:.0f} | {c['net_poor']:.0f} | {c['net_retries']:.0f} | {c['net_repaired']:.0f} | {c['net_gave_up']:.0f} |")
    lines += ["", "## Time by part per frame (profile pass; microseconds and share of the arm's frame; `net` is its own part)", "",
              "| arm | " + " | ".join(PHASE_LABELS[p] for p in (*PHASES, "rest")) + " | total |", "|---|" + "---:|" * (len(PHASES) + 2)]
    for a, bd in sc["breakdown"].items():
        cells = [f"{bd['per_frame_us'][p]:.2f} ({100.0 * bd['share'][p]:.0f} %)" for p in (*PHASES, "rest")]
        lines.append(f"| {a} | " + " | ".join(cells) + f" | {bd['total_per_frame_us']:.2f} |")
    ins = sc["inference_inside_frame"]
    lines += ["", sc["sentence"], "", "## Inference (reported; the picker's answer is used on the CPU, inside the frame)", "",
              f"- CPU, inside the frame (profile pass, worst model): inputs {ins['inputs_us']:.2f} us + model {ins['model_us']:.2f} us = "
              f"{ins['total_us']:.2f} us per frame; the net's SAH reads {ins['net_us']:.2f} us per frame on top. No separate cost limit; "
              "everything is inside the timed number.", "", "| arm | CPU inputs, us | CPU model p50 | p95 | p99 |", "|---|---:|---:|---:|---:|"]
    for name, c in inf["cpu"].items():
        lines.append(f"| {name} | {c['inputs']:.2f} | {c['p50']:.2f} | {c['p95']:.2f} | {c['p99']:.2f} |")
    lines += ["", "GPU numbers, QUOTED from idea 217's record (" + inf["gpu_source"] + "), not measured here:", "",
              "| family | GPU batch 1 p50, us | p95 | p99 | batched, us per frame |", "|---|---:|---:|---:|---:|"]
    for fam, q in inf["gpu_quoted"].items():
        lines.append(f"| {fam} | {q['batch1_p50_us']:.0f} | {q['batch1_p95_us']:.0f} | {q['batch1_p99_us']:.0f} | {q['batched_us_per_frame']:.3f} |")
    lines += ["", PC217.gpu_round_trip_sentence([q["batch1_p50_us"] for q in inf["gpu_quoted"].values()], sc["arms"]["growth"]["us_per_frame"]),
              "", "## Eligibility table of the count (validation meshes and paths; worst seed model of each column)", "",
              "| M | K | R | eligible | tree median | tree worst mesh | worst path | checks | poor | retries | repaired | gave up | predicted net saving |",
              "|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in count["rows"]:
        n = r["net"]
        lines.append(f"| {r['margin']:g} | {r['gap']} | {r['retries']} | {'yes' if r['eligible'] else 'no'} | {r['tree_median_pct']:+.2f} % | "
                     f"{r['tree_max_mesh_pct']:+.2f} % | {r['worst_path_pct']:+.2f} % | {n['net_checks']:.0f} | {n['net_poor']:.0f} | "
                     f"{n['net_retries']:.0f} | {n['net_repaired']:.0f} | {n['net_gave_up']:.0f} | {100 * r['net_saving']:.2f} % |")
    lines += ["", "## Fallbacks on the held paths (frames, summed over meshes and paths)", ""]
    for a, f in sc["fallback"].items():
        lines.append(f"- {a}: safety rule {f['safety_frames']:.0f} frames ({f['safety_nodes']:.0f} nodes); non-finite score "
                     f"{f['nonfinite_frames']:.0f} frames; growth rule for the whole arm {f['growth_rule_frames']:.0f} frames")
    lines += ["", "## Notes", ""] + [f"- {x}" for x in (sc["notes"] + count["notes"] or ["none"])]
    lines += ["", "## Real time per stage (seconds)", "", "| stage | seconds |", "|---|---:|"]
    lines += [f"| {k[len('seconds_'):]} | {v} |" for k, v in ctx.out.items() if k.startswith("seconds_")]
    lines += ["", "## Not verified", "",
              "- Rays: none are traced. The tree cost (SAH sum) stands in for traversal cost, as in ideas 205, 214, 217 and 221.",
              "- Drift only, synthetic translation; T100k meshes only; larger meshes not run.",
              "- The held meshes are new groupings of idea 89's closed meshes (new seeds), not new source models.",
              "- The picker's models are idea 217's, fitted on all calibration meshes; nothing is refitted here. (M, K) was picked on the "
              "validation meshes, which those models saw; that is why the pick uses half the tolerance.",
              "- The path guard (10 %) is the main session's, not the owner's gate.",
              "- The net counters come from the untimed replay of the held paths, not from the timed blocks.",
              "- The count's predicted net saving is a model from idea 214's part times; it does not include the net's SAH reads.",
              "- The profile pass adds one clock read per timed part; its numbers run slightly high.",
              "- GPU inference is quoted from idea 217's record, not re-measured.", "- No picture is produced, so there are no screenshots.", ""]
    report = ctx.stage_dir / "summary.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:3]))
    if ctx.mode == "quick":
        raise Incomplete("quick run: wiring only, never a verdict")
    if not_judged:
        raise Incomplete("INCOMPLETE: not judged: " + not_judged)
    return ctx.decide_gate(result, report=str(report.relative_to(ctx.root).as_posix()), note=DECLARED)


def _stage(name: str, body: Callable[[Context], Dict[str, Any]], doc: str) -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        limit = float(CFG["stage_limits"][name]["timeout_s"])
        DEADLINE["t"] = time.time() + limit
        t0 = time.time()
        out = dict(run_timed(name, lambda: body(ctx), limit))
        out[f"seconds_{name}"] = round(time.time() - t0, 1)  # the real time of this stage, for the summary
        return out
    return Stage(name, fn, doc)


STAGES = [
    _stage("source", body_source, "pins, the tool, the seeds and path ids (none used by ideas 217 or 221), the stage limits"),
    _stage("meshes", body_meshes, "fresh held meshes through idea 205's draw, check and preparation"),
    _stage("motion", body_motion, "idea 214 drift paths for the fresh meshes (held ids 162 to 177)"),
    _stage("count", body_count, "the 9 (M, K) settings replayed on idea 217's validation meshes and paths; the pick rule"),
    _stage("inference", body_inference, "CPU inference per call; GPU quoted from idea 217"),
    _stage("timing", body_timing, "the timed run on the held paths of the fresh meshes"),
    _stage("score", body_score, "medians, ranges, A/A, tree costs, worst paths, net counters, time by part into stats.json"),
    _stage("summary", body_summary, "gate C with four legs (GateSpec), summary.md"),
]

# a raised time limit keeps finished stages: the stage limits and any "_" key stay out of the resume fingerprint
_FP_CFG = {k: v for k, v in CFG.items() if k != "stage_limits" and not str(k).startswith("_")}
PARAMS = Params(common=dict(config=_FP_CFG, seeds=[int(s) for s in SEEDS]),
                full=dict(frames=int(CFG["frames"]), paths=len(_path_ids(SimpleNamespace(mode="full", p={}), "held")),
                          meshes=int(CFG["mesh_sources"]["held_mesh_count"]), repeats=int(CFG["timing"]["repeats"])),
                quick=dict(frames=int(CFG["quick"]["frames"]), paths=int(CFG["quick"]["paths"]),
                           meshes=int(CFG["quick"]["meshes"]), repeats=int(CFG["quick"]["repeats"])))

# Timed on the hardware: count and inference (native cost of the models), timing (the gate).
PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC, timed_stages=["count", "inference", "timing"])

if __name__ == "__main__":
    PIPE.main()
