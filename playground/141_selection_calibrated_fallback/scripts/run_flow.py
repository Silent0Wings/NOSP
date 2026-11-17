"""
Idea 141 - idea 40's selector with a calibrated confidence and a fallback chain that is always feasible, on the shared
pipeline engine. Plan: .ignore/implementation/plan_selection_calibrated_fallback.md (2026-11-16, owner request).

Idea 40's network alone was 5.6 % cheaper than the global best on interleaved views, but its confidence thresholds,
tuned to a precision target, were infeasible on 5 of 6 units, so the policy fell back to one structure everywhere.
Here the confidence is calibrated (one temperature per unit), the trust rule is cost-aware, and every tier's threshold
is the one with the lowest measured cost on the calibration fold, "never" included. The chain is
network -> kNN -> table -> best single, and the share of every path is reported.

    pins         the config pins: empty or a matching sha256
    poses        idea 40's stage: nosp_datagen --dump-poses, idea 14's orbit
    select       idea 40's stage: nosp_structsel -> .nospstruct sidecar
    train        idea 40's stage: idea 46's CE selector per seed x split, on the training fold -> ONNX
    calibrate    temperature, regret matrix, kNN index, table tier and the three thresholds, on the calibration fold
    score        the chain on held-out views (one batched network call), the path shares, the baked table arm
    timing       nosp_x141_decision_timing: network (1, 4, 8 threads; per view and batched), kNN, table, baked table
    summary      gate_summary.md: the gate, the counted ratio beside it, the original gate reading; decides (GateSpec)

Every cost is measured (rule 9): a choice is scored by looking up what nosp_structsel measured for it. Gate: owner
proposal accepted, item 64 (2026-11-16); idea 40's gate is printed beside it as the original gate reading. Nothing here
draws a random number.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_shared = _playground / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

import calibrated_policy as CP  # noqa: E402
import decision_timing as D  # noqa: E402
import flow_common as fc  # type: ignore # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CONFIG = IDEA / "configs" / "calibrated_fallback.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))

# Idea 40's flow, loaded by path under a private name: its poses, select and train stages, its folds, its selector
# loader and its choices writer are used as they are, so the selector and the folds are idea 40's by construction.
H = D.load_by_path("x141_idea40_run_flow", fc.REPO / CFG["host"]["run_flow"])
P40 = H.P        # idea 40's fallback_policy: three_folds, default_entrant, pinned_sha256
C = H.C          # idea 46's selector_core
po = H.po        # _shared/predict_onnx
SPLITS: Tuple[str, ...] = tuple(H.SPLITS)
K = int(H.K)
PIN_RE = re.compile(r"^(|[0-9a-f]{64})$")
TIMING = CFG["timing"]
THREADS: Tuple[int, ...] = tuple(int(t) for t in TIMING["threads"])
PRICES = fc.OUTPUT / TIMING["prices"]["idea"] / TIMING["prices"]["verdict"]

GATE = ("for every seed x split: a unit with headroom (per-view oracle cost / global-best cost on its held-out views <= 0.985) "
        "needs pooled policy cost / pooled global-best cost <= 0.985 and pooled policy cost / pooled selector-only cost <= 1.002; "
        "a unit without headroom needs pooled policy cost / pooled global-best cost <= 1.005 and pooled policy cost / pooled "
        "selector-only cost <= 1.0 (do no harm)")

RULE = CFG["gate_rule"]          # the deciding limits (owner proposal accepted, item 64)
ORIGINAL = CFG["original_gate"]  # idea 40's gate: a reported reading, never the verdict

GATE_SPEC = GateSpec(
    quantifier="every", unit="seed x split",
    # The limits differ per unit (headroom or not), so each criterion is on the unit's ratio minus its own limit.
    criteria=(Criterion("excess_vs_global_best_limit", "<=", 0.0),
              Criterion("excess_vs_selector_limit", "<=", 0.0),),
    quantifier_phrase="for every seed x split:",
    min_units=6, model_scored=True, min_seeds_full=3,
    baseline_nested=True,  # the global best is one of the entrants the policy can choose on every view
    baseline="global best entrant: idea 14's definition, Ok on every view with the lowest mean composite over the "
             "whole sidecar (idea 40's baseline), and the selector alone",
    notes="gate: owner proposal accepted, item 64 (owner_decisions item 64, 2026-11-16); the policy is the calibrated "
          "chain network -> kNN -> table -> best single; pooled measured sidecar cost of its choices over the held-out "
          "views; excess = ratio minus the unit's limit (config gate_rule); idea 40's original gate is printed beside "
          "the verdict as a reported reading")

DECLARED = ("gate: owner proposal accepted, item 64 (owner_decisions item 64, 2026-11-16); idea 40's original gate is a "
            "reported reading and decides nothing")


# -- helpers ----------------------------------------------------------------------------

def own_pins() -> Dict[str, str]:
    """sha256 of every file named in the config pins ("absent" when it does not exist yet, e.g. the unbuilt tool).
    Hashed into Params, so a change to any of them re-runs the flow."""
    out = {}
    for name in CFG["pins"]:
        path = fc.REPO / name
        out[name] = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "absent"
    return out


def check_pins() -> None:
    """Every pin is empty (not yet filled) or 64 lowercase hex, and a filled pin must match its file."""
    for name, value in CFG["pins"].items():
        if not PIN_RE.match(str(value)):
            raise fc.StepFailed(f"config pin {name!r} is not empty and not a 64-character sha256")
        if value:
            path = fc.REPO / name
            if not path.is_file():
                raise Incomplete(f"pin set but {name} is missing")
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest != value:
                raise fc.StepFailed(f"{name}: sha256 {digest}, pinned {value}")


def grids() -> Dict[str, List[float]]:
    """The config grids, with null read as 'any distance' (infinity)."""
    g = CFG["grids"]
    return {"table_min_views": [float(v) for v in g["table_min_views"]],
            "knn_min_margin": [float(v) for v in g["knn_min_margin"]],
            "knn_max_dist": [math.inf if v is None else float(v) for v in g["knn_max_dist"]],
            "net_min_gain": [float(v) for v in g["net_min_gain"]]}


def shell_log_radii(poses: Any) -> np.ndarray:
    """(shells,) mean log radius of each shell, ascending."""
    return np.array([float(np.log(poses.radii[poses.shells == s]).mean()) for s in np.unique(poses.shells)])


def prepare(poses: Any, table: Any, folds: Any, logits: np.ndarray) -> Dict[str, Any]:
    """Everything the chain needs for one seed x split, from the training fold only (plus the best single, which also
    reads the calibration fold, as idea 40's default entrant does). `logits` is the network's output for every view,
    from one batched call."""
    entrants = len(table.entrants)
    # The float32 encoding widened to double: exactly the values the timing tool reads, so the policy scored here and
    # the tool's lookups agree on every view (no view changes cell through rounding).
    encoded = C.encode_poses(poses).astype(np.float64)
    dirs, log_r = encoded[:, :3], encoded[:, 3]
    edges = D.band_edges(shell_log_radii(poses), int(CFG["table"]["bands"]))
    per_side = int(CFG["table"]["cells_per_side"])
    keys = D.grid_keys(dirs, log_r, per_side, edges)
    key_count = D.FACES * per_side * per_side * (len(edges) + 1)
    answers, counts = CP.fit_key_answers(table.costs[folds.train], keys[folds.train], key_count)
    voters = folds.train[table.winner[folds.train] >= 0]
    if len(voters) < K:
        raise fc.StepFailed(f"{len(voters)} training views have a winner; the kNN tier needs at least {K}")
    return {"entrants": entrants, "encoded": encoded, "dirs": dirs, "log_r": log_r, "logits": np.asarray(logits, np.float64),
            "per_side": per_side, "edges": edges, "keys": keys, "answers": answers, "counts": counts,
            "voters": voters, "median_kth": CP.median_kth_distance(encoded[voters], K),
            "matrix": CP.regret_matrix(table.costs[folds.train], table.winner[folds.train], entrants),
            "best_single": P40.default_entrant(table, np.concatenate([folds.train, folds.calibration])),
            "train_views_without_winner": int(len(folds.train) - len(voters))}


def signals_for(unit: Mapping[str, Any], table: Any, rows: np.ndarray, temperature: float) -> CP.Signals:
    """The chain's inputs for the views `rows`: one kNN batch, the calibrated network output, the table keys."""
    knn = CP.knn_batch(unit["encoded"][unit["voters"]], table.winner[unit["voters"]], unit["encoded"][rows], K,
                       unit["entrants"], unit["median_kth"])
    return CP.build_signals(unit["logits"][rows], temperature, unit["matrix"], knn, unit["answers"], unit["counts"],
                            unit["keys"][rows])


def batched_logits(selector: Any, encoded: np.ndarray, entrants: int) -> np.ndarray:
    """One network call over all the given views. Refuses a wrong shape or a non-finite value."""
    logits = np.asarray(selector(np.ascontiguousarray(encoded, np.float32)))
    if logits.shape != (len(encoded), entrants) or not np.isfinite(logits).all():
        raise fc.StepFailed(f"selector returned logits of shape {logits.shape}, or non-finite ones")
    return logits


def bake_table(unit: Mapping[str, Any], table: Any, poses: Any, selector: Any, temperature: float,
               thresholds: CP.Thresholds) -> D.GridTable:
    """The whole chain evaluated at every key centre of the baked table (one batched network call, one kNN batch),
    so the per-view path is one lookup. Every entry is an answer: the chain always ends at the best single."""
    baked = CFG["baked_table"]
    shells = shell_log_radii(poses)
    edges = D.band_edges(shells, int(baked["bands"]))
    directions, log_r = D.key_centres(int(baked["cells_per_side"]), edges, shells)
    encoded = D.encode_f32(directions, log_r).astype(np.float64)
    logits = batched_logits(selector, encoded, unit["entrants"])
    knn = CP.knn_batch(unit["encoded"][unit["voters"]], table.winner[unit["voters"]], encoded, K, unit["entrants"],
                       unit["median_kth"])
    keys = D.grid_keys(directions, log_r, unit["per_side"], unit["edges"])
    sig = CP.build_signals(logits, temperature, unit["matrix"], knn, unit["answers"], unit["counts"], keys)
    picks, _ = CP.chain(sig, thresholds, unit["best_single"])
    return D.GridTable(int(baked["cells_per_side"]), edges, picks.astype(np.int32))


def reliability(logits: np.ndarray, winners: np.ndarray, temperature: float, iso: Tuple[np.ndarray, np.ndarray]) -> Dict[str, float]:
    """How well each confidence predicts 'the pick is the measured winner' on the given views: ECE before and after
    the temperature, and the Brier score of the raw, temperature-scaled and isotonic-mapped confidence."""
    keep = np.asarray(winners) != C.NO_WINNER
    if not keep.any():
        return {}
    raw = CP.softmax(logits[keep], 1.0)
    cal = CP.softmax(logits[keep], temperature)
    hit = (raw.argmax(axis=1) == np.asarray(winners)[keep]).astype(np.float64)
    bins = int(CFG["calibration"]["ece_bins"])
    return {"ece_raw": CP.expected_calibration_error(raw, np.asarray(winners)[keep], bins),
            "ece_temperature": CP.expected_calibration_error(cal, np.asarray(winners)[keep], bins),
            "brier_raw": CP.brier(raw.max(axis=1), hit), "brier_temperature": CP.brier(cal.max(axis=1), hit),
            "brier_isotonic": CP.brier(CP.isotonic_apply(iso[0], iso[1], cal.max(axis=1)), hit)}


def _finite(v: Any) -> bool:
    return isinstance(v, (int, float)) and math.isfinite(float(v))


def _fmt(value: Any, digits: int = 5) -> str:
    return f"{float(value):.{digits}f}" if _finite(value) else "n/a"


def _threshold_text(t: Mapping[str, Optional[float]]) -> str:
    table = "never" if t["table_min_views"] is None else f">= {t['table_min_views']:g} views"
    if t["knn_min_margin"] is None:
        knn = "never"
    else:
        knn = f"margin >= {t['knn_min_margin']:g}, dist <= " + ("any" if t["knn_max_dist"] is None else f"{t['knn_max_dist']:g}")
    net = "never" if t["net_min_gain"] is None else f"gain >= {t['net_min_gain']:g}"
    return f"table {table}; kNN {knn}; network {net}"


def _load(ctx: Context) -> Tuple[Any, Any]:
    return H._load(ctx)


# -- stages -----------------------------------------------------------------------------

def pins_stage() -> Stage:
    def fn(ctx: Context):
        check_pins()
        ctx.metrics["pins_filled"] = float(sum(1 for v in CFG["pins"].values() if v))
        return {"pins_checked": True}
    return Stage("pins", fn, "the config pins: each empty or a sha256 that matches its file")


def calibrate_stage() -> Stage:
    """Reads the training and calibration folds' costs and no held-out cost."""
    def fn(ctx: Context):
        H._require_onnxruntime()
        poses, table = _load(ctx)
        cal = CFG["calibration"]
        grid = CP.temperature_grid(float(cal["temperature_low"]), float(cal["temperature_high"]), int(cal["temperature_steps"]))
        fitted: Dict[str, Any] = {}
        for split in SPLITS:
            folds = H._folds(poses, split)
            for seed in ctx.p["seeds"]:
                selector = H._selector(ctx, split, seed)
                unit = prepare(poses, table, folds, batched_logits(selector, C.encode_poses(poses), len(table.entrants)))
                rows = folds.calibration
                temp = CP.fit_temperature(unit["logits"][rows], table.winner[rows], grid)
                keep = table.winner[rows] != C.NO_WINNER
                cal_probs = CP.softmax(unit["logits"][rows][keep], temp["temperature"])
                hit = (cal_probs.argmax(axis=1) == table.winner[rows][keep]).astype(np.float64)
                iso = CP.isotonic_fit(cal_probs.max(axis=1), hit) if keep.any() else (np.array([1.0]), np.array([0.0]))
                report = CP.fit_thresholds(signals_for(unit, table, rows, temp["temperature"]), table.costs[rows],
                                           unit["best_single"], grids())
                entry = {"k": K, "best_single": int(unit["best_single"]), "best_single_name": table.entrants[unit["best_single"]],
                         "temperature": temp, "isotonic": {"edges": iso[0].tolist(), "values": iso[1].tolist()},
                         "reliability_calibration": reliability(unit["logits"][rows], table.winner[rows], temp["temperature"], iso),
                         "train_views": int(len(folds.train)), "calibration_views": int(len(rows)),
                         "train_views_without_winner": unit["train_views_without_winner"],
                         "table_keys": int(len(unit["answers"])), "table_keys_with_views": int((unit["counts"] > 0).sum()),
                         "fit": report}
                print(f"{split} seed {seed}: T {temp['temperature']:.3f}, {_threshold_text(report['thresholds'])}, calibration "
                      f"cost {report['cost_chain']:.1f} vs best single {report['cost_best_single']:.1f}", flush=True)
                fitted.setdefault(split, {})[str(seed)] = entry
        path = ctx.stage_dir / "calibration.json"
        path.write_text(json.dumps(fitted, indent=2), encoding="utf-8")
        return {"calibration": str(path)}
    return Stage("calibrate", fn, "temperature, regret matrix, kNN index, table tier and thresholds on the calibration fold")


def score_stage() -> Stage:
    """Policy, selector and baselines read the same sidecar on the same held-out views. Thresholds, temperature,
    index and table come from the earlier folds. Also writes the files the timing stage hands to the tool."""
    def fn(ctx: Context):
        H._require_onnxruntime()
        poses, table = _load(ctx)
        fitted = json.loads(Path(ctx.out["calibration"]).read_text(encoding="utf-8"))
        sidecar_sha = po.sha256_file(Path(ctx.out["sidecar"]))
        results: Dict[str, Any] = {}
        files: Dict[str, Any] = {}
        provenance = []
        for split in SPLITS:
            folds = H._folds(poses, split)
            rows = folds.test
            for seed in ctx.p["seeds"]:
                entry = fitted[split][str(seed)]
                tag = f"{split}_seed{seed}"
                selector = H._selector(ctx, split, seed)
                unit = prepare(poses, table, folds, batched_logits(selector, C.encode_poses(poses), len(table.entrants)))
                if unit["best_single"] != entry["best_single"]:
                    raise fc.StepFailed(f"{tag}: the best single changed between calibrate and score")
                temperature = float(entry["temperature"]["temperature"])
                thresholds = CP.thresholds_from_json(entry["fit"]["thresholds"])
                picks, source = CP.chain(signals_for(unit, table, rows, temperature), thresholds, unit["best_single"])
                selector_picks = unit["logits"][rows].argmax(axis=1)
                scored = CP.score(picks, source, table.costs[rows], table.global_best_costs[rows], selector_picks,
                                  unit["best_single"], poses.shells[rows])
                prov = H._write_choices(ctx.stage_dir / f"{tag}.csv", table, rows, scored, onnx=selector.path,
                                        model_sha=selector.sha256, train_sha=sidecar_sha, eval_sha=sidecar_sha)
                provenance.append(prov.__dict__)

                # The baked table: the chain at every key centre, served by a lookup. Reported, not gated.
                baked = bake_table(unit, table, poses, selector, temperature, thresholds)
                baked_picks, _ = D.lookup(baked, unit["dirs"][rows], unit["log_r"][rows], unit["best_single"])
                baked_cost = table.costs[rows, baked_picks]
                keep = {k: v for k, v in scored.items() if k not in ("entrants", "sources", "chosen_costs")}
                keep["baked"] = {"keys": int(len(baked.entries)),
                                 "ratio_vs_global_best": CP._ratio(CP._mean(baked_cost), scored["pooled_global_best"]),
                                 "ratio_vs_chain": CP._ratio(CP._mean(baked_cost), scored["pooled_cost"]),
                                 "ratio_vs_best_single": CP._ratio(CP._mean(baked_cost), scored["pooled_best_single"]),
                                 "agreement_with_chain": float((baked_picks == picks).mean()),
                                 "unmeasured_choices": int((~np.isfinite(baked_cost)).sum())}
                iso = (np.array(entry["isotonic"]["edges"]), np.array(entry["isotonic"]["values"]))
                keep["reliability_heldout"] = reliability(unit["logits"][rows], table.winner[rows], temperature, iso)
                results.setdefault(split, {})[str(seed)] = keep

                # Inputs of the timing tool, and the per-view values the counted ratio needs.
                base = ctx.stage_dir / tag
                D.write_poses_f32(Path(f"{base}_poses.f32"), unit["dirs"][rows], unit["log_r"][rows])
                keys_p, labels_p, knn_rows = D.write_knn_files(base, unit["encoded"][unit["voters"]], table.winner[unit["voters"]])
                tier = D.GridTable(unit["per_side"], unit["edges"],
                                   CP.table_entries(unit["answers"], unit["counts"], thresholds.table_min_views))
                D.write_grid_table(Path(f"{base}_tier.table"), tier)
                D.write_grid_table(Path(f"{base}_baked.table"), baked)
                np.savez(f"{base}_views.npz", rows=rows, picks=picks, chosen=scored["chosen_costs"], baked_picks=baked_picks,
                         baked_cost=baked_cost, single_cost=table.costs[rows, unit["best_single"]],
                         selector_picks=selector_picks)
                files[tag] = {"poses": f"{base}_poses.f32", "rows": int(len(rows)), "knn_keys": str(keys_p),
                              "knn_labels": str(labels_p), "knn_rows": knn_rows, "tier_table": f"{base}_tier.table",
                              "baked_table": f"{base}_baked.table", "views": f"{base}_views.npz", "onnx": str(selector.path),
                              "temperature": temperature, "best_single": int(unit["best_single"])}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps({"results": results, "files": files, "entrants": list(table.entrants)}, indent=2), encoding="utf-8")
        return {"scores": str(path), "prediction_provenance": provenance}
    return Stage("score", fn, "the chain on held-out views -> measured cost, the share of each path, the baked table arm")


