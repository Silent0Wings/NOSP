"""
Idea 142 - idea 46's regret selector read against the best single structure, with an abstain rule for unseen
directions and a baked lookup table, declared on the shared pipeline engine.
Plan: .ignore/implementation/plan_selection_regret_vs_single.md (owner request, 2026-11-16).

Idea 46 asked "does a regret loss beat cross-entropy" and lost by 0.15-0.24 %, while both losses beat the single
structure by about 5.5 % on interleaved views and gained nothing on unseen directions. Here the selector, its losses,
its training and its folds are idea 46's own code and config, loaded by path. What is new:

  01_poses     idea 46's stage: nosp_datagen --dump-poses, 1000 directions x 6 shells
  02_select    idea 46's stage: nosp_structsel, every entrant per pose -> .nospstruct sidecar
  03_precheck  view-dependence index and the cost weights (idea 46's rule)
  04_train     idea 46's stage: CE and regret arms per seed x split -> ONNX
  05_score     one batched ORT call per graph; three policies (network only, abstain to the best single, abstain to
               the local single); both baselines; the share of each path
  06_bake      the shipped policy at every direction-cell x shell centre (one batched call) -> the O(1) table, scored
  07_timing    idea 141's C++ tool: network per view (1, 4, 8 threads), batched network, table lookup; the counted ratio
  08_summary   gate_summary.md: the gate against the best single (decides), idea 46's original gate (a reading),
               the counted lines

Every cost is measured (rule 9): choices are looked up in the sidecar. Gate: owner proposal accepted, item 64
(owner_decisions item 64, 2026-11-16): the shipped policy against the best single structure of the training views.
Idea 46's original gate is printed beside it as a reported reading and decides nothing.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_shared = _playground / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))
# Appended, not inserted: idea 46's folder holds a run_flow.py too, and this idea's own must win.
_host_scripts = _playground / "46_per_view_selection_regret_loss" / "scripts"
if str(_host_scripts) not in sys.path:
    sys.path.append(str(_host_scripts))

import flow_common as fc  # type: ignore # noqa: E402
import numpy as np  # noqa: E402
import predict_onnx as po  # type: ignore # noqa: E402
import regret_vs_single_core as Q  # noqa: E402
import selector_core as C  # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, GateFailed, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402


def _load_by_path(name: str, path: Path) -> Any:
    """One file of another idea under a private module name (registered before it runs: dataclasses need it)."""
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, str(path))
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return module


H = _load_by_path("x142_idea46_run_flow", _host_scripts / "run_flow.py")  # idea 46's stages, unchanged
D = _load_by_path("x142_idea141_decision_timing",
                  _playground / "141_selection_calibrated_fallback" / "scripts" / "decision_timing.py")

CONFIG = IDEA / "configs" / "selector.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
SPLITS: Tuple[str, ...] = tuple(H.SPLITS)   # idea 46's folds
NET_ARMS: Tuple[str, ...] = tuple(H.ARMS)   # ("ce", "regret"), idea 46's arms
SHIPPED_NET = CFG["shipped_net_arm"]
SHIPPED = CFG["shipped_policy"]
GATE_BOUNDS = CFG["gate"]["max_ratio_vs_best_single"]
ORIGINAL_GATE = CFG["original_gate"]
THREADS: Tuple[int, ...] = tuple(int(t) for t in CFG["timing"]["threads"])
PRICES = fc.OUTPUT / CFG["timing"]["prices"]["idea"] / CFG["timing"]["prices"]["verdict"]
PIN_RE = re.compile(r"^(|[0-9a-f]{64})$")

GATE = ("for every seed x split: pooled shipped-policy cost / pooled cost of the best single structure of the "
        "training views, on the held-out views, <= 0.985 on interleaved and <= 1.0 on cap_holdout")

ORIGINAL_GATE_TEXT = ("for every seed x split: pooled regret-arm cost / pooled global-best cost on the held-out views "
                      "<= 0.985, and pooled regret-arm cost / pooled CE-arm cost <= 1.0")  # idea 46's, reported only

GATE_SPEC = GateSpec(
    quantifier="every", unit="seed x split",
    # The limit differs per split (CFG gate.max_ratio_vs_best_single), so the row carries ratio - limit.
    criteria=(Criterion("excess_vs_best_single_limit", "<=", 0.0),),
    quantifier_phrase="for every seed x split:",
    min_units=6, model_scored=True, min_seeds_full=3,
    baseline_nested=True,  # the best single is one of the entrants the policy can choose on every view
    baseline="the best single structure of the training views: the entrant with the lowest pooled cost on the "
             "training fold, scored on the same held-out views",
    notes="gate: owner proposal accepted, item 64 (owner_decisions item 64, 2026-11-16). excess_vs_best_single_limit "
          "= shipped policy / best single of the training views minus the split's limit (0.985 interleaved, 1.0 "
          "cap_holdout). Regret vs CE is reported only; idea 46's original gate is printed as a reading")

DECLARED = ("gate: owner proposal accepted, item 64 (owner_decisions item 64, 2026-11-16); idea 46's original gate is "
            "a reported reading and decides nothing")
EXPECTED_CT, EXPECTED_CI = 1.0, 1.2
WEIGHT_TOL = 1e-6


# -- helpers --------------------------------------------------------------------------------

def pinned_files() -> Tuple[str, ...]:
    return tuple(CFG["pins"])


def pinned_sha256() -> Dict[str, str]:
    """sha256 of every pinned file that exists, hashed into Params: the flow hash does not cover another idea's
    files, so a change to any of them must re-run this flow. A file not there yet (the unbuilt tool) is 'absent'."""
    out = {}
    for rel in pinned_files():
        path = fc.REPO / rel
        out[rel] = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "absent"
    return out


def check_pins(pins: Mapping[str, str], actual: Mapping[str, str]) -> None:
    """Every pin is empty (not yet fixed) or 64 lowercase hex. A filled pin must match its file."""
    for rel, value in pins.items():
        if not PIN_RE.match(str(value)):
            raise fc.StepFailed(f"config pin {rel!r} is not empty and not a 64-character sha256")
        if value and actual.get(rel) != value:
            raise fc.StepFailed(f"{rel}: sha256 {actual.get(rel)}, pinned {value}")


def check_config(cfg: Mapping[str, Any], shells: int) -> None:
    if cfg["shipped_policy"] not in Q.POLICIES:
        raise ValueError(f"shipped_policy {cfg['shipped_policy']!r} is not one of {Q.POLICIES}")
    if cfg["shipped_net_arm"] != "regret":
        raise ValueError("the gate reads the regret arm, as idea 46's did: the shipped network arm is the regret arm")
    if int(cfg["baked_table"]["bands"]) != int(shells):
        raise ValueError(f"the baked table has {cfg['baked_table']['bands']} bands for {shells} shells: one band per "
                         "shell, so a key centre is a pose the selector was trained near")
    if set(cfg["gate"]["max_ratio_vs_best_single"]) != set(SPLITS):
        raise ValueError("the gate needs one limit per split")


def _load(ctx: Context):
    try:
        poses = C.read_poses(Path(ctx.out["poses"]))
        table = C.read_cost_table(Path(ctx.out["sidecar"]))
        C.pair_checked(poses, table)
    except ValueError as exc:
        raise fc.StepFailed(str(exc)) from exc
    return poses, table


def _split(poses: C.Poses, name: str):
    try:
        return C.split_views(poses, name, **H.CFG["splits"][name])
    except ValueError as exc:
        raise fc.StepFailed(str(exc)) from exc


def _require_onnxruntime() -> None:
    try:
        import onnxruntime  # noqa: F401
    except ImportError:
        raise Incomplete("onnxruntime is not installed in the flow interpreter; the deployed model cannot be run "
                         "(rule 9: no stand-in predictions)")


def _selector(ctx: Context, split: str, seed: Any, arm: str, sidecar_sha: str) -> C.OnnxSelector:
    """The graph that runs is the exported file, and it must name this flow's sidecar."""
    onnx = Path(ctx.out["models"][split][str(seed)][arm])
    if po.train_dataset_sha(onnx) != sidecar_sha:
        raise fc.StepFailed(f"{onnx} was not trained on {ctx.out['sidecar']}")
    return C.OnnxSelector(onnx)


