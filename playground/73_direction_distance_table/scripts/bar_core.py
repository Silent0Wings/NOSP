"""
Shared bar for ideas 73-76: datasets, the cap split, the panel, the gate row and the gate sentence.

Frozen interface (plan .ignore/implementation/plan_enhance_top_ideas.md, section 4). Ideas 74, 75 and 76 import
this file by path. Nothing here reads a cap view for tuning or fitting: `inner_cap_rows` and the fit functions take
training rows only; cap rows are touched by `bar_row` and `panel_on` (scoring) alone.

Data
    dataset     idea 72's cached .nospds, read through the path in playground/_output/72_baseline_panel/full/state.json
                (stage `measure`, output `measured`, key `dataset`).
    views       240 directions x 6 shells = 1440 views; direction_id = viewpointId % 240, shell_id = viewpointId // 240
                (idea 56's classifier_core.direction_ids / shell_ids). Shell index 2 is the 1.0 radius scale.
    key pose    from the rig target in 02_measure/<mesh>/poses.csv (columns px..pz, tx..tz, radius; comment line first):
                key_direction = unit(p - t); key_log_radius = log(radius) - log(radius of the same direction at the
                shell-1.0 scale), so it is MESH-RELATIVE (0 at shell index 2; a ratio of radii, not a metre value).
    cost        costVector with every non-finite entry set to +inf (a rejected plane). sah is sahCost.
    cap split   make_splits(records, "cap_holdout", stats=compute_norm_stats(records)), as idea 56 does; the training
                rows are parts.train plus parts.val; shared directions must be empty.
Panel
    02_measure/<mesh>/costs.npz, one array per view in view order, for the eight MEMBERS. Keys with a "." (A.*) and
    tool.* / dataset_sah are not members and are never read here.
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
PLAYGROUND = IDEA.parent
REPO = PLAYGROUND.parent
STATE = PLAYGROUND / "_output" / "72_baseline_panel" / "full" / "state.json"
PANEL_DIR = PLAYGROUND / "_output" / "72_baseline_panel" / "full" / "02_measure"
TRAINING = REPO / "tools" / "training"
SHARED = PLAYGROUND / "_shared"
CLASSIFIER_DIR = PLAYGROUND / "56_classifier_vs_sah" / "scripts"
CACHE_DIR = PLAYGROUND / "69_classifier_onion_cache" / "scripts"

# Appended, never inserted: this folder's own modules win on a name clash.
for _folder in (TRAINING, SHARED, CLASSIFIER_DIR, CACHE_DIR):
    if str(_folder) not in sys.path:
        sys.path.append(str(_folder))

import classifier_core as K  # noqa: E402  (idea 56: bootstrap, ratios, shared directions)
import cache_core as Q  # noqa: E402  (idea 69: inner_cap_directions, scored_cost)

MESHES: Tuple[str, ...] = ("high_depth_complexity", "elongated_diagonal", "ellipsoid_cluster", "curved_torus",
                           "suzane_lvl_1", "bunny", "dragon_res4", "dragon_res3", "crytek_sponza")
MEMBERS: Tuple[str, ...] = ("default-sah", "flatbvh-sah", "tinybvh", "bvh-index", "uniform-grid", "rtree",
                            "pca-oriented", "lbvh")
DIRECTIONS = 240
SHELLS = 6
VIEWS = DIRECTIONS * SHELLS
CANDIDATES = 153
UNIT_SHELL = 2  # the shell whose radius scale is 1.0 in "0.4,0.6,1,2,4,8"
CI_RESAMPLES = 10000
CI_SEED = 20261109
CI_LEVEL = 0.95
INNER_CAP_FRACTION = 0.15
GATE_MIN_MESHES = 8
MIN_PANEL_FRACTION = 0.5

# Files of other ideas that this bar imports. Pins are recorded by hand from `sha256sum` of the file and checked by
# the flow (run_flow.py, stage `pins`). An empty value is "not recorded yet": the flow then ends INCOMPLETE.
PINNED: Dict[str, str] = {
    "56_classifier_vs_sah/scripts/classifier_core.py": "1a6034337ab47667a3757a9244d29889dcb44f7242671c8426b5e8f48e40edd9",
    "69_classifier_onion_cache/scripts/cache_core.py": "6ded01f3e06bb639ede56fd2a3cb36782e956a15d571c681a5495cdf1079e1ce",
}

# The sentence of plan section 2, verbatim. Every idea in the 73-76 set uses this same sentence.
GATE = ("for every mesh measured, at least 8 meshes, taking the worst of 3 seeds where the idea has seeds: on the "
        "held-out unseen directions (cap_holdout), pooled cost / pooled default SAH cost < 1, the upper end of its "
        "95 % bootstrap CI over whole directions < 1, and the pooled cost is below that of more than half of the "
        "measured panel members on that mesh, on the same views and rays.")


@dataclass
class MeshData:
    records: np.ndarray        # the structured dataset records (read only)
    cost: np.ndarray           # (views, 153) float64; +inf where the plane was rejected
    sah: np.ndarray            # (views,) default SAH cost (sahCost)
    direction_id: np.ndarray   # (views,) viewpointId % 240
    shell_id: np.ndarray       # (views,) viewpointId // 240
    key_direction: np.ndarray  # (views, 3) unit(p - t) from the rig target
    key_log_radius: np.ndarray  # (views,) log(radius) - log(radius at the shell-1.0 scale of the same direction)
    train_rows: np.ndarray     # sorted rows: parts.train and parts.val (never the cap)
    cap_rows: np.ndarray       # the held-out cap rows (parts.test)
    dataset_path: Path


# -- exceptions: the engine's own classes, imported late so the pure rules load without the pipeline ----------

def _incomplete(message: str) -> None:
    from pipeline import Incomplete  # type: ignore
    raise Incomplete(message)


def _step_failed(message: str) -> None:
    import flow_common as fc  # type: ignore
    raise fc.StepFailed(message)


# -- pins -------------------------------------------------------------------------------------------

def pin_problems() -> List[str]:
    """One line per reused file that is missing, unrecorded or no longer matches its pin. Empty when all match."""
    problems: List[str] = []
    for rel, pinned in PINNED.items():
        path = PLAYGROUND / rel
        if not path.is_file():
            problems.append(f"{rel}: missing")
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if not pinned:
            problems.append(f"{rel}: sha256 {digest} is not recorded in PINNED yet")
        elif digest != pinned:
            problems.append(f"{rel}: sha256 {digest}, pinned {pinned}")
    return problems


# -- dataset and pose loading -------------------------------------------------------------------------

def dataset_path(mesh: str) -> Path:
    """The cached dataset of `mesh`, as recorded by idea 72's measure stage. Raises Incomplete when absent."""
    if mesh not in MESHES:
        raise ValueError(f"{mesh!r} is not one of the nine meshes")
    if not STATE.is_file():
        _incomplete(f"{STATE} is missing: idea 72's full run must exist before ideas 73-76 can read its datasets")
    measured = json.loads(STATE.read_text(encoding="utf-8"))["stages"]["measure"]["outputs"]["measured"]
    if mesh not in measured:
        _incomplete(f"{mesh} was not measured by idea 72 (skipped or missing); the gate needs every mesh")
    path = Path(measured[mesh]["dataset"])
    if not path.is_file():
        _incomplete(f"{mesh}: dataset {path} is not on disk")
    return path