def timing_arms() -> List[Tuple[str, str]]:
    """The arms of the main tool call: the network per view and batched at each thread count, the kNN vote, the
    table tier and the constant."""
    arms = [(f"net_t{t}", D.arm_spec("net", t)) for t in THREADS]
    arms += [(f"netbatch_t{t}", D.arm_spec("netbatch", t)) for t in THREADS]
    return arms + [("knn", D.arm_spec("knn", K)), ("table", D.arm_spec("table")), ("single", D.arm_spec("single"))]


def counted_lines(views: Mapping[str, np.ndarray], best_single: int, entrants: Sequence[str], decision_ns: Mapping[str, float],
                  single_ns: float, prices: Optional[np.ndarray]) -> Dict[str, Any]:
    """"Learned + decision vs the best single", in time, for the exact chain and the baked table. None when idea 55
    has no recorded time per unit for every entrant."""
    if prices is None:
        return {"available": False, "reason": "idea 55 has no recorded time per composite unit for every entrant"}
    out: Dict[str, Any] = {"available": True}
    for name, picks, cost in (("chain", views["picks"], views["chosen"]), ("baked", views["baked_picks"], views["baked_cost"])):
        if not np.isfinite(cost).all():
            out[name] = {"available": False, "reason": "a choice has no measured cost"}
            continue
        out[name] = D.counted_ratio(cost, picks, views["single_cost"], best_single, prices, decision_ns[name], single_ns)
    return out


