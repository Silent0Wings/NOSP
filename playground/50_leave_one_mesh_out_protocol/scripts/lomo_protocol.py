"""
Idea 50: the leave-one-mesh-out protocol, as a module other ideas import.

Everything here is measurement-free bookkeeping: which meshes form which fold, the proof that a fold's
training data holds nothing of its held-out mesh, and the shape of one gate row. It imports only numpy
and the standard library, no torch, no playground module and no C++ tool, so it is safe to import from
any flow (idea 49 will). Costs come from the caller's real tool runs.

An importing flow does this, once per fold and seed:

    cfg = load_config()                                      # configs/meshes.json of this idea
    paths = checked_mesh_paths(cfg.meshes, repo_root)        # refuses a mesh that changed
    for fold in folds(mesh_names(cfg.meshes)):
        manifest = fold_manifest(fold, entries)              # entries: manifest_entry(...) per mesh
        assert_no_mesh_leak(fold, manifest)                  # raises MeshLeak
        batches = pool_by_mesh(fold, batches_by_mesh)        # the held-out mesh's views cannot enter
        ... train on `batches`, score the model on fold.held_out with a real tool ...
        rows.append(row(fold, seed, pooled(model_costs), pooled(heuristic_costs)))
    GATE_SPEC.evaluate(rows, expected=len(all_folds) * len(seeds))

`row` writes the metric RATIO_METRIC, so a GateSpec criterion on that name reads it. This module decides
nothing: the deciding stage of the importing flow does, through GateSpec.evaluate and ctx.decide_gate.
Importing it does not make the protocol binding on anyone; that is an owner decision.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence, Tuple, TypeVar

import numpy as np

CONFIG = Path(__file__).resolve().parents[1] / "configs" / "meshes.json"
RATIO_METRIC = "ratio_vs_heuristic"
#: Pooled views of several meshes share one integer key: mesh position * stride + view.
VIEW_KEY_STRIDE = 1_000_000

Batch = TypeVar("Batch")


class MeshLeak(ValueError):
    """A fold's training data holds something of its held-out mesh, or is not what the fold names."""


class MeshChanged(ValueError):
    """A mesh file is missing, or is not the bytes configs/meshes.json pins."""


# -- the config -------------------------------------------------------------------------

@dataclass(frozen=True)
class Mesh:
    name: str
    path: str    # relative to the repository root
    sha256: str  # of the file at `path`


@dataclass(frozen=True)
class Config:
    meshes: Tuple[Mesh, ...]
    levels: int
    baseline_levels: int
    label_depth: int
    split_seed: int
    max_ratio_vs_heuristic: float


def load_config(path: Path = CONFIG) -> Config:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    meshes = tuple(Mesh(str(m["name"]), str(m["path"]), str(m["sha256"])) for m in raw["meshes"])
    folds(mesh_names(meshes))  # refuses a list that cannot make folds
    levels, label_depth = int(raw["levels"]), int(raw["label_depth"])
    if not 1 <= levels <= label_depth:
        raise ValueError(f"{path}: levels {levels}, label depth {label_depth}: a model cannot predict below its labels")
    return Config(meshes, levels, int(raw["baseline_levels"]), label_depth, int(raw["split"]["seed"]),
                  float(raw["gate"]["max_ratio_vs_heuristic"]))


def mesh_names(meshes: Sequence[Mesh]) -> List[str]:
    return [m.name for m in meshes]


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def checked_mesh_paths(meshes: Sequence[Mesh], repo_root: Path) -> Dict[str, Path]:
    """{name: absolute path}, or MeshChanged. No mesh is generated here: what a fold means rests on the
    bytes the config pins."""
    out: Dict[str, Path] = {}
    for mesh in meshes:
        path = Path(repo_root) / mesh.path
        if not path.is_file():
            raise MeshChanged(f"{mesh.name}: {path} does not exist")
        sha = sha256_of(path)
        if sha != mesh.sha256:
            raise MeshChanged(f"{mesh.name}: {path} has sha256 {sha}; the config pins {mesh.sha256}")
        out[mesh.name] = path
    return out


# -- folds ------------------------------------------------------------------------------

@dataclass(frozen=True)
class Fold:
    held_out: str
    train: Tuple[str, ...]


def folds(meshes: Sequence[str]) -> List[Fold]:
    """One fold per mesh, in the given order, each training on all the others in that order. Raises
    ValueError on a repeated name or fewer than two meshes, and MeshLeak if a fold were not disjoint."""
    names = [str(m) for m in meshes]
    if len(names) < 2:
        raise ValueError(f"{len(names)} mesh(es) cannot make a leave-one-out fold")
    if len(set(names)) != len(names):
        raise ValueError(f"a mesh is listed twice: {names}")
    out = [Fold(name, tuple(other for other in names if other != name)) for name in names]
    for fold in out:
        if fold.held_out in fold.train:
            raise MeshLeak(f"fold {fold.held_out} trains on its held-out mesh")
    return out