def key_poses(mesh: str) -> Tuple[np.ndarray, np.ndarray]:
    """(key_direction (views, 3), radius (views,)) from the rig target of idea 72's poses.csv, in view order."""
    path = PANEL_DIR / mesh / "poses.csv"
    if not path.is_file():
        _incomplete(f"{path} is missing (idea 72's measure stage writes it)")
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(line for line in f if not line.startswith("#")))
    if len(rows) != VIEWS:
        _step_failed(f"{mesh}: poses.csv has {len(rows)} rows, expected {VIEWS}")
    eye = np.array([[float(r[k]) for k in ("px", "py", "pz")] for r in rows], np.float64)
    target = np.array([[float(r[k]) for k in ("tx", "ty", "tz")] for r in rows], np.float64)
    radius = np.array([float(r["radius"]) for r in rows], np.float64)
    rel = eye - target
    norms = np.linalg.norm(rel, axis=1)
    if (norms <= 1e-12).any() or not (radius > 0.0).all():
        _step_failed(f"{mesh}: a pose has a zero offset or a non-positive radius")
    direction = rel / norms[:, None]
    # view = shell * 240 + direction, so the direction is the same on every shell (OrbitRig): a check on row order.
    by_shell = direction.reshape(SHELLS, DIRECTIONS, 3)
    drift = float(np.linalg.norm(by_shell - by_shell[:1], axis=2).max())
    if drift > 1e-4:
        _step_failed(f"{mesh}: the poses are not in view order (a direction differs by {drift:.2e} across shells)")
    return direction, radius


