"""
Idea 204 step 1: THE COUNT. A small sine-activated network per mesh, with idea 179's planar term added, that maps
(cell centre, camera) to a field value. Compared with winner 183's atlas on the same meshes and seeds, at EQUAL wrongly
hidden pixels. CUDA only for every network stage. No frame is timed. The inference rows are the training library's
times, not frame times, and the gated number is the device pass only (host preparation is reported in its own column).

The go rule is read on the INNER VALIDATION views (183's way): the sine threshold is matched so that its wrongly hidden
pixel share on the validation views equals the atlas's there. Both arms are then read on the held views. A second row,
"matched on held views", is a description only and is not used by the go rule.

Inputs (read only, pinned in configs/source_pins.json): winner 183's views, labels, atlas models and equal-quality
records; idea 179's modules (field_core, field_train_gpu; by path, unchanged); playground/_shared (pipeline, gate_spec,
flow_common, gpu_train). Winner 183 and idea 179 are not edited.

Stages, in order:
    source     the pins (an empty pin is INCOMPLETE), the tier record and every equal-quality record (keys checked)
    train      per mesh (resumed per mesh from the stage's done list): size x w0 x lr chosen on the inner validation views
               (seed 1337), then seeds 1337, 2024, 7 train the chosen candidate; under-training guard (INCOMPLETE)
    score      per mesh and seed: reproduction check of the atlas arm against 183's record; the matched thresholds; held reads
    inference  per mesh, seed 1337: GPU device pass (gated) and host preparation (reported), CPU whole calls (reported)
    summary    summary.md, summary.json, the count's verdict (GO / NO GO) through GateSpec

    python scripts/run_flow.py --quick     one statue, one seed, the 2 x 32 size, few epochs: wiring only, INCOMPLETE
    python scripts/run_flow.py             the full run (CUDA, five statues, three seeds)
"""
from __future__ import annotations

import csv
import json
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
PLAY = IDEA.parent
REPO = PLAY.parent
SCRIPTS = Path(__file__).resolve().parent
for _p in (PLAY / "_shared", PLAY / "179_curved_occlusion_large_meshes" / "scripts"):
    if str(_p) not in sys.path:
        sys.path.append(str(_p))           # idea 179's modules and the shared pipeline, read only
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import field_core as FC  # noqa: E402  (idea 179, unchanged)
import field_train_gpu as TG  # noqa: E402  (idea 179, unchanged: resolve_cuda is CUDA or an error)
import gpu_train  # noqa: E402  (playground/_shared, read only)
from gate_spec import Criterion, GateSpec  # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # noqa: E402
import flow_common as fc  # noqa: E402

import sine_core as SC  # noqa: E402
import count_core as CC  # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "sine.json").read_text(encoding="utf-8"))
PINS: Dict[str, str] = {k: v for k, v in json.loads((IDEA / "configs" / "source_pins.json").read_text(encoding="utf-8")).items()
                        if not k.startswith("_")}
REF = CFG["parent_183"]
LR_BY_W0: Dict[float, List[float]] = {float(k): [float(x) for x in v] for k, v in CFG["lr_by_w0"].items()}
REPRO_TOL = float(CFG["reproduction_tolerance"])
GATE_TEXT: str = CFG["gate"]
GATE_SPEC = GateSpec(
    quantifier="at_least", at_least=int(CFG["gate_at_least"]), unit="statue",
    criteria=(Criterion("delta_pp_worst", ">=", float(CFG["gate_min_pp"])),
              Criterion("cost_ratio", "<=", float(CFG["gate_max_cost_ratio"]))),
    quantifier_phrase=CFG["gate_phrase"], min_units=int(CFG["gate_of"]),
    baseline="winner 183's atlas at its own threshold, against the sine field matched on the validation views",
    model_scored=True, min_views_full=108, min_seeds_full=3,
    notes="a statue passes when the worst seed's skip gain (points, matched on validation, read on held views) is at least "
          "the limit AND its GPU device-pass cost ratio is at most the limit; wrongly hidden cells and pixels are reported "
          "only; T500k_1 is not counted. A count, not a winner: a PASS here must not be graduated.")
STAGE_SECONDS: Dict[str, float] = {}
ARM_NAMES = {"atlas": "atlas", "sine_validation": "sine (179 rule on validation)",
             "sine_matched_validation": "sine (matched on validation views: the go rule)",
             "sine_matched_held": "sine (matched on held views: a description, not used by the go rule)", "exact": "exact"}


def _p(rel: str) -> Path:
    return REPO / rel


def views_csv(mesh: str, which: str) -> Path:
    return _p(f"{REF}/03_tool/views/{mesh}_{which}.csv")


def label_prefix(mesh: str, which: str) -> Path:
    return _p(f"{REF}/04_labels/{mesh}/{which}")


def atlas_path(mesh: str, seed: int) -> Path:
    return _p(f"{REF}/06_train/{mesh}/seed{seed}/atlas.x179f.bin")


def equal_path(mesh: str, seed: int) -> Path:
    return _p(f"{REF}/09_equal/{mesh}_seed{seed}/equal_quality.json")


def _rel(path: Path) -> str:
    try:
        return str(Path(path).resolve().relative_to(REPO.resolve())).replace("\\", "/")
    except ValueError:
        return str(path)