def manifest_entry(mesh: str, mesh_path: Path, data_path: Path) -> Dict[str, str]:
    """What one mesh's data is, by content: the mesh file and the file its labels are in. Hash the files
    actually read, since the manifest is the evidence of what a model trained on."""
    return {"mesh": str(mesh), "mesh_sha256": sha256_of(mesh_path), "data_sha256": sha256_of(data_path)}


def fold_manifest(fold: Fold, entries: Mapping[str, Mapping[str, str]]) -> Dict:
    """{"held_out": entry, "train": [entry, ...]} for a fold, from {mesh: manifest_entry(...)}."""
    return {"held_out": dict(entries[fold.held_out]), "train": [dict(entries[name]) for name in fold.train]}


def assert_no_mesh_leak(fold: Fold, dataset_manifest: dict) -> None:
    """Raises MeshLeak unless the manifest's training entries are exactly fold.train, its held-out entry
    is fold.held_out, and no training entry shares a name, a mesh file or a data file with the held-out
    mesh. Comparing content also catches one mesh's bytes under another name."""
    held = dataset_manifest["held_out"]
    train = dataset_manifest["train"]
    if held["mesh"] != fold.held_out:
        raise MeshLeak(f"the manifest holds out {held['mesh']}; the fold holds out {fold.held_out}")
    names = [entry["mesh"] for entry in train]
    if sorted(names) != sorted(fold.train):
        raise MeshLeak(f"the manifest trains on {names}; the fold trains on {list(fold.train)}")
    for entry in train:
        for key in ("mesh", "mesh_sha256", "data_sha256"):
            if entry[key] == held[key]:
                raise MeshLeak(f"training entry {entry['mesh']} has the {key} of held-out mesh {fold.held_out}: {entry[key]}")


# -- views ------------------------------------------------------------------------------

def split_views(view_count: int, holdout: int, seed: int) -> Tuple[List[int], List[int]]:
    """(training views, held-out views) by view index: tools/training/train_recursive_predictor.py's own
    split, restated because importing that script breaks the integrity check (its run_seed seeds numpy
    outside a function the rule-9 scan allows). tests/test_lomo_protocol.py compares the two."""
    if int(view_count) < 2:
        raise ValueError(f"{view_count} view(s) cannot be split")
    count = max(1, min(int(holdout), int(view_count) - 1))
    order = np.random.default_rng(int(seed)).permutation(int(view_count))
    return sorted(int(i) for i in order[count:]), sorted(int(i) for i in order[:count])


def pool_by_mesh(fold: Fold, by_mesh: Mapping[str, Mapping[int, Batch]]) -> Dict[int, Batch]:
    """One {key: batch} of fold.train's views, keys ascending by mesh then view, so a trainer that sorts
    its views meets them in the order of fold.train. Only fold.train's names are read, so nothing of
    the held-out mesh can enter, whatever `by_mesh` holds."""
    pooled_views: Dict[int, Batch] = {}
    for position, name in enumerate(fold.train):
        for view, batch in by_mesh[name].items():
            if not 0 <= int(view) < VIEW_KEY_STRIDE:
                raise ValueError(f"{name} view {view} does not fit the key stride {VIEW_KEY_STRIDE}")
            pooled_views[position * VIEW_KEY_STRIDE + int(view)] = batch
    return pooled_views


def pooled(costs: Mapping[int, float], views: Optional[Sequence[int]] = None) -> float:
    """Sum of `costs` over `views` (over every view when None), refused unless every value exists and is
    finite and the sum is positive: a ratio against it must mean something."""
    chosen = list(costs) if views is None else list(views)
    missing = [v for v in chosen if v not in costs]
    if missing:
        raise ValueError(f"no measured cost for view(s) {missing[:8]}")
    values = [float(costs[v]) for v in chosen]
    if not values or not all(math.isfinite(v) for v in values) or sum(values) <= 0.0:
        raise ValueError(f"costs over {len(values)} view(s) are empty, non-finite or not positive")
    return float(sum(values))


# -- one gate row -----------------------------------------------------------------------

def unit_name(fold: Fold, seed: int) -> str:
    return f"{fold.held_out} x seed {int(seed)}"


def row(fold: Fold, seed: int, cost: float, baseline: float) -> dict:
    """One gate row: pooled model cost and pooled baseline cost, on `fold.held_out`, for a model trained
    with `seed` on `fold.train`. A non-finite or non-positive cost is refused rather than turned into a
    FAIL, since it is a broken measurement and not a result."""
    cost, baseline = float(cost), float(baseline)
    if not (math.isfinite(cost) and math.isfinite(baseline)) or cost <= 0.0 or baseline <= 0.0:
        raise ValueError(f"{unit_name(fold, seed)}: pooled cost {cost}, baseline {baseline} is not a measurement")
    return {"unit": unit_name(fold, seed), "mesh": fold.held_out, "seed": int(seed), "train_meshes": list(fold.train),
            "cost": cost, "baseline": baseline, RATIO_METRIC: cost / baseline}