def timing_stage() -> Stage:
    """Native timing of every way of deciding, on the held-out views of each unit. CPU only. The tool's answers are
    checked against the Python policy's parts on the same float32 inputs."""
    def fn(ctx: Context):
        exe = D.tool_path(fc.REPO)
        if not exe.is_file():
            raise Incomplete(f"{D.TOOL_REL} is not built (playground/141_selection_calibrated_fallback/cpp/build_tool.bat); "
                             "the decision time is not measured, so no counted ratio exists")
        data = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        entrants = data["entrants"]
        prices = D.unit_prices(PRICES, entrants, TIMING["prices"]["key_format"])
        repeats = int(ctx.p["timing_repeats"])
        out: Dict[str, Any] = {}
        for tag, f in data["files"].items():
            rows = int(f["rows"])
            common = dict(poses=Path(f["poses"]), rows=rows, fallback=int(f["best_single"]), warmup=int(TIMING["warmup"]),
                          repeats=repeats, inner=int(TIMING["inner"]), order_seed=int(TIMING["order_seed"]))
            main_prefix = ctx.stage_dir / f"{tag}_main"
            fc.run(D.timing_command(exe, arms=timing_arms(), out_prefix=main_prefix, onnx=Path(f["onnx"]),
                                    out_dim=len(entrants), temperature=float(f["temperature"]),
                                    knn=(Path(f["knn_keys"]), Path(f["knn_labels"]), int(f["knn_rows"])),
                                    table=Path(f["tier_table"]), **common), log=ctx.stage_dir / f"{tag}_main.log")
            baked_prefix = ctx.stage_dir / f"{tag}_baked"
            fc.run(D.timing_command(exe, arms=[("baked", D.arm_spec("table")), ("single", D.arm_spec("single"))],
                                    out_prefix=baked_prefix, table=Path(f["baked_table"]), **common),
                   log=ctx.stage_dir / f"{tag}_baked.log")
            summary = D.read_summary(Path(f"{main_prefix}_summary.csv"))
            phases = D.read_phases(Path(f"{main_prefix}_phases.csv"))
            baked_summary = D.read_summary(Path(f"{baked_prefix}_summary.csv"))

            # Parity: the tool's answers against the Python parts, on the same float32 values.
            directions, log_r = D.poses_from_f32(Path(f["poses"]))
            views = dict(np.load(f["views"]))
            want_tier, _ = D.lookup(D.read_grid_table(Path(f["tier_table"])), directions, log_r, int(f["best_single"]))
            want_baked, _ = D.lookup(D.read_grid_table(Path(f["baked_table"])), directions, log_r, int(f["best_single"]))
            keys = np.frombuffer(Path(f["knn_keys"]).read_bytes(), "<f4").reshape(-1, 4)
            labels = np.frombuffer(Path(f["knn_labels"]).read_bytes(), "<i4")
            want_knn = D.knn_vote(keys, labels, D.encode_f32(directions, log_r), K)
            for arm, prefix, want in (("table", main_prefix, want_tier), ("knn", main_prefix, want_knn),
                                      ("baked", baked_prefix, want_baked)):
                got = D.read_answers(prefix, arm, rows)
                if not np.array_equal(got, want):
                    raise fc.StepFailed(f"{tag}: the tool's {arm} answers differ from the Python ones on "
                                        f"{int((got != want).sum())} of {rows} views")
            net_mismatch = {name: int((D.read_answers(main_prefix, name, rows) != views["selector_picks"]).sum())
                            for name, spec in timing_arms() if spec.startswith("net")}

            per_view = D.fastest_arm(summary, [f"net_t{t}" for t in THREADS])
            batched = D.fastest_arm(summary, [f"netbatch_t{t}" for t in THREADS])
            decision = {"chain": CP.composed_decision_ns(summary, [per_view, "knn", "table"]),
                        "baked": float(baked_summary["baked"]["median_ns_per_view"])}
            single_ns = float(summary["single"]["median_ns_per_view"])
            out[tag] = {"ns_per_view": {a: float(r["median_ns_per_view"]) for a, r in summary.items()},
                        "baked_ns_per_view": decision["baked"], "baked_single_ns_per_view": float(baked_summary["single"]["median_ns_per_view"]),
                        "threads_picked_per_view": int(summary[per_view]["threads"]), "threads_picked_batched": int(summary[batched]["threads"]),
                        "arm_per_view": per_view, "arm_batched": batched, "chain_decision_ns": decision["chain"],
                        "phase_shares": {a: D.phase_shares(r) for a, r in phases.items()},
                        "net_answers_differing_from_python": net_mismatch,
                        "counted": counted_lines(views, int(f["best_single"]), entrants, decision, single_ns, prices)}
            print(f"{tag}: network {summary[per_view]['median_ns_per_view']:.0f} ns/view at {summary[per_view]['threads']:.0f} "
                  f"thread(s), batched {summary[batched]['median_ns_per_view']:.0f}, kNN {summary['knn']['median_ns_per_view']:.0f}, "
                  f"table {summary['table']['median_ns_per_view']:.0f}, baked {decision['baked']:.0f}", flush=True)
        path = ctx.stage_dir / "timing.json"
        path.write_text(json.dumps(out, indent=2), encoding="utf-8")
        return {"timing": str(path)}
    return Stage("timing", fn, "nosp_x141_decision_timing: network (threads 1, 4, 8), kNN, table, baked table; counted ratio")