def _log(msg: str) -> None:
    print(msg, flush=True)


def _device() -> Dict[str, Any]:
    """CUDA or the stage ends BLOCKED (INCOMPLETE). Never a CPU fallback (owner rule)."""
    try:
        return TG.resolve_cuda()
    except RuntimeError as exc:
        raise Incomplete(f"BLOCKED: {SC.CPU_RULE}: {exc}") from exc


def _walk(d: Any, keys: Tuple[Any, ...]) -> Any:
    for k in keys:
        if not isinstance(d, dict) or k not in d:
            raise KeyError(".".join(str(x) for x in keys))
        d = d[k]
    return d


EQ_KEYS = (("field_held", "tri_share", "median"), ("field_held", "hidden_px", "median"),
           ("mask_equal_held", "tri_share", "median"), ("mask_equal_held", "hidden_px", "median"), ("k_equal",))


def load_equal(mesh: str, seed: int) -> Dict[str, Any]:
    """183's equal-quality record for one mesh and seed, with the keys this flow reads. INCOMPLETE when absent."""
    path = equal_path(mesh, seed)
    if not path.is_file():
        raise Incomplete(f"INCOMPLETE: winner 183's equal-quality record is missing: {_rel(path)}")
    data = json.loads(path.read_text(encoding="utf-8"))
    for keys in EQ_KEYS:
        try:
            _walk(data, keys)
        except KeyError as exc:
            raise Incomplete(f"INCOMPLETE: {_rel(path)} lacks the key {exc}") from exc
    return data


def load_split(mesh: str, which: str) -> FC.Labels:
    return FC.read_labels(label_prefix(mesh, which), FC.read_views_csv(views_csv(mesh, which)))


def load_model(path: str) -> Tuple[SC.Layers, Tuple[float, float]]:
    data = np.load(path)
    n = len([k for k in data.files if k.startswith("W")])
    return [(data[f"W{i}"], data[f"b{i}"]) for i in range(n)], (float(data["pa"]), float(data["pb"]))


