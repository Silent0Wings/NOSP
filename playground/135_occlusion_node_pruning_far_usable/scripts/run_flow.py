"""
Idea 135 (idea 134b) - idea 100's node-pruning network plus the usable-network rule of idea 134 and a far-training-view test
(owner decisions 40d and 52, 2026-11-15).

Same gate as idea 100 (idea 134's verbatim copy, GATE in scripts/far_usable_core.py; idea 100's GateSpec loaded by path). New:
a seed's network must pass BOTH tests before it is kept. (1) Idea 134's validation-view guard, unchanged: the walk on the held
tenth's far poses of the training split (idea 100's tau views). (2) The far-training-view guard: the walk on every training
pose at the far shells (the training split only, the same shells as the held-out far cap views). Neither reads a held-out cap
view, so no held-out view chooses a seed. A seed that fails either test is retrained with the next seed of its fixed retry
list (configs/far_usable_pruning.json, at most max_retries retries, each logged). After the retries a still-degenerate network
makes the run BLOCKED (INCOMPLETE). Plan: .ignore/implementation/plan_occlusion_node_pruning_far_usable.md.

How the reuse works. Idea 100's flow is loaded by path under a private name; nothing of it is edited or copied. Its stage
functions are used as they are for source, tool, tree, labels, masks, draw and score. Its node_core (Q), train_nodes (TN),
tree reader, pose reader, mesh source (MS) and config are read from its module. Idea 134's usable_core (its retry helpers and
guard) is used through far_usable_core (FU). This idea's own pins (its scripts, idea 134's usable_core and the tool's sha256)
are checked first, inside the source stage.

Output layout is idea 100's: 05_train/<mesh>/seed<S>/node_net_seed<S>.onnx, keyed by the ORIGINAL seed S, with the training
seed that was kept, the retries and every attempt recorded in trained[m][S] (train_seed, retries, attempts).

    source      this idea's pins, then idea 100's source stage (idea 96's and idea 95's recorded outputs, read, not re-run)
    tool        idea 100's tool at its pin, then --self-check
    tree        idea 100's tree stage (idea 79's groups, node_core.build_tree)
    labels      idea 100's labels stage (visible groups of the training poses and of the held-out far cap views)
    train       per mesh and seed: the attempts are S and then its fixed retries; each trains the network (train_nodes), sets
                tau on its held-out far poses (idea 100's rule), and is judged by far_usable_core.usable_reason on the
                validation views and on the training split's far views; the first usable attempt becomes
                node_net_seed<S>.onnx; none usable -> BLOCKED
    masks       idea 100's masks stage (reads trained[m][S].onnx and .tau)
    draw        idea 100's draw stage
    score       idea 100's score stage
    summary     the gate (GateSpec, one row per tier) with the retries in the verdict note, and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import far_usable_core as FU  # noqa: E402  (this idea's rule: far training views, the combined verdict, the gate copy)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "far_usable_pruning.json").read_text(encoding="utf-8"))
UC = FU.U134                                # idea 134's usable_core: attempt_seeds, check_retry_map, degenerate_reason


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name. A pin mismatch is not an import error (--list and
    --describe-gate still work); the source stage ends the run on it."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module  # before exec: dataclasses look their module up by name
        spec.loader.exec_module(module)
    return sys.modules[name]


F100 = _load("idea100_flow", CFG["idea100_flow"])
CFG100: Dict[str, Any] = F100.CFG          # idea 100's configs/node_pruning.json (training, draw and gate settings)
Q = F100.Q                                  # idea 100's node_core: tree, camera features, node labels, walk, choose_tau
TN = F100.TN                                # idea 100's train_nodes: split_holdout, train_node_net, predict_keep
MS = F100.MS                                # idea 95's mesh source, bound by F100.bind
GATE = FU.GATE                              # idea 100's gate sentence (verbatim copy; a test checks it)
GATE_SPEC = Q.GATE_SPEC                     # idea 100's GateSpec, unchanged
DECLARED = FU.DECLARED
guarded = F100.guarded


def _rel(ctx: Context, path: Path) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _pins_check() -> None:
    """This idea's pins: its scripts and idea 134's usable_core (empty = INCOMPLETE until the main session records them) and
    idea 100's tool at the sha256 recorded here. Runs first, before any idea 100 stage."""
    F100._pin_check(dict(CFG["pins"]))
    F100._pin_check({CFG["tool"]: CFG["tool_sha256"]})


def source_stage():
    inner = F100.source_stage()

    def fn(ctx: Context):
        guarded(lambda c: _pins_check())(ctx)
        return inner.fn(ctx)
    return Stage(inner.name, fn, inner.doc)


