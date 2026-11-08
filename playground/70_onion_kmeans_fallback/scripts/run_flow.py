"""
Idea 70 - the owner's combo: an onion vote for confident views, a k-means plane otherwise, on the shared pipeline.
Plan: .ignore/implementation/plan_merge_ideas_66_70.md (section 0 and idea 70).

The onion is a 5-nearest-neighbour vote over the fit views; k-means gives 64 clusters, each with its lowest
pooled-cost plane. A hit rule (agreement, distance) chosen on a calibration slice decides which one a held-out
view uses. The inputs are the three cached v1000 datasets, read with their recorded costs. No model, no tool,
no new measurement. Costs are counted, not timed.

    poses    no stage: the cached datasets hold the poses and the recorded cost vectors
    dataset  check each cached dataset and its mesh (dragons: sha256), refuse what is absent
    score    per mesh, split and k-means seed: fit, calibrate, score the held-out views, bootstrap CI
    summary  the gate, plus the per-seed table

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_shared = _playground / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))
_scripts = Path(__file__).resolve().parent
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))
# Appended, not inserted: those folders hold modules and a run_flow.py too, and this idea's own must win.
for _other in ("46_per_view_selection_regret_loss", "56_classifier_vs_sah"):
    _path = _playground / _other / "scripts"
    if str(_path) not in sys.path:
        sys.path.append(str(_path))

import flow_common as fc  # noqa: E402  (puts tools/training on sys.path, through selector_core)
import selector_core as C  # noqa: E402
import nosp_schema as N  # noqa: E402
from dataset_preprocessor import detect_shells  # type: ignore # noqa: E402
import classifier_core as K  # noqa: E402
import combo_core as Q  # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CONFIG = IDEA / "configs" / "combo.json"
CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
MESHES: Tuple[str, ...] = tuple(CFG["meshes"])
SPLITS: Tuple[str, ...] = tuple(CFG["splits"])
SEEDS: Tuple[int, ...] = tuple(int(s) for s in CFG["seeds"])
GATED = CFG["gated_split"]
DIRS = int(CFG["directions_per_shell"])
SHELL_COUNT = len(CFG["shells"].split(","))

GATE = ("for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 k-means seeds: on the held-out "
        "unseen directions (cap_holdout), pooled combo cost / pooled SAH cost <= 0.99")

DECLARED = ("Gate written in .ignore/implementation/plan_merge_ideas_66_70.md (idea 70), before any code or run; "
            "its threshold is CFG gate_max_ratio")

GATE_SPEC = GateSpec(
    quantifier="every", unit="mesh",
    criteria=(Criterion("ratio_vs_sah", "<=", CFG["gate_max_ratio"]),),
    quantifier_phrase="for every mesh (bunny, dragon_res4, dragon_res3)",
    min_units=len(MESHES),
    baseline="SAH: the sahCost recorded on each view; the worst of the 3 k-means seeds on the held-out cap_holdout "
             "directions is the mesh's row",
    notes="combo = onion where its vote is confident and close, else the k-means plane; costs are counted "
          "composites from the cached datasets; declared in the plan before any code or run")


def dataset_path(mesh: str) -> Path:
    return fc.PLAYGROUND / "_cache" / "datasets" / CFG["datasets"][mesh]


def stride_for(views: int) -> int:
    """Keeps directions whose index is a multiple of the stride: `views` directions per shell (1000 is all)."""
    if not 1 <= views <= DIRS:
        raise ValueError(f"views per shell must be 1..{DIRS}, got {views}")
    return int(math.ceil(DIRS / views))


def check_mesh(mesh: str) -> None:
    """The bunny is the default mesh, named by the dataset. A dragon's mesh file is checked by sha256."""
    entry = CFG["meshes"][mesh]
    if entry is None:
        return
    path = fc.REPO / entry["path"]
    if not path.is_file():
        raise Incomplete(f"{entry['path']} is missing (scripts/fetch_dragon.py installs it); {mesh} not measured")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != entry["sha256"]:
        raise fc.StepFailed(f"{entry['path']}: sha256 {digest}, expected {entry['sha256']}")