def load_mesh(mesh: str) -> MeshData:
    """Measured per-view data of one mesh: costs, SAH, ids, key pose and the cap split. Reads no panel file."""
    from nosp_schema import load_nosp_dataset  # type: ignore
    from dataset_preprocessor import compute_norm_stats, make_splits  # type: ignore

    path = dataset_path(mesh)
    _, records = load_nosp_dataset(path)
    if len(records) != VIEWS:
        _step_failed(f"{mesh}: the dataset has {len(records)} views, expected {VIEWS}")
    ids = np.asarray(records["pose"]["viewpointId"], np.int64)
    if not np.array_equal(ids, np.arange(VIEWS)):
        _step_failed(f"{mesh}: the view ids are not the row numbers; costs would be read against the wrong views")
    cost = np.asarray(records["costVector"], np.float64).copy()
    if cost.shape != (VIEWS, CANDIDATES):
        _step_failed(f"{mesh}: costVector is {cost.shape}, expected {(VIEWS, CANDIDATES)}")
    cost[~np.isfinite(cost)] = np.inf
    sah = np.asarray(records["sahCost"], np.float64)
    if not np.isfinite(sah).all() or (sah <= 0.0).any():
        _step_failed(f"{mesh}: sahCost has a non-finite or non-positive value")
    parts = make_splits(records, "cap_holdout", stats=compute_norm_stats(records))
    train_rows = np.sort(np.concatenate([np.asarray(parts.train, np.int64), np.asarray(parts.val, np.int64)]))
    cap_rows = np.sort(np.asarray(parts.test, np.int64))
    if not len(train_rows) or not len(cap_rows):
        _step_failed(f"{mesh}: {len(train_rows)} training and {len(cap_rows)} cap views")
    shared = K.shared_directions(train_rows, cap_rows, DIRECTIONS)
    if shared:
        _step_failed(f"{mesh}: {len(shared)} cap directions are also training directions, e.g. {shared[:8]}")
    direction, radius = key_poses(mesh)
    direction_id = np.arange(VIEWS, dtype=np.int64) % DIRECTIONS
    shell_id = np.arange(VIEWS, dtype=np.int64) // DIRECTIONS
    base = radius.reshape(SHELLS, DIRECTIONS)[UNIT_SHELL]
    key_log_radius = np.log(radius) - np.log(base)[direction_id]
    return MeshData(records=records, cost=cost, sah=sah, direction_id=direction_id, shell_id=shell_id,
                    key_direction=direction, key_log_radius=key_log_radius, train_rows=train_rows,
                    cap_rows=cap_rows, dataset_path=path)