def batched_choices(selector: Any, encoded: np.ndarray, entrants: int) -> np.ndarray:
    """(N,) the selector's pick of every row from ONE call (never a loop of single rows)."""
    logits = np.asarray(selector(np.ascontiguousarray(encoded, np.float32)))
    if logits.shape != (len(encoded), entrants) or not np.all(np.isfinite(logits)):
        raise ValueError(f"selector returned logits of shape {logits.shape}, or non-finite ones")
    return np.argmax(logits, axis=1).astype(np.int64)


def fold_context(poses: C.Poses, table: C.CostTable, train: np.ndarray) -> Dict[str, Any]:
    """What the policy may know: read from the training rows only."""
    return {"single": Q.best_single(table.costs, train),
            "threshold_deg": Q.abstain_threshold_deg(poses.directions[train], float(CFG["abstain"]["angle_factor"])),
            "train_directions": poses.directions[train], "train_shells": poses.shells[train],
            "train_costs": table.costs[train]}


def run_policy(policy: str, net_choices: np.ndarray, directions: np.ndarray, shells: np.ndarray,
               fold: Mapping[str, Any]) -> Tuple[np.ndarray, np.ndarray]:
    """(picks, sources) of `policy` on the given poses, from the network's batched picks and the fold's context."""
    abstain = Q.abstain_mask(directions, fold["train_directions"], fold["threshold_deg"])
    local = Q.local_single(directions, shells, fold["train_directions"], fold["train_shells"], fold["train_costs"],
                           int(CFG["abstain"]["local_directions"]), fold["single"])
    return Q.policy_picks(policy, net_choices, abstain, fold["single"], local)