def save_model(path: Path, layers: SC.Layers, planar: Tuple[float, float]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    arrays: Dict[str, Any] = {"pa": np.float64(planar[0]), "pb": np.float64(planar[1])}
    for i, (W, b) in enumerate(layers):
        arrays[f"W{i}"], arrays[f"b{i}"] = W, b
    np.savez(path, **arrays)
    return path


# -- the stage wrappers (idea 212's pattern: a timeout per stage; a pure-rule ValueError is a step failure) ------------

def limit(stage: str) -> float:
    return float(CFG["stages"][stage]["timeout_seconds"])


def with_timeout(name: str, body: Callable[[], Dict[str, Any]], timeout_s: float) -> Dict[str, Any]:
    box: Dict[str, Any] = {}

    def target() -> None:
        try:
            box["out"] = body()
        except BaseException as exc:  # re-raised in the caller's thread
            box["exc"] = exc

    th = threading.Thread(target=target, daemon=True)
    th.start()
    th.join(timeout_s)
    if th.is_alive():
        raise fc.StepFailed(f"timeout: stage {name} passed its {timeout_s:.0f} s limit")
    if "exc" in box:
        raise box["exc"]
    return box["out"]


def guarded(fn: Callable[[Context], Dict[str, Any]], name: str):
    def run(ctx: Context) -> Dict[str, Any]:
        t0 = time.perf_counter()

        def body() -> Dict[str, Any]:
            try:
                return fn(ctx)
            except ValueError as exc:
                raise fc.StepFailed(f"a pure rule rejected its input: {exc}") from exc
        out = with_timeout(name, body, limit(name))
        STAGE_SECONDS[name] = time.perf_counter() - t0
        return out
    return run


# -- source -----------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        empty = [k for k, v in PINS.items() if not str(v).strip()]
        if empty:
            raise Incomplete(f"INCOMPLETE: the run is not set up: {len(empty)} pin(s) empty, for example " + "; ".join(empty[:3]))
        for rel, want in PINS.items():
            if not _p(rel).is_file():
                raise fc.StepFailed(f"pinned input is missing: {rel}")
            if fc.sha256_file(_p(rel)) != want:
                raise fc.StepFailed(f"pinned input changed: {rel}")
        tier_path = _p(CFG["tier_limit_179"])
        if not tier_path.is_file():
            raise Incomplete(f"INCOMPLETE: idea 179's tier record is missing: {CFG['tier_limit_179']}")
        try:
            _walk(json.loads(tier_path.read_text(encoding="utf-8")), ("methods", "field", "tri_share", "median"))
        except KeyError as exc:
            raise Incomplete(f"INCOMPLETE: idea 179's tier record lacks the key {exc}") from exc
        for m in ctx.p["meshes"]:
            for seed in ctx.p["seeds"]:
                load_equal(m, int(seed))
                for path in (views_csv(m, "train"), views_csv(m, "held"), atlas_path(m, int(seed))):
                    if not path.is_file():
                        raise Incomplete(f"INCOMPLETE: winner 183's input is missing: {_rel(path)}")
        return {"source": {"pins_checked": len(PINS), "meshes": list(ctx.p["meshes"]), "seeds": list(ctx.p["seeds"]),
                           "equal_records_checked": len(ctx.p["meshes"]) * len(ctx.p["seeds"])}}
    return Stage("source", guarded(fn, "source"),
                 "the pins of winner 183's record (sha256); the tier record and every equal-quality record hold their keys")


# -- train ------------------------------------------------------------------------------------------------------------

def _train_mesh(ctx: Context, mesh: str, dev: Dict[str, Any]) -> Dict[str, Any]:
    sel_seed = int(CFG["selection_seed"])
    train = load_split(mesh, "train")
    models: Dict[str, Dict[str, Any]] = {}
    selection: Dict[str, Any] = {"candidates": {}}
    fit_seconds = 0.0
    winner_meta: Optional[Dict[str, Any]] = None
    for seed in sorted(ctx.p["seeds"], key=lambda s: int(s != sel_seed)):   # the selection seed first
        model = FC.read_field(atlas_path(mesh, seed))
        if model.kind != FC.KIND_ATLAS or model.units_crc != FC.units_hash(train.points):
            raise fc.StepFailed(f"{mesh} seed {seed}: the atlas is not the atlas of these units")
        anchors, val = FC.split_anchor_validation(len(train.eyes), int(CFG["validation_views"]), int(seed))
        if np.abs(np.asarray(model.anchors, np.float64) - train.eyes[anchors]).max() > 1e-3:
            raise fc.StepFailed(f"{mesh} seed {seed}: the atlas's anchors are not this split's anchors")
        xn = FC.normalized_points(train.points, model.centre, model.radius)
        om, rh = FC.view_terms(train.eyes, model.centre, model.radius)
        y, c, _ = SC.hidden_targets(train.pixels[anchors], train.flags[anchors], float(CFG["kappa"]))
        yv, cv, _ = SC.hidden_targets(train.pixels[val], train.flags[val], float(CFG["kappa"]))
        tr = (om[anchors], rh[anchors], y, c)
        va = (om[val], rh[val], yv, cv)
        common = dict(max_epochs=int(ctx.p["max_epochs"]), patience=int(ctx.p["patience"]),
                      batch_views=int(CFG["batch_views"]), device_info=dev, log=_log,
                      chunk_views=int(CFG.get("chunk_views", CFG["batch_views"])))
        if seed == sel_seed:
            runs: Dict[str, Tuple[SC.Layers, Tuple[float, float], Dict[str, Any]]] = {}
            for name, hidden in ctx.p["sizes"].items():
                for w0 in ctx.p["w0"]:
                    for lr in LR_BY_W0[float(w0)]:
                        key = f"{name}_w0_{float(w0):g}_lr_{lr:g}"
                        layers, planar, meta = SC.train_sine(xn, *tr, *va, hidden=hidden, w0=float(w0), seed=seed,
                                                             lr=lr, tag=f"[fit] {mesh} seed {seed} {key}", **common)
                        meta["size"] = name
                        _log(f"[fit] {mesh} seed {seed} {key}: stopped by {meta['stopped_by']} after {meta['epochs_run']} "
                             f"epochs, best epoch {meta['best_epoch']}, best validation loss {meta['best_val_loss']:.6f}, "
                             f"{meta['seconds']:.1f} s")
                        runs[key] = (layers, planar, meta)
                        fit_seconds += meta["seconds"]
                        selection["candidates"][key] = {k: meta[k] for k in ("best_val_loss", "best_epoch", "epochs_run",
                                                                              "stopped_by", "seconds", "lr")}
            win = min(runs, key=lambda k: (runs[k][2]["best_val_loss"], k))
            selection["winner"] = win
            layers, planar, meta = runs[win]
            winner_meta = meta
        else:
            layers, planar, meta = SC.train_sine(xn, *tr, *va, hidden=winner_meta["hidden"], w0=winner_meta["w0"],
                                                 seed=seed, lr=winner_meta["lr"], tag=f"[fit] {mesh} seed {seed} "
                                                 f"{winner_meta['size']} (selected)", **common)
            meta["size"] = winner_meta["size"]
            _log(f"[fit] {mesh} seed {seed} selected candidate: stopped by {meta['stopped_by']}, best epoch "
                 f"{meta['best_epoch']}, {meta['seconds']:.1f} s")
            fit_seconds += meta["seconds"]
        path = save_model(ctx.stage_dir / mesh / f"seed{seed}" / "sine.npz", layers, planar)
        (ctx.stage_dir / mesh / f"seed{seed}" / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
        ok = CC.converged(meta["best_epoch"], meta["max_epochs"], meta["patience"])
        models[str(seed)] = {"path": _rel(path), "size": meta["size"], "w0": meta["w0"], "lr": meta["lr"],
                             "hidden": meta["hidden"], "params": meta["params"], "planar": list(planar),
                             "best_val_loss": meta["best_val_loss"], "best_epoch": meta["best_epoch"],
                             "epochs_run": meta["epochs_run"], "stopped_by": meta["stopped_by"],
                             "max_epochs": meta["max_epochs"], "patience": meta["patience"], "converged": ok}
    return {"models": models, "selection": selection, "fit_seconds": fit_seconds}


def train_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        dev = _device()
        done = ctx.done_list()
        recs: Dict[str, Dict[str, Any]] = {}
        for mesh in ctx.p["meshes"]:
            prev = done.get(mesh)
            if prev is not None:
                _log(f"[train] {mesh}: resumed from the stage's done list")
                recs[mesh] = prev
                continue
            _log(f"[train] {mesh}: start")
            recs[mesh] = _train_mesh(ctx, mesh, dev)
            done.mark(mesh, recs[mesh])
            _log(f"[train] {mesh}: done, {recs[mesh]['fit_seconds']:.1f} s over all candidates and seeds")
        # Measured guard (owner's pick 2026-11-27, after training): the validation loss of the kept run must have fallen
        # by at most convergence_limit over its last `patience` epochs. Read from each run's meta.json history.
        limit = float(CFG["convergence_limit"])
        bad = []
        for m, r in recs.items():
            for s, v in r["models"].items():
                hist = json.loads((ctx.stage_dir / m / f"seed{s}" / "meta.json").read_text(encoding="utf-8"))["history"]
                ok, gain = CC.flat_at_end([h["val"] for h in hist], int(v["patience"]), limit)
                v["flat_at_end"], v["end_gain"] = ok, gain
                _log(f"[train] {m} seed {s}: loss fell {100.0 * gain:.3f} % over the last {v['patience']} epochs "
                     f"(limit {100.0 * limit:.1f} %), best epoch {v['best_epoch']} of {v['max_epochs']}")
                if not ok:
                    bad.append(f"{m} seed {s} (loss still falling {100.0 * gain:.3f} % over the last {v['patience']} "
                               f"epochs, limit {100.0 * limit:.1f} %)")
        if bad and ctx.mode == "quick":
            _log("[train] quick run: not converged (expected with a few epochs); the later stages still run, wiring only")
        elif bad:
            raise Incomplete("INCOMPLETE: not converged: the validation loss was still falling at the end for "
                             + "; ".join(bad) + ". Raise max_epochs; no verdict is given.")
        fit_total = float(sum(r["fit_seconds"] for r in recs.values()))
        return {"train": {"models": {m: r["models"] for m, r in recs.items()},
                          "selection": {m: r["selection"] for m, r in recs.items()},
                          "fit_seconds": fit_total, "seconds": fit_total, "device": dev.get("device"),
                          "device_name": dev.get("device_name", "")}}
    return Stage("train", guarded(fn, "train"),
                 "a small sine network per mesh (planar term added): size x w0 x lr chosen on the inner validation views, seeds")


# -- score ------------------------------------------------------------------------------------------------------------

CSV_FIELDS = ["view", "arm", "threshold_rule", "skipped_tri_share", "cells_hidden_share", "cells_wrongly_hidden",
              "cells_wrongly_kept", "wrong_px", "facing_skipped_share"]
NUM_FIELDS = CSV_FIELDS[3:]


def _collect(d: Dict[str, List[float]], num: Dict[str, Any]) -> None:
    for key, src in (("tri", "skipped_tri_share"), ("wrong", "wrong_px"), ("hid", "cells_hidden_share"),
                     ("wh", "cells_wrongly_hidden"), ("wk", "cells_wrongly_kept"), ("face", "facing_skipped_share")):
        d.setdefault(key, []).append(num[src])


def _fold_arm(d: Dict[str, List[float]]) -> Dict[str, Any]:
    return {"tri": CC.fold(d["tri"]), "wrong_px": CC.wrong_px_stats(d["wrong"]), "facing": CC.fold(d["face"]),
            "cells_hidden_share": CC.fold(d["hid"]), "cells_wrongly_hidden": CC.fold(d["wh"]),
            "cells_wrongly_kept": CC.fold(d["wk"])}


def _score_one(ctx: Context, mesh: str, seed: int, dev: Dict[str, Any]) -> Dict[str, Any]:
    train = load_split(mesh, "train")
    held = load_split(mesh, "held")
    model = FC.read_field(atlas_path(mesh, seed))
    units = FC.units_hash(train.points)
    if model.units_crc != units or FC.units_hash(held.points) != units:
        raise fc.StepFailed(f"{mesh} seed {seed}: the cell hash of the train or held units differs from the atlas's")
    anchors, val = FC.split_anchor_validation(len(train.eyes), int(CFG["validation_views"]), int(seed))
    if np.abs(np.asarray(model.anchors, np.float64) - train.eyes[anchors]).max() > 1e-3:
        raise fc.StepFailed(f"{mesh} seed {seed}: the atlas's anchors are not this split's anchors")
    eq = load_equal(mesh, seed)
    centre, radius = model.centre, model.radius
    xn = FC.normalized_points(held.points, centre, radius)
    cos_a, sin_a = FC.unit_table(xn, model.rff)
    h_om, h_rho = FC.view_terms(held.eyes, centre, radius)
    v_om, v_rh = FC.view_terms(train.eyes[val], centre, radius)
    f_atlas_h = FC.scores(xn, cos_a, sin_a, model.weights_for(held.eyes), h_om, FC.phase(model.rff, h_om, h_rho))
    f_atlas_v = FC.scores(xn, cos_a, sin_a, model.weights_for(train.eyes[val]), v_om, FC.phase(model.rff, v_om, v_rh))

    px_h = [held.pixels[v].astype(np.float64) for v in range(held.pixels.shape[0])]
    px_v = [train.pixels[v].astype(np.float64) for v in val]
    vis_h = held.pixels > 0
    facing_h = (held.flags & 1) != 0
    tri = held.units["tri_count"].astype(np.float64)
    tau_a = float(model.tau)

    # the reproduction check: the atlas arm must read 183's recorded held numbers (the same model, the same views)
    atlas_nums = [CC.view_numbers(f_atlas_h[v] >= tau_a, px_h[v], tri, vis_h[v], facing_h[v]) for v in range(len(px_h))]
    got_tri = float(np.median([n["skipped_tri_share"] for n in atlas_nums]))
    got_px = float(np.median([n["wrong_px"] for n in atlas_nums]))
    ref_tri = float(eq["field_held"]["tri_share"]["median"])
    ref_px = float(eq["field_held"]["hidden_px"]["median"])
    if abs(got_tri - ref_tri) > REPRO_TOL or abs(got_px - ref_px) > REPRO_TOL:
        raise fc.StepFailed(f"{mesh} seed {seed}: the atlas arm does not reproduce 183's record (skipped {got_tri:.6f} vs "
                            f"{ref_tri:.6f}; wrong px {got_px:.6f} vs {ref_px:.6f}; tolerance {REPRO_TOL})")

    info = ctx.out["train"]["models"][mesh][str(seed)]
    layers, planar = load_model(str(_p(info["path"])))
    w0 = float(info["w0"])
    f_sine_v = SC.score_cuda(layers, planar, xn, v_om, v_rh, w0, dev).astype(np.float64)
    f_sine_h = SC.score_cuda(layers, planar, xn, h_om, h_rho, w0, dev).astype(np.float64)

    rule = CC.validation_tau(list(f_sine_v), px_v, CFG)                       # 179's rule, on validation views
    target_v = float(np.median(CC.view_wrong_px(list(f_atlas_v), px_v, tau_a)))
    mv = CC.matched_tau(list(f_sine_v), px_v, target_v)                       # GO RULE: matched on validation
    target_h = float(np.median([n["wrong_px"] for n in atlas_nums]))
    mh = CC.matched_tau(list(f_sine_h), px_h, target_h)                       # reported only: matched on held

    arms = {"atlas": ("validation_179", f_atlas_h, tau_a),
            "sine_validation": ("validation_179", f_sine_h, rule["tau"]),
            "sine_matched_validation": ("matched on validation views", f_sine_h, mv["tau"]),
            "sine_matched_held": ("matched on held views: a description, not used by the go rule", f_sine_h, mh["tau"])}
    rows: List[Dict[str, Any]] = []
    per: Dict[str, Dict[str, List[float]]] = {k: {} for k in list(arms) + ["exact"]}
    for v in range(len(px_h)):
        for key, (rule_name, F, tau) in arms.items():
            num = CC.view_numbers(F[v] >= tau, px_h[v], tri, vis_h[v], facing_h[v])
            rows.append({"view": v, "arm": "atlas" if key == "atlas" else ("exact" if key == "exact" else "sine"),
                         "threshold_rule": rule_name, **{k: num[k] for k in NUM_FIELDS}})
            _collect(per[key], num)
        num = CC.view_numbers(vis_h[v], px_h[v], tri, vis_h[v], facing_h[v])
        rows.append({"view": v, "arm": "exact", "threshold_rule": "every unseen cell skipped",
                     **{k: num[k] for k in NUM_FIELDS}})
        _collect(per["exact"], num)
    csv_path = ctx.stage_dir / f"{mesh}_seed{seed}_views.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
        w.writeheader()
        w.writerows(rows)

    summ = {k: _fold_arm(per[k]) for k in per}
    gain_go = 100.0 * (summ["sine_matched_validation"]["tri"]["median"] - summ["atlas"]["tri"]["median"])
    gain_held = 100.0 * (summ["sine_matched_held"]["tri"]["median"] - summ["atlas"]["tri"]["median"])
    return {"mesh": mesh, "seed": seed, "views": len(px_h), "atlas_tau": tau_a,
            "reproduction": {"got_skipped": got_tri, "ref_skipped": ref_tri, "got_wrong_px": got_px, "ref_wrong_px": ref_px,
                             "tolerance": REPRO_TOL},
            "sine_tau_validation_179": rule["tau"], "sine_matched_validation": mv, "sine_matched_held": mh,
            "validation_179_stats": {k: v for k, v in rule.items() if k != "tau"},
            "summary": summ, "delta_pp": gain_go, "delta_pp_held_reported": gain_held,
            "stored_mask_widened_share": float(eq["mask_equal_held"]["tri_share"]["median"]),
            "stored_mask_widened_k": int(eq["k_equal"]),
            "bytes": {"atlas": int(atlas_path(mesh, seed).stat().st_size), "sine": int(info["params"]) * 4},
            "w0": w0, "lr": info["lr"], "size": info["size"], "stopped_by": info["stopped_by"],
            "best_epoch": info["best_epoch"], "file": _rel(csv_path)}


def score_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        dev = _device()
        out: Dict[str, Dict[str, Any]] = {}
        for mesh in ctx.p["meshes"]:
            out[mesh] = {}
            for seed in ctx.p["seeds"]:
                out[mesh][str(seed)] = _score_one(ctx, mesh, int(seed), dev)
        return {"score": out}
    return Stage("score", guarded(fn, "score"),
                 "reproduction of 183's atlas arm; matched on validation views (the go rule); held views read")


# -- inference --------------------------------------------------------------------------------------------------------

def _timed_rows(mesh: str, ctx: Context) -> Dict[str, Any]:
    import torch

    seed = int(CFG["inference"]["mesh_seed"])
    inf = {"cameras": CFG["inference"]["cameras"], "warmup": ctx.p["warmup"], "repeats": ctx.p["repeats"]}
    held = load_split(mesh, "held")
    model = FC.read_field(atlas_path(mesh, seed))
    xn = FC.normalized_points(held.points, model.centre, model.radius)
    cos_a, sin_a = FC.unit_table(xn, model.rff)
    info = ctx.out["train"]["models"][mesh][str(seed)]
    layers, planar = load_model(str(_p(info["path"])))
    w0 = float(info["w0"])
    cuda = torch.device("cuda")
    units = int(xn.shape[0])
    cos_t = torch.tensor(cos_a.astype(np.float32), device=cuda)
    sin_t = torch.tensor(sin_a.astype(np.float32), device=cuda)
    xn_t = torch.tensor(xn.astype(np.float32), device=cuda)
    params_t = SC.to_torch_params(torch, layers, cuda)
    planar_t = SC.planar_to_torch(torch, planar, cuda)
    rows: List[Dict[str, Any]] = []
    secs = {"cpu": 0.0, "cuda": 0.0}
    cost_ratio = None
    for cams in inf["cameras"]:
        eyes = held.eyes[:int(cams)]
        om, rh = FC.view_terms(eyes, model.centre, model.radius)

        def atlas_prep() -> Dict[str, Any]:              # host: blend, phases, upload (not gated)
            w = model.weights_for(eyes)
            ph = FC.phase(model.rff, om, rh)
            d = {"omt": torch.tensor(om.astype(np.float32), device=cuda),
                 "a": torch.tensor(w[:, 0].astype(np.float32), device=cuda),
                 "b0": torch.tensor(w[:, 1].astype(np.float32), device=cuda),
                 "alpha": torch.tensor((w[:, 2:] * np.cos(ph)).astype(np.float32), device=cuda),
                 "beta": torch.tensor((w[:, 2:] * np.sin(ph)).astype(np.float32), device=cuda)}
            torch.cuda.synchronize()
            return d

        def atlas_pass(d: Dict[str, Any]) -> Any:       # device: the scoring pass only (gated)
            eta = d["omt"] @ xn_t.T
            f = d["a"][:, None] * eta + d["b0"][:, None] + d["alpha"] @ cos_t.T - d["beta"] @ sin_t.T
            torch.cuda.synchronize()
            return f

        def sine_prep() -> Dict[str, Any]:              # host: inputs built and uploaded (not gated)
            return SC.sine_prepare_cuda(torch, cuda, xn_t, om, rh)

        def sine_pass(p: Dict[str, Any]) -> Any:        # device: the network pass only (gated)
            return SC.sine_device_pass(torch, params_t, planar_t, p, xn_t, w0)

        with torch.no_grad():
            timing = {"atlas": CC.time_device_pass(atlas_prep, atlas_pass, int(inf["warmup"]), int(inf["repeats"])),
                      "sine": CC.time_device_pass(sine_prep, sine_pass, int(inf["warmup"]), int(inf["repeats"]))}
        p50: Dict[str, float] = {}
        for arm, t in timing.items():
            secs["cuda"] += float(sum(t["device"]) + sum(t["prep"]))
            dstat = CC.p50_p95(CC.per_camera_us(t["device"], int(cams)))
            pstat = CC.p50_p95(CC.per_camera_us(t["prep"], int(cams)))
            p50[arm] = dstat["p50"]
            rows.append({"mesh": mesh, "arm": arm, "device": "cuda", "cameras_per_call": int(cams), "units": units,
                         "pass_microseconds_p50": round(dstat["p50"], 3), "pass_microseconds_p95": round(dstat["p95"], 3),
                         "host_prep_microseconds_p50": round(pstat["p50"], 3),
                         "host_prep_microseconds_p95": round(pstat["p95"], 3),
                         "what_is_timed": "device pass + synchronize (gated); host prep in its own columns (reported)"})
        if int(cams) == 1:
            cost_ratio = p50["sine"] / max(p50["atlas"], 1e-12)

        def atlas_cpu() -> None:
            FC.scores(xn, cos_a, sin_a, model.weights_for(eyes), om, FC.phase(model.rff, om, rh))

        def sine_cpu() -> None:
            o = SC.forward_np(layers, SC.build_inputs(xn, om, rh), w0, dtype=np.float32)
            SC.field_f(o, SC.planar_eta(xn, om), planar[0], planar[1])

        for arm, call in (("atlas", atlas_cpu), ("sine", sine_cpu)):
            s = CC.time_calls(call, int(inf["warmup"]), int(inf["repeats"]))
            secs["cpu"] += float(sum(s))
            stat = CC.p50_p95(CC.per_camera_us(s, int(cams)))
            rows.append({"mesh": mesh, "arm": arm, "device": "cpu", "cameras_per_call": int(cams), "units": units,
                         "pass_microseconds_p50": round(stat["p50"], 3), "pass_microseconds_p95": round(stat["p95"], 3),
                         "host_prep_microseconds_p50": "", "host_prep_microseconds_p95": "",
                         "what_is_timed": "whole call on the CPU, preparation included (reported only; atlas float64, "
                                          "sine float32)"})
    return {"rows": rows, "cost_ratio": float(cost_ratio), "seconds": secs}


def inference_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        _device()
        import torch

        if not torch.cuda.is_available():
            raise Incomplete("BLOCKED: the GPU timing needs CUDA; none is visible to torch")
        rows: List[Dict[str, Any]] = []
        ratio: Dict[str, float] = {}
        secs = {"cpu": 0.0, "cuda": 0.0}
        for mesh in ctx.p["meshes"]:
            rec = _timed_rows(mesh, ctx)
            rows += rec["rows"]
            ratio[mesh] = rec["cost_ratio"]
            secs["cpu"] += rec["seconds"]["cpu"]
            secs["cuda"] += rec["seconds"]["cuda"]
        path = ctx.stage_dir / "inference.csv"
        with path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        return {"inference": {"file": _rel(path), "rows": rows, "cost_ratio": ratio, "timed_seconds": secs,
                              "note": "the times come from the training library and are not frame times"}}
    return Stage("inference", guarded(fn, "inference"),
                 "GPU device pass (gated) and host preparation (reported); CPU whole calls (reported)")


# -- summary ----------------------------------------------------------------------------------------------------------

def _pct(v: float) -> str:
    return f"{100.0 * v:.1f} %"


def summary_stage() -> Stage:
    def fn(ctx: Context) -> Dict[str, Any]:
        quick = bool(ctx.p.get("quick"))
        scores = ctx.out["score"]
        ratio = ctx.out["inference"]["cost_ratio"]
        rows: List[Dict[str, Any]] = []
        L: List[str] = ["# Idea 204 step 1: the count (sine field with the planar term, against winner 183's atlas)", "",
                        "A count, not a winner: a PASS here must not be graduated.", "", f"Gate: {GATE_TEXT}", ""]
        L += ["## A. The go rule: matched on validation views, read on held views", "",
              "| statue | seed | atlas skipped (median, lowest to highest view) | sine skipped (matched on validation) | gain | "
              "exact share | 183 widened stored mask |", "|---|---:|---|---|---:|---:|---:|"]
        for mesh in ctx.p["meshes"]:
            recs = list(scores[mesh].values())
            for r in recs:
                a, s, e = r["summary"]["atlas"]["tri"], r["summary"]["sine_matched_validation"]["tri"], r["summary"]["exact"]["tri"]
                L.append(f"| {mesh} | {r['seed']} | {_pct(a['median'])} ({_pct(a['min'])} to {_pct(a['max'])}) | "
                         f"{_pct(s['median'])} ({_pct(s['min'])} to {_pct(s['max'])}) | {r['delta_pp']:+.2f} pp | "
                         f"{_pct(e['median'])} | {_pct(r['stored_mask_widened_share'])} |")
            gain = min(r["delta_pp"] for r in recs)
            rows.append({"unit": mesh, "delta_pp_worst": float(gain), "cost_ratio": float(ratio[mesh])})
        L += ["", "## B. Wrong pixels and facing cells (the go rule's arms)", "",
              "| statue | seed | atlas wrong px median / p95 / max | sine (validation-matched) wrong px median / p95 / max | "
              "atlas facing skipped | sine facing skipped |", "|---|---:|---|---|---:|---:|"]
        for mesh in ctx.p["meshes"]:
            for r in scores[mesh].values():
                aw, sw = r["summary"]["atlas"]["wrong_px"], r["summary"]["sine_matched_validation"]["wrong_px"]
                L.append(f"| {mesh} | {r['seed']} | {_pct(aw['median'])} / {_pct(aw['p95'])} / {_pct(aw['max'])} | "
                         f"{_pct(sw['median'])} / {_pct(sw['p95'])} / {_pct(sw['max'])} | "
                         f"{_pct(r['summary']['atlas']['facing']['median'])} | "
                         f"{_pct(r['summary']['sine_matched_validation']['facing']['median'])} |")
        L += ["", "## C. matched on held views: a description, not used by the go rule", "",
              "| statue | seed | sine skipped | sine wrong px median / p95 / max | gain (description only) |", "|---|---:|---:|---|---:|"]
        for mesh in ctx.p["meshes"]:
            for r in scores[mesh].values():
                hw = r["summary"]["sine_matched_held"]["wrong_px"]
                L.append(f"| {mesh} | {r['seed']} | {_pct(r['summary']['sine_matched_held']['tri']['median'])} | "
                         f"{_pct(hw['median'])} / {_pct(hw['p95'])} / {_pct(hw['max'])} | {r['delta_pp_held_reported']:+.2f} pp |")
        L += ["", "## D. Reproduction, selection and stop reasons", ""]
        for mesh in ctx.p["meshes"]:
            for r in scores[mesh].values():
                rp = r["reproduction"]
                L.append(f"- {mesh} seed {r['seed']}: atlas arm reproduces 183 (skipped {rp['got_skipped']:.6f} vs "
                         f"{rp['ref_skipped']:.6f}; wrong px {rp['got_wrong_px']:.6f} vs {rp['ref_wrong_px']:.6f}; "
                         f"tolerance {rp['tolerance']}); sine {r['size']} w0 {r['w0']:g} lr {r['lr']:g}, stopped by "
                         f"{r['stopped_by']}, best epoch {r['best_epoch']}")
        for mesh, sel in ctx.out["train"]["selection"].items():
            L.append(f"- {mesh}: winner {sel['winner']} of {len(sel['candidates'])} candidates (size x w0 x lr; seed "
                     f"{CFG['selection_seed']}, inner validation views)")
        L += ["", "## E. Inference (microseconds per camera; the training library's times, not frame times)", "",
              "The gated number is the device pass with synchronise. Host preparation is reported in its own column. The "
              "CPU rows are whole calls: the atlas arm runs in float64 (numpy), the sine arm in float32 (numpy).", "",
              "| statue | arm | device | cameras | pass p50 | pass p95 | host prep p50 | host prep p95 |",
              "|---|---|---|---:|---:|---:|---:|---:|"]
        for r in ctx.out["inference"]["rows"]:
            L.append(f"| {r['mesh']} | {r['arm']} | {r['device']} | {r['cameras_per_call']} | "
                     f"{r['pass_microseconds_p50']} | {r['pass_microseconds_p95']} | {r['host_prep_microseconds_p50']} | "
                     f"{r['host_prep_microseconds_p95']} |")
        tier = json.loads(_p(CFG["tier_limit_179"]).read_text(encoding="utf-8"))
        L += ["", f"Stated limit, not counted: T500k_1 (idea 179's record): the field skips "
                  f"{_pct(tier['methods']['field']['tri_share']['median'])} of its triangles (median over held views).", ""]

        result = GATE_SPEC.evaluate(rows, expected=int(CFG["gate_of"]))
        go = CC.go_rule(rows, min_pp=float(CFG["gate_min_pp"]), max_ratio=float(CFG["gate_max_cost_ratio"]),
                        at_least=int(CFG["gate_at_least"]), of=int(CFG["gate_of"]))
        L += ["## F. Time breakdown", ""]
        parts = {"training (all candidates and seeds)": float(ctx.out["train"]["fit_seconds"]),
                 "scoring": float(STAGE_SECONDS.get("score", 0.0)),
                 "inference CPU": float(ctx.out["inference"]["timed_seconds"]["cpu"]),
                 "inference GPU": float(ctx.out["inference"]["timed_seconds"]["cuda"])}
        total = sum(parts.values()) or 1.0
        for k, v in parts.items():
            L.append(f"- {k}: {v:.1f} s ({100.0 * v / total:.1f} %)")
        L.append("- elapsed per stage: " + ", ".join(f"{k} {v:.1f} s" for k, v in STAGE_SECONDS.items()))
        L += ["", f"VERDICT: {go['verdict']} ({go['passed']} of {go['total']} statues; {go['detail']}). "
                  "A count, not a winner: a PASS here must not be graduated."]
        if quick:
            L += ["", "QUICK RUN: wiring only, never a result."]
        md = ctx.stage_dir / "summary.md"
        md.write_text("\n".join(L) + "\n", encoding="utf-8")
        (ctx.stage_dir / "summary.json").write_text(json.dumps(
            {"rows": rows, "verdict": go, "gate": result.verdict, "scores": scores, "train_selection": ctx.out["train"]["selection"],
             "inference": ctx.out["inference"], "time_parts": parts, "stage_seconds": STAGE_SECONDS,
             "tier_limit_179": tier["methods"]["field"]["tri_share"]["median"]}, indent=1, default=str), encoding="utf-8")
        if quick:
            raise Incomplete("INCOMPLETE: quick run (one statue, one seed, the 2 x 32 size): wiring only, never a result")
        return ctx.decide_gate(result, report=_rel(md),
                               note=f"count rule {go['verdict']}; a count, not a winner: a PASS here must not be graduated")
    return Stage("summary", guarded(fn, "summary"), "summary.md and summary.json; the count's verdict (GO / NO GO)")


def _params() -> Params:
    q = CFG["quick"]
    return Params(
        common=dict(config=CFG),
        full=dict(meshes=list(CFG["meshes"]), seeds=list(CFG["seeds"]), sizes=dict(CFG["sizes"]), w0=list(CFG["w0"]),
                  max_epochs=int(CFG["max_epochs"]), patience=int(CFG["patience"]), warmup=int(CFG["inference"]["warmup"]),
                  repeats=int(CFG["inference"]["repeats"]), quick=False),
        quick=dict(meshes=list(q["meshes"]), seeds=[int(s) for s in q["seeds"]],
                   sizes={k: CFG["sizes"][k] for k in q["sizes"]}, w0=[float(w) for w in q["w0"]],
                   max_epochs=int(q["max_epochs"]), patience=int(q["patience"]), warmup=int(q["warmup"]),
                   repeats=int(q["repeats"]), quick=True),
    )


STAGES = [source_stage(), train_stage(), score_stage(), inference_stage(), summary_stage()]
PIPE = Pipeline(IDEA, gate=GATE_TEXT, params=_params(), stages=STAGES, gate_spec=GATE_SPEC, timed_stages=["inference"])

if __name__ == "__main__":
    SC.refuse_cpu_training_env()  # owner rule 2026-11-18: refused before any stage
    PIPE.main()