def inner_cap_rows(data: MeshData, fraction: float = INNER_CAP_FRACTION) -> Tuple[np.ndarray, np.ndarray]:
    """(fit rows, inner-cap rows), both inside train_rows and direction-disjoint.

    The inner cap is the top `fraction` of TRAINING directions by height (idea 69's inner_cap_directions). Height is
    the y unit direction against the centre of the training views only, so no cap view enters this choice."""
    from dataset_preprocessor import compute_norm_stats, compute_unit_directions  # type: ignore

    rows = data.train_rows
    stats = compute_norm_stats(data.records[rows])
    height = compute_unit_directions(data.records[rows], stats)[:, 1]
    inner_dirs = Q.inner_cap_directions(data.direction_id[rows], height, fraction)
    in_inner = np.isin(data.direction_id[rows], inner_dirs)
    return rows[~in_inner], rows[in_inner]


def interleaved_rows(data: MeshData) -> Tuple[np.ndarray, np.ndarray]:
    """(training rows, held-out rows) of make_splits(records, "interleaved", stats=compute_norm_stats(records)).

    Training is parts.train plus parts.val; the held-out rows are parts.test. Reads records only (positions, for the
    stats and the split), never a cost. Direction-disjoint: the held-out rule is pose index % 10 == 5, and 240 is a
    multiple of 10, so a held-out direction is held out at every shell. Raises StepFailed if it is not."""
    from dataset_preprocessor import compute_norm_stats, make_splits  # type: ignore

    parts = make_splits(data.records, "interleaved", stats=compute_norm_stats(data.records))
    train = np.sort(np.concatenate([np.asarray(parts.train, np.int64), np.asarray(parts.val, np.int64)]))
    held = np.sort(np.asarray(parts.test, np.int64))
    if not len(train) or not len(held):
        _step_failed(f"interleaved split: {len(train)} training and {len(held)} held-out views")
    shared = K.shared_directions(train, held, DIRECTIONS)
    if shared:
        _step_failed(f"interleaved split: {len(shared)} held-out directions are also training directions, e.g. {shared[:8]}")
    return train, held


def panel_on(mesh: str, rows: np.ndarray) -> Dict[str, np.ndarray]:
    """member -> per-row counted cost of the panel on `rows` (the same views and rays as the method's costs)."""
    path = PANEL_DIR / mesh / "costs.npz"
    if not path.is_file():
        _incomplete(f"{path} is missing (idea 72's measure stage writes it)")
    rows = np.asarray(rows, np.int64)
    out: Dict[str, np.ndarray] = {}
    with np.load(path) as z:
        absent = [m for m in MEMBERS if m not in z.files]
        if absent:
            _step_failed(f"{mesh}: costs.npz has no column for {absent}")
        for member in MEMBERS:
            column = np.asarray(z[member], np.float64)
            if column.shape != (VIEWS,):
                _step_failed(f"{mesh}: panel column {member} has shape {column.shape}, expected {(VIEWS,)}")
            if not np.isfinite(column).all():
                _step_failed(f"{mesh}: panel column {member} has a non-finite cost; a member must count every view")
            out[member] = column[rows]
    return out


# -- scoring -------------------------------------------------------------------------------------------

def scored_cost(data: MeshData, rows: np.ndarray, picks: np.ndarray) -> np.ndarray:
    """Per-row cost of a pick (a candidate index per row). A rejected plane scores as the default SAH tree."""
    rows = np.asarray(rows, np.int64)
    picks = np.asarray(picks, np.int64)
    if picks.shape != rows.shape:
        raise ValueError(f"{picks.shape} picks for {rows.shape} rows")
    if picks.size and ((picks < 0).any() or (picks >= CANDIDATES).any()):
        raise ValueError("a pick is outside the 153 candidates")
    return Q.scored_cost(data.cost, data.sah, picks, rows)