def timing_arms(threads: Sequence[int]) -> List[Tuple[str, str]]:
    """The tool's arms: the network per view and batched at each thread count, the table lookup, the constant."""
    arms = [(f"net_t{t}", D.arm_spec("net", t)) for t in threads]
    arms += [(f"netbatch_t{t}", D.arm_spec("netbatch", t)) for t in threads]
    return arms + [("table", D.arm_spec("table")), ("single", D.arm_spec("single"))]


def counted_lines(scored: Mapping[str, np.ndarray], summary: Mapping[str, Mapping[str, Any]], threads: Sequence[int],
                  prices: Optional[np.ndarray]) -> Dict[str, Any]:
    """Per path, the measured decision time per view and, when idea 55's prices exist, "walk + decision vs the best
    single with no decision". `scored` holds the per-view costs and picks of the exact policy and of the baked table."""
    net = D.fastest_arm(summary, [f"net_t{t}" for t in threads])
    batch = D.fastest_arm(summary, [f"netbatch_t{t}" for t in threads])
    paths = {"network_per_view": (net, "policy"), "network_batched": (batch, "policy"), "baked_table": ("table", "baked")}
    out: Dict[str, Any] = {"picked": {"network_per_view": net, "network_batched": batch},
                           "single_ns_per_view": float(summary["single"]["median_ns_per_view"]), "paths": {}}
    for name, (arm, which) in paths.items():
        ns = float(summary[arm]["median_ns_per_view"])
        entry: Dict[str, Any] = {"arm": arm, "decision_ns_per_view": ns}
        if prices is not None:
            entry.update(D.counted_ratio(scored[f"{which}_cost"], scored[f"{which}_picks"], scored["single_cost"],
                                         int(scored["single"]), prices, ns))
        out["paths"][name] = entry
    return out


def _finite_metric(ctx: Context, key: str, value: float, digits: int = 5) -> None:
    if value is not None and math.isfinite(value):  # an unmeasured value stays out of verdict.json
        ctx.metrics[key] = round(float(value), digits)


def _fmt(value: Any, digits: int = 5) -> str:
    return "n/a" if value is None or not math.isfinite(float(value)) else f"{float(value):.{digits}f}"


def _write_choices(path: Path, table: C.CostTable, rows: np.ndarray, picks: np.ndarray, sources: np.ndarray,
                   costs: np.ndarray, *, onnx: Path, model_sha: str, sidecar_sha: str) -> po.PredictionProvenance:
    """The shipped policy's choice per view, in the fingerprint style of predict_onnx's CSV contract."""
    lines = ["# nosp_structure_choices v1", "# mode=structure_choice", f"# train_dataset_sha256={sidecar_sha}",
             f"# eval_dataset_sha256={sidecar_sha}", f"# model_sha256={model_sha}", "viewId,entrant,source,measuredCost"]
    for view, pick, source, cost in zip(rows, picks, sources, costs):
        lines.append(f"{int(view)},{table.entrants[int(pick)]},{source},{float(cost):.17g}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return po.PredictionProvenance(csv=str(path), onnx=str(onnx), mode="structure_choice", rows=len(rows),
                                   model_sha256=model_sha, train_dataset_sha256=sidecar_sha, eval_dataset_sha256=sidecar_sha)