def summary_lines(ctx_mode: str, idea: str, results: Mapping[str, Any], fitted: Mapping[str, Any], timing: Mapping[str, Any],
                  seeds: Sequence[Any], verdict_text: str, rows: Sequence[Mapping[str, Any]], original: Mapping[str, Any],
                  pins: Mapping[str, str]) -> List[str]:
    """gate_summary.md. Pure: every number comes from the three stage files."""
    gate, calib, baked, shells, timed, counted = [], [], [], [], [], []
    for split in SPLITS:
        for seed in seeds:
            u, f, tag = results[split][str(seed)], fitted[split][str(seed)], f"{split}_seed{seed}"
            share = {name: u["paths"][name]["share"] for name in CP.SOURCES}
            gate.append(f"| {split} | {seed} | {_fmt(u['ratio_vs_global_best'])} | {_fmt(u['ratio_vs_selector'])} | "
                        f"{_fmt(u['selector_ratio_vs_global_best'])} | {_fmt(u['oracle_vs_global_best'])} | "
                        f"{_fmt(u['ratio_vs_best_single'])} | " + " | ".join(f"{share[n]:.3f}" for n in CP.SOURCES)
                        + f" | {u['unmeasured_choices']} |")
            rc, rh, fit = f["reliability_calibration"], u["reliability_heldout"], f["fit"]
            calib.append(f"| {split} | {seed} | `{f['best_single_name']}` | {_fmt(f['temperature']['temperature'], 3)} | "
                         f"{_fmt(f['temperature']['nll_before'], 4)} -> {_fmt(f['temperature']['nll_after'], 4)} | "
                         f"{_fmt(rc.get('ece_raw'), 4)} -> {_fmt(rc.get('ece_temperature'), 4)} | "
                         f"{_fmt(rh.get('ece_raw'), 4)} -> {_fmt(rh.get('ece_temperature'), 4)} | "
                         f"{_fmt(rh.get('brier_raw'), 4)} / {_fmt(rh.get('brier_temperature'), 4)} / {_fmt(rh.get('brier_isotonic'), 4)} | "
                         f"{_threshold_text(fit['thresholds'])} | {_fmt(fit['cost_chain'] / fit['cost_best_single'] if fit['cost_best_single'] else None)} |")
            b = u["baked"]
            baked.append(f"| {split} | {seed} | {b['keys']} | {_fmt(b['ratio_vs_global_best'])} | {_fmt(b['ratio_vs_chain'])} | "
                         f"{_fmt(b['ratio_vs_best_single'])} | {b['agreement_with_chain']:.3f} | {b['unmeasured_choices']} |")
            for shell, s in u["per_shell"].items():
                shells.append(f"| {split} | {seed} | {shell} | {s['views']} | {_fmt(s['ratio_vs_global_best'])} | "
                              f"{_fmt(s['ratio_vs_selector'])} | {_fmt(s['oracle_vs_global_best'])} |")
            t = timing.get(tag)
            if t is None:
                continue
            ns = t["ns_per_view"]
            timed.append(f"| {split} | {seed} | " + " | ".join(f"{ns[f'net_t{th}']:.0f}" for th in THREADS) + " | "
                         + " | ".join(f"{ns[f'netbatch_t{th}']:.0f}" for th in THREADS)
                         + f" | {t['threads_picked_per_view']} / {t['threads_picked_batched']} | {ns['knn']:.0f} | {ns['table']:.0f} | "
                         f"{t['baked_ns_per_view']:.0f} | {ns['single']:.0f} | {t['chain_decision_ns']:.0f} | "
                         f"{sum(t['net_answers_differing_from_python'].values())} |")
            c = t["counted"]
            if not c.get("available"):
                counted.append(f"| {split} | {seed} | not available: {c.get('reason', 'no prices')} | | | | | |")
                continue
            for name in ("chain", "baked"):
                r = c[name]
                if "counted_ratio" not in r:
                    counted.append(f"| {split} | {seed} | {name} | not available: {r.get('reason')} | | | | |")
                    continue
                counted.append(f"| {split} | {seed} | {name} | {_fmt(r['walk_ratio'])} | **{_fmt(r['counted_ratio'])}** | "
                               f"{r['decision_us_per_view']:.3f} | {r['walk_us_per_view']:.1f} | {100.0 * r['decision_share']:.3f} % |")
    thread_cols = " | ".join(f"net {t}T" for t in THREADS) + " | " + " | ".join(f"batched {t}T" for t in THREADS)
    lines = [f"# {idea} - gate summary ({ctx_mode} run)", "", f"gate: {GATE}  ", f"{DECLARED}.", "", verdict_text, "",
             "| split | seed | policy / global best | policy / selector | selector / global best | oracle / global best | "
             "policy / best single | " + " | ".join(f"share {n}" for n in CP.SOURCES) + " | unmeasured choices |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|", *gate, "",
             "The first two ratios decide, each against its unit's own limit (next table but two). The four shares are the paths of the chain on the held-out views and sum "
             "to 1. A choice with no measured cost makes its pooled cost NaN, and that unit fails.", "",
             "## Inference counted (reported beside the gate, not gated)", "",
             "(walk + decision) / (best single's walk + the constant's decision), in time. Each view's counted cost is "
             "priced at its structure's recorded time per unit (idea 55, bunny); the decision time is measured by "
             "`nosp_x141_decision_timing`. `chain` evaluates every tier per view, so its decision time is the sum of the "
             "measured network, kNN and table medians (a composed value); `baked` is one measured table lookup.", "",
             "| split | seed | path | walk ratio | counted ratio | decision us / view | walk us / view | decision share |",
             "|---|---:|---|---:|---:|---:|---:|---:|",
             *(counted or ["| - | - | not measured: the timing stage has no result | | | | | |"]), "",
             "## Decision time (ns per view, median of the rounds)", "",
             f"| split | seed | {thread_cols} | threads picked (per view / batched) | kNN | table | baked table | constant | "
             "chain (composed) | network answers differing from Python |",
             "|---|---:|" + "---:|" * (2 * len(THREADS) + 7),
             *(timed or ["| - | - | not measured |"]), "",
             "The thread count is picked by the measured median, per unit. Sessions are built once, shapes are fixed, the "
             "input and output buffers are allocated once, graph optimisation is ENABLE_ALL.", "",
             "## The deciding limits per unit", "",
             f"A unit has headroom when oracle / global best <= {RULE['headroom_max_oracle']} on its held-out views.", "",
             "| unit | headroom | policy / global best | must be <= | policy / selector | must be <= | unit passes |",
             "|---|---|---:|---:|---:|---:|---|",
             *[f"| {r['unit']} | {'yes' if r['headroom'] else 'no'} | {_fmt(r['ratio_vs_global_best'])} | "
               f"{r['max_ratio_vs_global_best']:g} | {_fmt(r['ratio_vs_selector'])} | {r['max_ratio_vs_selector']:g} | "
               f"{'yes' if GATE_SPEC.unit_passes(dict(r)) else 'no'} |" for r in rows], "",
             "## Original gate reading (idea 40's, not the verdict)", "",
             f"> {ORIGINAL['sentence']}", "",
             f"{original['passed']}/{original['total']} units would pass idea 40's gate (policy / global best <= "
             f"{original['max_ratio_vs_global_best']:g} and policy / selector <= {original['max_ratio_vs_selector']:g} for "
             "every unit). Reported only.", "",
             "| unit | policy / global best | policy / selector | would pass |", "|---|---:|---:|---|",
             *[f"| {r['unit']} | {_fmt(r['ratio_vs_global_best'])} | {_fmt(r['ratio_vs_selector'])} | "
               f"{'yes' if r['passes'] else 'no'} |" for r in original["rows"]], "",
             "## Calibration and thresholds", "",
             "One temperature per unit, fitted on the calibration fold. Each tier's threshold is the grid value with the "
             "lowest pooled measured cost on the calibration fold; 'never' is always a candidate, so every tier has a "
             "threshold (idea 40's precision target left 5 of 6 units with none).", "",
             "| split | seed | best single | T | NLL (T = 1 -> fitted) | ECE calibration (raw -> T) | ECE held-out (raw -> T) | "
             "Brier held-out raw / T / isotonic | thresholds | calibration cost, chain / best single |",
             "|---|---:|---|---:|---|---|---|---|---|---:|", *calib, "",
             "## Baked table (reported, not gated)", "",
             "The chain evaluated once per key centre at build time and served by one lookup per view.", "",
             "| split | seed | keys | baked / global best | baked / chain | baked / best single | same pick as the chain | "
             "unmeasured choices |", "|---|---:|---:|---:|---:|---:|---:|---:|", *baked, "",
             "## Per shell", "",
             "| split | seed | shell | held-out views | policy / global best | policy / selector | oracle / global best |",
             "|---|---:|---:|---:|---:|---:|---:|", *shells, "",
             "## What this does not say", "",
             "- The memory and the one-time build of the four structures are not counted.",
             "- The global best is idea 14's, computed over the whole sidecar; the policy never reads it.",
             "- The counted ratio uses time per unit recorded on the bunny by idea 55, not a new timed walk.",
             "- The chain's accept tests (a few comparisons per view) are not timed; the network, the kNN scan and the "
             "table lookup are.", "",
             "## Pinned files", "", *[f"- `{name}`: `{sha}`" for name, sha in pins.items()], ""]
    return lines