def eye_positions(rec: np.ndarray) -> np.ndarray:
    pose = rec["pose"]
    return np.stack([pose["posX"], pose["posY"], pose["posZ"]], axis=1).astype(np.float64)


def split_masks(poses: C.Poses, split: str) -> Tuple[np.ndarray, np.ndarray]:
    """(train, held-out) masks over the poses, from selector_core's fold definitions."""
    train_rows, held_rows = C.split_views(poses, split)
    train = np.zeros(len(poses.view_ids), dtype=bool)
    held = np.zeros(len(poses.view_ids), dtype=bool)
    train[train_rows] = True
    held[held_rows] = True
    return train, held


def load_mesh(mesh: str, stride: int) -> Dict[str, Any]:
    """A cached v1000 dataset, restricted to every stride-th direction of each shell. View i of the dataset is
    shell * DIRS + direction; the shell-0 eye positions give the target."""
    _, rec = N.load_nosp_dataset(dataset_path(mesh))
    total = len(rec)
    view = np.arange(total, dtype=np.int64)
    keep = np.nonzero((view % DIRS) % stride == 0)[0]
    shells = (view // DIRS)[keep]
    keys, radii = Q.view_keys(eye_positions(rec)[keep], shells == 0)
    poses = C.Poses(view_ids=keep.astype(np.int64), directions=keys[:, :3].copy(), radii=radii, shells=shells)
    sah = rec["sahCost"][keep].astype(np.float64)
    costs = Q.clean_costs(rec["costVector"][keep], sah)
    return {"keys": keys, "costs": costs, "sah": sah, "directions": (keep % DIRS).astype(np.int64),
            "poses": poses}


# -- stages -----------------------------------------------------------------------------

def dataset_stage() -> Stage:
    def fn(ctx: Context):
        found: Dict[str, str] = {}
        for mesh in MESHES:
            check_mesh(mesh)
            path = dataset_path(mesh)
            if not path.is_file():
                raise Incomplete(f"cached dataset missing: {path.relative_to(fc.REPO).as_posix()}; "
                                 "this flow reads cached datasets and does not collect them")
            _, rec = N.load_nosp_dataset(path)
            if len(rec) != SHELL_COUNT * DIRS:
                raise fc.StepFailed(f"{path.name}: {len(rec)} records, expected {SHELL_COUNT} shells x {DIRS}")
            shell = np.arange(len(rec), dtype=np.int64) // DIRS
            _, radii = Q.view_keys(eye_positions(rec), shell == 0)
            if not np.array_equal(detect_shells(radii), shell):
                raise fc.StepFailed(f"{path.name}: radii do not form {SHELL_COUNT} shells in record order")
            found[mesh] = str(path)
        ctx.metrics["records_per_mesh"] = SHELL_COUNT * DIRS
        return {"datasets": found}
    return Stage("dataset", fn, "check the cached v1000 datasets, their shells and the dragons' mesh sha256")


def score_stage() -> Stage:
    def fn(ctx: Context):
        stride = stride_for(int(ctx.p["views"]))
        cells: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for mesh in MESHES:
            data = load_mesh(mesh, stride)
            cells[mesh] = {}
            for split in SPLITS:
                train, held = split_masks(data["poses"], split)
                cells[mesh][split] = {}
                for seed in SEEDS:
                    res = Q.evaluate(data["keys"], data["costs"], data["sah"], data["directions"], train, held, seed,
                                     k=int(ctx.p["k_clusters"]), iters=int(CFG["kmeans_iters"]),
                                     fraction=float(CFG["calibration_fraction"]),
                                     neighbours=int(CFG["neighbours"]),
                                     agreements=tuple(float(a) for a in CFG["agreement_grid"]),
                                     quantile_count=int(CFG["distance_quantiles"]))
                    rows = res.pop("rows")
                    groups = rows["directions"]
                    draws = K.split_bootstrap_draws(len(np.unique(groups)), int(ctx.p["resamples"]),
                                                    int(CFG["bootstrap_seed"]))
                    ratio, low, high = K.ratio_ci(rows["combo_cost"], rows["sah"], groups, draws,
                                                  float(CFG["ci_level"]))
                    res.update({"ci_low": low, "ci_high": high, "ci_point": ratio})
                    cells[mesh][split][str(seed)] = res
                    ctx.metrics[f"combo_vs_sah_{mesh}_{split}_seed{seed}"] = round(float(res["combo"]), 6)
                worst = max(cells[mesh][split][str(s)]["combo"] for s in SEEDS)
                ctx.metrics[f"combo_vs_sah_worst_{mesh}_{split}"] = round(float(worst), 6)
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(cells, indent=1), encoding="utf-8")
        return {"scores": str(path)}
    return Stage("score", fn, "per mesh, split and seed: onion, k-means, hit rule, held-out scores, CI")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        cells = json.loads(Path(ctx.out["scores"]).read_text(encoding="utf-8"))
        rows = []
        for mesh in MESHES:
            worst = max(cells[mesh][GATED][str(s)]["combo"] for s in SEEDS)
            rows.append({"unit": mesh, "ratio_vs_sah": worst})
        result = GATE_SPEC.evaluate(rows, expected=len(MESHES))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 "Gated row per mesh: the worst of the k-means seeds on cap_holdout.", "",
                 "| mesh | worst combo / SAH (gated) | row ok |", "|---|---:|---|"]
        for row in rows:
            ok = "pass" if row["ratio_vs_sah"] <= CFG["gate_max_ratio"] else "fail"
            lines.append(f"| {row['unit']} | {row['ratio_vs_sah']:.5f} | {ok} |")
        lines += ["", "## Per split, seed (reported)", "",
                  "| mesh | split | seed | combo / SAH [95 % CI] | onion / SAH | k-means / SAH | best single / SAH | "
                  "per-view oracle / SAH | hit rate | agreement, distance | held-out views |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|---|---:|"]
        for mesh in MESHES:
            for split in SPLITS:
                for seed in SEEDS:
                    c = cells[mesh][split][str(seed)]
                    lines.append(f"| {mesh} | {split} | {seed} | {c['combo']:.5f} [{c['ci_low']:.5f}, {c['ci_high']:.5f}] | "
                                 f"{c['onion']:.5f} | {c['kmeans']:.5f} | {c['single']:.5f} | {c['oracle']:.5f} | "
                                 f"{c['hit_rate']:.3f} | {c['agreement']:.1f}, {c['distance']:.4f} | "
                                 f"{c['heldout_views']} |")
        lines += ["", "## What this does not say", "",
                  "- The method needs one stored tree per plane it uses. The memory of those trees and the cost of "
                  "switching between them are not counted.",
                  "- Costs are counted composites from the recorded cost vectors, not timed.",
                  "- The per-view oracle is the cheapest plane on each held-out view, found by trying all of them; "
                  "no selector can beat it.",
                  "- The baseline is SAH (the sahCost recorded per view). Best single plane is reported beside it.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", fn, "gate_summary.md + PASS/FAIL decision (GateSpec)")


PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=Params(
        common=dict(config=CFG, shells=CFG["shells"]),
        full=dict(views=DIRS, resamples=int(CFG["bootstrap_resamples"]), k_clusters=int(CFG["k_clusters"])),
        # Quick: 30 directions per shell, 200 resamples and 8 clusters. Wiring only, never a verdict.
        quick=dict(views=30, resamples=200, k_clusters=8),
    ),
    stages=[dataset_stage(), score_stage(), summary_stage()],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