def _public(scored: Mapping[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in scored.items() if k not in ("chosen_costs", "single_costs")}


# -- stages ---------------------------------------------------------------------------------

def precheck_stage() -> Stage:
    """Rule 4 and the pins. Idea 46's threshold: below it no selector is opened (a quick run only reports it)."""
    def fn(ctx: Context):
        check_pins(CFG["pins"], ctx.p["pinned_sha256"])
        poses, table = _load(ctx)
        try:
            check_config(CFG, len(np.unique(poses.shells)))
        except ValueError as exc:
            raise fc.StepFailed(str(exc)) from exc
        if abs(table.traversal_cost - EXPECTED_CT) > WEIGHT_TOL or abs(table.intersection_cost - EXPECTED_CI) > WEIGHT_TOL:
            raise fc.StepFailed(f"sidecar measured with Ct {table.traversal_cost}, Ci {table.intersection_cost}; "
                                f"every arm must use Ct {EXPECTED_CT}, Ci {EXPECTED_CI}")
        vdi, threshold = table.view_dependence_index, CFG["precheck_min_view_dependence"]
        ctx.metrics["view_dependence_index"] = round(vdi, 4)
        _finite_metric(ctx, "oracle_gain_pct", table.oracle_gain_pct, 3)
        if vdi < threshold and ctx.p["precheck_stops"]:
            raise GateFailed(f"nothing to learn: view-dependence index {vdi:.4f} < {threshold}, so no selector is "
                             f"opened; {DECLARED}", {"view_dependence_index": round(vdi, 4)})
        return {"global_best": table.global_best}
    return Stage("precheck", fn, f"pins, cost weights, view-dependence index >= {CFG['precheck_min_view_dependence']} (rule 4)")


def score_stage() -> Stage:
    """Every arm, policy and baseline reads the same sidecar on the same held-out views. One ORT call per graph."""
    def fn(ctx: Context):
        _require_onnxruntime()
        poses, table = _load(ctx)
        encoded = C.encode_poses(poses)
        sidecar_sha = po.sha256_file(Path(ctx.out["sidecar"]))
        results: Dict[str, Any] = {}
        folds: Dict[str, Any] = {}
        provenance = []
        for split in SPLITS:
            train, held = _split(poses, split)
            fold = fold_context(poses, table, train)
            abstain = Q.abstain_mask(poses.directions[held], fold["train_directions"], fold["threshold_deg"])
            folds[split] = {**H.fold_baselines(table, train, held), "best_single": table.entrants[fold["single"]],
                            "abstain_threshold_deg": fold["threshold_deg"], "abstain_share": float(abstain.mean()),
                            "heldout_nearest_training_deg_median": float(np.median(
                                Q.nearest_angle_deg(poses.directions[held], Q.distinct_directions(fold["train_directions"]))))}
            for seed in ctx.p["seeds"]:
                unit: Dict[str, Any] = {}
                arrays: Dict[str, np.ndarray] = {"heldout": held, "single": np.int64(fold["single"])}
                for arm in NET_ARMS:
                    selector = _selector(ctx, split, seed, arm, sidecar_sha)
                    choices = batched_choices(selector, encoded[held], len(table.entrants))
                    unit[arm] = {"winner_accuracy": float(np.mean(choices == table.winner[held])), "policies": {}}
                    for policy in Q.POLICIES:
                        picks, sources = run_policy(policy, choices, poses.directions[held], poses.shells[held], fold)
                        scored = Q.score(picks, table.costs[held], fold["single"], table.global_best_costs[held])
                        unit[arm]["policies"][policy] = {**_public(scored), "shares": Q.shares(sources)}
                        if policy == SHIPPED:
                            unit[arm].update(unit[arm]["policies"][policy])
                            if arm == SHIPPED_NET:
                                arrays.update({"policy_cost": scored["chosen_costs"], "policy_picks": picks,
                                               "single_cost": scored["single_costs"]})
                                prov = _write_choices(ctx.stage_dir / f"{split}_seed{seed}.csv", table, held, picks, sources,
                                                      scored["chosen_costs"], onnx=selector.path,
                                                      model_sha=selector.sha256, sidecar_sha=sidecar_sha)
                                provenance.append(prov.__dict__)
                np.savez(ctx.stage_dir / f"{split}_seed{seed}.npz", **arrays)
                results.setdefault(split, {})[str(seed)] = unit
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps({"folds": folds, "results": results}, indent=2), encoding="utf-8")
        return {"scores": str(path), "score_dir": str(ctx.stage_dir), "prediction_provenance": provenance}
    return Stage("score", fn, "one batched ORT call per graph; three policies, both baselines, the share of each path")