def summary_stage() -> Stage:
    def fn(ctx: Context):
        data = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        results = data["results"]
        fitted = json.loads(Path(ctx.out["calibration"]).read_text(encoding="utf-8"))
        timing = json.loads(Path(ctx.out["timing"]).read_text(encoding="utf-8"))
        seeds = list(ctx.p["seeds"])
        rows = CP.gate_rows(results, SPLITS, seeds, RULE)
        result = GATE_SPEC.evaluate(rows, expected=len(SPLITS) * len(seeds))
        original = CP.original_reading(results, SPLITS, seeds, ORIGINAL)
        for split in SPLITS:
            for seed in seeds:
                u, tag = results[split][str(seed)], f"{split}_seed{seed}"
                for key in ("ratio_vs_global_best", "ratio_vs_selector", "ratio_vs_best_single"):
                    if _finite(u[key]):
                        ctx.metrics[f"{key}_{tag}"] = round(float(u[key]), 5)
                for name in CP.SOURCES:
                    ctx.metrics[f"share_{name}_{tag}"] = round(float(u["paths"][name]["share"]), 4)
                counted = timing.get(tag, {}).get("counted", {})
                for name in ("chain", "baked"):
                    value = counted.get(name, {}).get("counted_ratio") if counted.get("available") else None
                    if _finite(value):
                        ctx.metrics[f"counted_ratio_{name}_{tag}"] = round(float(value), 5)
        ctx.metrics["original_gate_units_passing"] = float(original["passed"])
        verdict_text = f"**Verdict: {result.verdict} - {result.passed}/{result.total} seed x split units pass**"
        lines = summary_lines(ctx.mode, ctx.idea.name, results, fitted, timing, seeds, verdict_text, rows, original,
                              ctx.p["pinned_sha256"])
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        # The configs and the pinned hashes are parameters so that a change to any of them re-runs the flow.
        common=dict(shells="0.4,0.6,1,2,4,8", datagen_seed=1337, seeds=[1337, 7, 42], config=CFG, host_config=H.CFG,
                    pinned_sha256={**P40.pinned_sha256(), **own_pins()}),
        # Directions, shells, rays, seeds and epochs are idea 40's. Quick keeps a multiple of the interleave modulus.
        full=dict(views=1000, rays=64, epochs=60, timing_repeats=int(TIMING["repeats"])),
        quick=dict(views=30, rays=16, seeds=[1337, 7], epochs=2, timing_repeats=int(TIMING["quick_repeats"])),
    ),
    stages=[pins_stage(), H.poses_stage(), H.select_stage(), H.train_models(), calibrate_stage(), score_stage(),
            timing_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