def bar_row(mesh: str, cost: np.ndarray, data: MeshData, rows: np.ndarray,
            panel: Mapping[str, np.ndarray]) -> Dict[str, Any]:
    """The gate row of one mesh, from per-row costs of a method on `rows`.

    ratio_vs_sah       pooled method cost / pooled default SAH cost on rows
    ci_upper           upper end of the 95 % bootstrap CI over whole directions (idea 56's ratio_ci, 10000 resamples,
                       seed 20261109)
    panel_beaten       how many panel members the pooled method cost is STRICTLY below (an integer count)
    panel_members      how many members the panel has (8)
    panel_beaten_fraction  panel_beaten / panel_members
    best_member        the panel member with the lowest pooled cost (first in MEMBERS order on a tie)
    ratio_vs_best_member   pooled method cost / pooled cost of best_member
    rank_among_panel   1 + the number of members strictly below the method (1 means the method is the cheapest)
    panel_beaten_names the members beaten, for the report
    """
    cost = np.asarray(cost, np.float64)
    rows = np.asarray(rows, np.int64)
    if cost.shape != rows.shape:
        raise ValueError(f"{cost.shape} costs for {rows.shape} rows")
    baseline = data.sah[rows]
    dirs = data.direction_id[rows]
    draws = K.split_bootstrap_draws(len(np.unique(dirs)), CI_RESAMPLES, CI_SEED)
    _, _, upper = K.ratio_ci(cost, baseline, dirs, draws, CI_LEVEL)
    pooled_method = float(cost.sum())
    members = [m for m in MEMBERS if m in panel]
    if not members:
        raise ValueError(f"{mesh}: the panel is empty")
    pooled = {m: float(np.sum(np.asarray(panel[m], np.float64))) for m in members}
    beaten = [m for m in members if pooled_method < pooled[m]]
    best = min(members, key=lambda m: pooled[m])
    best_pooled = pooled[best]
    return {"unit": mesh,
            "ratio_vs_sah": K.pooled_ratio(cost, baseline),
            "ci_upper": float(upper),
            "panel_beaten": len(beaten),
            "panel_members": len(members),
            "panel_beaten_fraction": len(beaten) / len(members),
            "best_member": best,
            "ratio_vs_best_member": pooled_method / best_pooled if best_pooled > 0.0 else float("nan"),
            "rank_among_panel": 1 + sum(1 for m in members if pooled[m] < pooled_method),
            "panel_beaten_names": beaten,
            "pooled_cost": pooled_method,
            "pooled_sah": float(baseline.sum()),
            "rows": int(len(rows)),
            "directions": int(len(np.unique(dirs)))}


# -- the gate -------------------------------------------------------------------------------------------

def make_gate_spec(model_scored: bool = False, min_seeds_full: int = 1):
    """The GateSpec of the four ideas. Idea 73 and 75 pass model_scored=False; idea 74 passes True (a trained model).
    min_views_full is DIRECTIONS (240) for every idea."""
    from gate_spec import Criterion, GateSpec  # type: ignore

    return GateSpec(
        quantifier="every", unit="mesh",
        criteria=(Criterion("ratio_vs_sah", "<", 1.0),
                  Criterion("ci_upper", "<", 1.0),
                  Criterion("panel_beaten_fraction", ">", MIN_PANEL_FRACTION)),
        quantifier_phrase="for every mesh measured",
        min_units=GATE_MIN_MESHES,
        model_scored=bool(model_scored),
        baseline="default SAH tree, counted on the same cap views and rays; the panel members are the third criterion",
        min_views_full=DIRECTIONS, min_seeds_full=int(min_seeds_full),
        notes="pooled counted cost (node tests x 1.0 + triangle tests x 1.2) over the cap_holdout views, per mesh; the "
              "upper CI bound over whole directions; the best constant, oracle, per-shell ratios and the not-charged "
              "costs are reported beside the gate, never gated; interleaved is reported, not gated")