def bake_stage() -> Stage:
    """The shipped policy at every key centre, from ONE batched call per unit: the table a frame looks up."""
    def fn(ctx: Context):
        _require_onnxruntime()
        poses, table = _load(ctx)
        sidecar_sha = po.sha256_file(Path(ctx.out["sidecar"]))
        log_radii = np.log(poses.radii)
        shell_logs = np.array([log_radii[poses.shells == s].mean() for s in np.unique(poses.shells)])
        per_side, bands = int(CFG["baked_table"]["cells_per_side"]), int(CFG["baked_table"]["bands"])
        edges = D.band_edges(shell_logs, bands)
        centre_dirs, centre_logs = D.key_centres(per_side, edges, shell_logs)
        centre_shells = D.band_index(centre_logs, edges)  # one band per shell (check_config), so the band is the shell
        baked: Dict[str, Any] = {}
        for split in SPLITS:
            train, held = _split(poses, split)
            fold = fold_context(poses, table, train)
            for seed in ctx.p["seeds"]:
                selector = _selector(ctx, split, seed, SHIPPED_NET, sidecar_sha)
                choices = batched_choices(selector, D.encode_f32(centre_dirs, centre_logs), len(table.entrants))
                picks, sources = run_policy(SHIPPED, choices, centre_dirs, centre_shells, fold)
                grid = D.GridTable(per_side, edges, Q.baked_entries(picks, sources))
                file = ctx.stage_dir / f"{split}_seed{seed}.table"
                D.write_grid_table(file, grid)
                answers, hit = D.lookup(grid, poses.directions[held], log_radii[held], fold["single"])
                scored = Q.score(answers, table.costs[held], fold["single"], table.global_best_costs[held])
                np.savez(ctx.stage_dir / f"{split}_seed{seed}.npz", baked_cost=scored["chosen_costs"], baked_picks=answers)
                baked.setdefault(split, {})[str(seed)] = {**_public(scored), **Q.table_usage(grid.entries, hit),
                                                          "table": str(file), "bytes": file.stat().st_size}
        path = ctx.stage_dir / "baked.json"
        path.write_text(json.dumps({"cells_per_side": per_side, "bands": bands, "units": baked}, indent=2), encoding="utf-8")
        return {"baked": str(path), "bake_dir": str(ctx.stage_dir)}
    return Stage("bake", fn, "the shipped policy at every direction-cell x shell centre (one batched call) -> the O(1) table")