def train_stage() -> Stage:
    """Idea 100's train stage with the usable-network rule (idea 134) and the far-training-view test. For each mesh and
    original seed S the attempts are S and then the fixed retries of S (UC.attempt_seeds). An attempt trains the network with
    its training seed, sets tau on its held-out far poses with idea 100's rule, and is judged by FU.usable_reason on two
    walks at that tau: the validation far poses (idea 134's view set) and every training pose at the far shells (the
    training split only; no held-out cap view is read here). The first usable attempt is copied to node_net_seed<S>.onnx.
    With no usable attempt after the retries the run is BLOCKED (INCOMPLETE)."""
    def fn(ctx: Context):
        F100.bind(ctx)
        retry_map = CFG["retry_seeds"]
        max_retries = int(CFG["max_retries"])
        problems = UC.check_retry_map(ctx.p["seeds"], retry_map, max_retries)
        if problems:
            raise fc.StepFailed("the fixed retry lists: " + "; ".join(problems))
        cfg = {"hidden": [int(w) for w in CFG100["hidden"]], "learning_rate": float(CFG100["learning_rate"]),
               "max_steps": int(ctx.p["max_steps"]), "patience": int(CFG100["patience"]),
               "val_fraction": float(CFG100["val_fraction"]), "threads": int(CFG100["threads"])}
        val, budget = float(CFG100["val_fraction"]), float(CFG100["hole_budget"])
        far_shells = np.asarray(F100.CFG95["far_shell_indices"])
        trained: Dict[str, Any] = {}
        log_rows: List[str] = []
        for m in ctx.out["order"]:
            info, lab = ctx.out["meshes"][m], ctx.out["labels"][m]
            tree, removable = F100.load_tree(ctx.root / ctx.out["trees"][m]["file"])
            removable = np.asarray(removable, bool)
            rows = np.asarray([int(v) for v in (ctx.root / lab["rows_train"]).read_text(encoding="utf-8").split()], np.int64)
            poses = F100.read_poses(MS.measured_dir(m) / "poses.csv")
            feats = Q.camera_features(poses[rows], info["rig_centre"], info["unit_radius"])
            groups = int(ctx.out["trees"][m]["groups"])
            visible = np.fromfile(ctx.root / lab["visible_train"], np.uint8).reshape(rows.size, groups).astype(bool)
            node_lab = Q.node_labels(visible, tree)
            shell_id = np.asarray(MS.load_mesh(m).shell_id)
            # The training split's far poses (positions into rows), the same shells as the held-out far cap views.
            far_pos = FU.far_training_positions(rows, shell_id, far_shells)
            if far_pos.size == 0:
                raise Incomplete(f"BLOCKED: {m} has no training pose at the far shells {far_shells.tolist()}; the far "
                                 f"training-view test cannot be applied")
            per_seed: Dict[str, Any] = {}
            for seed in ctx.p["seeds"]:
                s = int(seed)
                folder = ctx.stage_dir / m / f"seed{s}"
                folder.mkdir(parents=True, exist_ok=True)
                attempts: List[Dict[str, Any]] = []
                kept_res = None
                for a in UC.attempt_seeds(s, retry_map, max_retries):
                    out = folder / f"attempt_seed{a}"
                    res = TN.train_node_net(feats, node_lab, seed=a, cfg=cfg, out_dir=out)
                    _, held = TN.split_holdout(rows.size, a, val)
                    far = np.isin(shell_id[rows[held]], far_shells)
                    if far.any():
                        held = held[far]
                    probs = TN.predict_keep(res["onnx"], feats[held])
                    tau = Q.choose_tau(probs, visible[held], tree, budget, removable)
                    kept, _ = Q.walk_batch(probs, tau, tree)
                    val_mask = FU.keep_mask(kept, removable)
                    far_probs = TN.predict_keep(res["onnx"], feats[far_pos])
                    far_kept, _ = Q.walk_batch(far_probs, tau, tree)
                    far_mask = FU.keep_mask(far_kept, removable)
                    reason, val_reason, far_reason = FU.usable_reason(val_mask, far_mask, removable)
                    attempts.append({"train_seed": int(a), "tau": float(tau), "val_loss": float(res["val_loss"]),
                                     "validation_views": int(held.size), "far_training_views": int(far_pos.size),
                                     "degenerate": reason, "degenerate_validation": val_reason,
                                     "degenerate_far_training": far_reason,
                                     "onnx": _rel(ctx, Path(res["onnx"]))})
                    print(f"  {m} seed {s} (train seed {a}): tau {tau:.6g}, "
                          f"{'usable' if not reason else 'degenerate: ' + reason}")
                    if not reason:
                        kept_res = (a, res, tau)
                        break
                if kept_res is None:
                    tried = [x["train_seed"] for x in attempts]
                    raise Incomplete(f"BLOCKED: degenerate, {m} seed {s}: no usable network after {len(attempts) - 1} "
                                     f"retries (train seeds {tried}); last: {attempts[-1]['degenerate']}")
                a, res, tau = kept_res
                final = folder / f"node_net_seed{s}.onnx"
                shutil.copyfile(res["onnx"], final)
                per_seed[str(s)] = {"onnx": _rel(ctx, final), "tau": float(tau), "train_seed": int(a),
                                    "retries": len(attempts) - 1, "attempts": attempts,
                                    "first_loss": float(res["first_loss"]), "final_loss": float(res["final_loss"]),
                                    "val_loss": float(res["val_loss"]), "best_step": int(res["best_step"]),
                                    "steps_run": int(res["steps_run"]), "parameters": int(res["parameters"]),
                                    "fit_rows": int(res["fit_rows"]), "held_rows": int(res["held_rows"]),
                                    "far_training_views": int(far_pos.size),
                                    "visible_share_of_nodes": float(node_lab.mean()),
                                    "threads": int(res["threads"]), "torch_version": res["torch_version"]}
                tried_txt = ", ".join(str(x["train_seed"]) for x in attempts)
                outcome_txt = "; ".join(x["degenerate"] or "usable" for x in attempts)
                log_rows.append(f"| {m} | {s} | {a} | {len(attempts) - 1} | {tau:.6g} | {tried_txt} | {outcome_txt} |")
                print(f"  {m} seed {s}: kept train seed {a} after {len(attempts) - 1} retries, tau {tau:.6g}")
            trained[m] = per_seed
        ctx.stage_dir.mkdir(parents=True, exist_ok=True)
        summary = ctx.stage_dir / "train_summary.md"
        summary.write_text("\n".join([
            f"# {IDEA.name} - train summary ({ctx.mode} run)", "",
            "Usable-network rule (owner decision 40d) and far-training-view test (owner decision 52): a seed whose network "
            "decides nothing on its own validation views, or on the training split's far views, is retrained with the next "
            f"seed of its fixed list, at most {max_retries} retries.", "",
            "| mesh | seed | train seed kept | retries | tau | train seeds tried | outcome of each attempt |",
            "|---|---:|---:|---:|---:|---|---|", *log_rows, ""]), encoding="utf-8")
        return {"trained": trained, "train_summary": _rel(ctx, summary)}
    return Stage("train", guarded(fn), "per mesh and seed: the node network (ONNX) and tau on the held-out tenth's far poses, "
                                        "retrained with the fixed retry seeds while the network decides nothing on the "
                                        "validation far poses or on the training split's far poses")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units = scores["units"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_backface": u["gate"]["median"],
                         "ci_upper_vs_backface": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        retried = []
        for m, per_seed in ctx.out["trained"].items():
            for s, rec in per_seed.items():
                if rec["retries"]:
                    word = "retry" if rec["retries"] == 1 else "retries"
                    retried.append(f"{m} seed {s}: {rec['retries']} {word}, kept train seed {rec['train_seed']}")
        note = f"{DECLARED}. Usable-network retries: {'; '.join(retried) if retried else 'none'}."
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", note, "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | net / back-face (pooled, worst seed) | CI lower | CI upper | gate |", "|---|---:|---:|---:|---|"]
        for row in rows:
            g = units[row["unit"]]["gate"]
            lines.append(f"| {row['unit']} | {_f(g['median'])} | {_f(g['ci_lower'])} | {_f(g['ci_upper'])} | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", "## Usable-network retries (the rules of this idea, reported)", "",
                  "| mesh | seed | train seed kept | retries | tau | train seeds tried | outcome of each attempt |",
                  "|---|---:|---:|---:|---:|---|---|"]
        for m, per_seed in ctx.out["trained"].items():
            for s, rec in per_seed.items():
                tried = ", ".join(str(x["train_seed"]) for x in rec["attempts"])
                outcome = "; ".join(x["degenerate"] or "usable" for x in rec["attempts"])
                lines.append(f"| {m} | {s} | {rec['train_seed']} | {rec['retries']} | {rec['tau']:.6g} | {tried} | {outcome} |")
        lines += ["", "## What this does not say", "",
                  "- Only the usable-network rule and the far-training-view test are new; the gate, the tool, the training settings "
                  "and the seeds are idea 100's.",
                  "- The far-training-view test reads the training split's far poses, which the network was fit on. It is not a "
                  "held-out test: a network that passes it can still keep everything on the held-out far cap views.",
                  "- A retrained seed is a different network from idea 100's for that seed; idea 100's record is not changed.",
                  "- The denominator is exact back-face culling at the camera point, which a renderer can do on the GPU for free.",
                  f"- Quick runs use idea 96's quick pair, one seed and {CFG100['quick_repeats']} timed rounds, and are never a verdict.",
                  ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=_rel(ctx, report), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier), retries in the note")


PARAMS = Params(
    # The digests of this idea's pins and of idea 100's pins and tool are part of the params (a resumed run cannot skip
    # `source` onto changed files).
    common=dict(config=CFG, config100=CFG100, warmup=int(CFG100["warmup"]), rays=int(CFG100["rays"]),
                max_retries=int(CFG["max_retries"]), retry_seeds=CFG["retry_seeds"],
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in [*CFG["pins"], CFG["tool"], *CFG100["pins"], CFG100["tool"]]}),
    full=dict(F100.PARAMS.full),
    quick=dict(F100.PARAMS.quick),
)

STAGES = [source_stage(), F100.tool_stage(), F100.tree_stage(), F100.labels_stage(), train_stage(), F100.masks_stage(),
          F100.draw_stage(), F100.score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