def timing_stage() -> Stage:
    """Idea 141's tool on the held-out views of every unit. A missing tool is INCOMPLETE, never a number."""
    def fn(ctx: Context):
        exe = D.tool_path(fc.REPO)
        if not exe.is_file():
            raise Incomplete(f"{D.TOOL_REL} is not built (playground/141_selection_calibrated_fallback/cpp/build_tool.bat); "
                             "the decision time cannot be counted, and no number stands in for it (rule 9)")
        poses, table = _load(ctx)
        log_radii = np.log(poses.radii)
        prices = D.unit_prices(PRICES, table.entrants, CFG["timing"]["prices"]["key_format"])
        baked = json.loads(Path(ctx.out["baked"]).read_text(encoding="utf-8"))["units"]
        timing: Dict[str, Any] = {}
        for split in SPLITS:
            for seed in ctx.p["seeds"]:
                tag = f"{split}_seed{seed}"
                scored = {**dict(np.load(Path(ctx.out["score_dir"]) / f"{tag}.npz")),
                          **dict(np.load(Path(ctx.out["bake_dir"]) / f"{tag}.npz"))}
                held, single = scored["heldout"], int(scored["single"])
                pose_file = ctx.stage_dir / f"{tag}_poses.f32"
                rows = D.write_poses_f32(pose_file, poses.directions[held], log_radii[held])
                prefix = ctx.stage_dir / tag
                onnx = Path(ctx.out["models"][split][str(seed)][SHIPPED_NET])
                table_file = Path(baked[split][str(seed)]["table"])
                fc.run(D.timing_command(exe, poses=pose_file, rows=rows, arms=timing_arms(THREADS), out_prefix=prefix,
                                        onnx=onnx, out_dim=len(table.entrants), in_name=C.INPUT_NAME,
                                        out_name=C.OUTPUT_NAME, table=table_file, fallback=single,
                                        warmup=int(CFG["timing"]["warmup"]), repeats=int(ctx.p["timing_repeats"]),
                                        inner=int(CFG["timing"]["inner"]), order_seed=int(CFG["timing"]["order_seed"])),
                       log=ctx.stage_dir / f"{tag}_tool.log")
                summary = D.read_summary(Path(f"{prefix}_summary.csv"))
                phases = D.read_phases(Path(f"{prefix}_phases.csv"))
                # Parity: the table arm must equal the Python lookup on the same float32 poses, bit for bit.
                want, _ = D.lookup(D.read_grid_table(table_file), *D.poses_from_f32(pose_file), single)
                got = D.read_answers(prefix, "table", rows)
                if not np.array_equal(got, want):
                    raise fc.StepFailed(f"{tag}: the tool's table answers differ from the Python lookup on "
                                        f"{int((got != want).sum())} of {rows} views")
                selector = C.OnnxSelector(onnx)
                net_python = batched_choices(selector, D.encode_f32(poses.directions[held], log_radii[held]), len(table.entrants))
                net_arms = [name for name, spec in timing_arms(THREADS) if spec.startswith("net")]
                entry = counted_lines(scored, summary, THREADS, prices)
                entry["net_answer_mismatches"] = {a: int((D.read_answers(prefix, a, rows) != net_python).sum()) for a in net_arms}
                entry["f32_views_in_another_cell"] = int((want != scored["baked_picks"]).sum())
                entry["phase_shares"] = {arm: D.phase_shares(row) for arm, row in phases.items()}
                entry["summary"] = {arm: {k: row[k] for k in ("kind", "threads", "median_ns_per_view", "p10_ns_per_view",
                                                               "p90_ns_per_view")} for arm, row in summary.items()}
                timing.setdefault(split, {})[str(seed)] = entry
        path = ctx.stage_dir / "timing.json"
        path.write_text(json.dumps({"priced": prices is not None, "prices_from": str(PRICES), "units": timing}, indent=2),
                        encoding="utf-8")
        return {"timing": str(path)}
    return Stage("timing", fn, "idea 141's tool: network per view (1/4/8 threads), batched, table lookup; the counted ratio")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        data = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        results, folds = data["results"], data["folds"]
        baked = json.loads(Path(ctx.out["baked"]).read_text(encoding="utf-8"))
        timing = json.loads(Path(ctx.out["timing"]).read_text(encoding="utf-8"))
        seeds = list(ctx.p["seeds"])
        rows = Q.gate_rows(results, SPLITS, seeds, GATE_BOUNDS, net_arm=SHIPPED_NET)
        result = GATE_SPEC.evaluate(rows, expected=len(SPLITS) * len(seeds))
        reading = Q.original_reading(results, SPLITS, seeds, ORIGINAL_GATE, net_arm=SHIPPED_NET)
        prop = {r["unit"]: r for r in rows}                 # the deciding rows
        by_unit = {r["unit"]: r for r in reading["rows"]}   # idea 46's original gate, reported

        gate_lines, policy_lines, share_lines, time_lines, bake_lines = [], [], [], [], []
        for split in SPLITS:
            for seed in seeds:
                tag, unit = f"{split}_seed{seed}", results[split][str(seed)]
                ship, ce, row, pr = unit[SHIPPED_NET], unit["ce"], by_unit[f"{split}/{seed}"], prop[f"{split}/{seed}"]
                _finite_metric(ctx, f"ratio_vs_global_best_{tag}", row["ratio_vs_global_best"])
                _finite_metric(ctx, f"ratio_vs_ce_{tag}", row["ratio_vs_ce"])
                _finite_metric(ctx, f"ratio_vs_best_single_{tag}", ship["ratio_vs_best_single"])
                ctx.metrics[f"unmeasured_choices_{tag}"] = float(ship["unmeasured_choices"] + ce["unmeasured_choices"])
                gate_lines.append(f"| {split} | {seed} | {_fmt(ship['ratio_vs_best_single'])} | {pr['bound']:g} | "
                                  f"{'pass' if pr['ok'] else 'fail'} | {_fmt(row['ratio_vs_global_best'])} | "
                                  f"{_fmt(row['ratio_vs_ce'])} | {'ok' if row['ok'] else 'no'} | "
                                  f"{_fmt(ship['oracle_vs_best_single'])} | {_fmt(ship['best_single_vs_global_best'])} | "
                                  f"{ship['unmeasured_choices']} / {ce['unmeasured_choices']} |")
                for arm in NET_ARMS:
                    cells = " | ".join(f"{_fmt(unit[arm]['policies'][p]['ratio_vs_best_single'])} / "
                                       f"{_fmt(unit[arm]['policies'][p]['ratio_vs_global_best'])}" for p in Q.POLICIES)
                    policy_lines.append(f"| {split} | {seed} | {arm} | {cells} |")
                shares = ship["shares"]
                for name in Q.SOURCES:
                    ctx.metrics[f"share_{name}_{tag}"] = round(shares[name], 4)
                share_lines.append(f"| {split} | {seed} | " + " | ".join(f"{shares[n]:.3f}" for n in Q.SOURCES) + " |")
                b = baked["units"][split][str(seed)]
                _finite_metric(ctx, f"baked_ratio_vs_best_single_{tag}", b["ratio_vs_best_single"])
                bake_lines.append(f"| {split} | {seed} | {_fmt(b['ratio_vs_best_single'])} | {_fmt(b['ratio_vs_global_best'])} | "
                                  f"{b['keys_with_answer']} of {b['keys']} | {b['share_table']:.3f} | {b['share_best_single']:.3f} | "
                                  f"{b['bytes']} |")
                t = timing["units"][split][str(seed)]
                for name, path in t["paths"].items():
                    us = path["decision_ns_per_view"] / 1e3
                    ctx.metrics[f"decision_us_{name}_{tag}"] = round(us, 4)
                    _finite_metric(ctx, f"counted_ratio_{name}_{tag}", path.get("counted_ratio", math.nan))
                    time_lines.append(f"| {split} | {seed} | {name} | `{path['arm']}` | {us:.3f} | "
                                      f"{_fmt(path.get('walk_ratio', math.nan))} | {_fmt(path.get('counted_ratio', math.nan))} | "
                                      f"{_fmt(path.get('decision_share', math.nan), 4)} |")
        ctx.metrics["original_gate_units_ok"] = float(reading["passed"])

        fold_lines = [f"| {split} | {f['train_views']} | {f['heldout_views']} | `{f['best_single']}` | "
                      f"{f['abstain_threshold_deg']:.2f} | {f['heldout_nearest_training_deg_median']:.2f} | {f['abstain_share']:.3f} |"
                      for split, f in folds.items()]
        priced = ("Walk times use idea 55's recorded ms per composite unit per structure (measured on the bunny)."
                  if timing["priced"] else
                  "**Not priced:** idea 55 has no recorded time per unit for every entrant, so only the decision time is shown.")
        lines = [f"# {ctx.idea.name} - gate summary ({ctx.mode} run)", "",
                 f"sidecar: `{ctx.out['sidecar']}`  ", f"seeds: {seeds}, splits: {list(SPLITS)}, epochs: {ctx.p['epochs']}  ",
                 f"shipped: the `{SHIPPED_NET}` network under the `{SHIPPED}` policy  ",
                 f"global best (idea 14's definition, whole sidecar): `{ctx.out['global_best']}`  ",
                 f"gate: {GATE}  ", f"{DECLARED}.", "",
                 f"**Verdict: {result.verdict} - {result.passed}/{result.total} seed x split units pass**", "",
                 f"**Original gate reading (idea 46's, not the verdict):** {reading['would_be']}, "
                 f"{reading['passed']}/{reading['total']} units ({ORIGINAL_GATE_TEXT}).", "",
                 "| split | seed | shipped policy / best single (gated) | limit | gate | regret / global best (original) | "
                 "regret / CE (original, reported) | original | per-view ceiling / best single | best single / global best | "
                 "unmeasured regret / CE |",
                 "|---|---:|---:|---:|---|---:|---:|---|---:|---:|---:|", *gate_lines, "",
                 "Only the first ratio decides, against its split's limit. Both networks run under the same policy, so "
                 "regret / CE compares the losses; it is reported. The best single is chosen on the training views; the "
                 "global best reads the whole sidecar.", "",
                 "## Counted beside the gate: walk + decision per view against the best single (no decision)", "",
                 priced + " The decision time is the tool's median ns per view. The network lines count the inference "
                 "only: the angle test of the exact policy is not timed, so they are a lower bound. The baked table is the "
                 "shipped runtime path and its line is complete. These lines do not decide.", "",
                 "| split | seed | path | arm picked by measurement | decision us per view | walk ratio | counted ratio | decision share |",
                 "|---|---:|---|---|---:|---:|---:|---:|", *time_lines, "",
                 "## Baked table (reported): the shipped policy looked up in O(1)", "",
                 f"{baked['cells_per_side']} cells per side x {baked['bands']} bands. Each entry is the shipped policy at the "
                 "key's centre, from one batched call.", "",
                 "| split | seed | table / best single | table / global best | keys with an answer | share served by the table | "
                 "share best single | bytes |", "|---|---:|---:|---:|---:|---:|---:|---:|", *bake_lines, "",
                 "## Policies (reported): ratio to the best single / to the global best", "",
                 "| split | seed | network | " + " | ".join(Q.POLICIES) + " |", "|---|---:|---|" + "---:|" * len(Q.POLICIES),
                 *policy_lines, "",
                 "## Share of each path under the shipped policy", "",
                 "| split | seed | " + " | ".join(Q.SOURCES) + " |", "|---|---:|" + "---:|" * len(Q.SOURCES), *share_lines, "",
                 "## Folds and the abstain rule", "",
                 "The threshold is a factor x the median spacing of the training directions. No held-out cost enters it.", "",
                 "| split | train views | held-out views | best single (training) | abstain threshold deg | "
                 "held-out median angle to training deg | held-out share that abstains |",
                 "|---|---:|---:|---|---:|---:|---:|", *fold_lines, "",
                 "## What this does not say", "",
                 "- The memory and one-time build of keeping every entrant resident are not counted.",
                 "- Counted costs flatter the uniform grid: its time per unit is higher (idea 55). Read the walk ratio.",
                 "- On cap_holdout the best single of the training views can be a poor structure for the unseen cap, so "
                 "its limit of 1.0 is a do-no-harm test, not a claim of a gain there.",
                 "- Idea 46's original gate is a reading here. It does not decide (owner_decisions item 64).", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", fn, "gate_summary.md: the gate against the best single (decides), idea 46's original gate (a reading), the counted lines")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        # The configs and the pinned hashes are parameters, so a change to any of them re-runs the flow.
        common=dict(shells="0.4,0.6,1,2,4,8", datagen_seed=1337, seeds=[1337, 7, 42], config=CFG, host_config=H.CFG,
                    pinned_sha256=pinned_sha256()),
        # Directions, shells, rays and epochs are idea 46's. Quick keeps a multiple of the interleave modulus.
        full=dict(views=int(CFG["run_options"]["views_full"]), rays=64, epochs=60, precheck_stops=True,
                  timing_repeats=int(CFG["timing"]["repeats"])),
        quick=dict(views=int(CFG["run_options"]["views_quick"]), rays=16, seeds=[1337, 7], epochs=2, precheck_stops=False,
                   timing_repeats=int(CFG["timing"]["quick_repeats"])),
    ),
    stages=[H.poses_stage(), H.select_stage(), precheck_stage(), H.train_models(), score_stage(), bake_stage(),
            timing_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
