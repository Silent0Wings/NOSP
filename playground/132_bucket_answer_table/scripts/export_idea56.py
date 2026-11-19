"""
Idea 132 input: idea 56's classifier exported as the bucket table's column tables, one .npz per mesh and seed.

Table contract (one .npz per mesh and seed; one row per view; the rows are the cap_holdout split's train rows and heldout
rows only, sorted by view id):
    kind            ()     "column"
    view            (V,)   view index (int64): the dataset row, which is the view's viewpointId
    direction       (V,3)  unit view direction from the scene centre (the cap rule's direction)
    direction_id    (V,)   id of the distinct direction (int64 >= 0): np.unique over the direction rows rounded to 9
                           decimals, the inverse index; the same direction always gets the same id
    shell           (V,)   shell id 0..5 (int64): idea 56's shell_ids(view, directions)
    split           (V,)   "train" or "heldout" (str): from the state file's cap_holdout train and heldout lists
    network_answer  (V,)   int64: idea 51's pick_direct on the classifier's output, a column index into costs
    costs           (V,C)  float64: measured cost of every candidate on every view; a rejected cell is charged the
                           view's SAH cost (idea 73's _with_sah), finite and >= 0
    sah             (V,)   float64: the view's SAH cost (extra array)

Host functions reused, each loaded by path under a private name (no host file is edited or copied):
    playground/73_direction_distance_table/scripts/table_core.py : _with_sah (the charged cost rule)
    playground/56_classifier_vs_sah/scripts/classifier_core.py    : shell_ids
    playground/51_cost_model_distillation/scripts/rank_candidates.py : open_classifier, pick_direct, CANDIDATE_COUNT
    tools/training/dataset_preprocessor.py : read_dataset, NormalizationStats, compute_norm_stats,
                                             compute_unit_directions, encode_pose_direction_logdist_rot6d, CAP_DEFAULT
    playground/_shared/predict_onnx.py     : sha256_file, train_dataset_sha (the model must be bound to this dataset)

Timing inputs (2026-11-16): per seed, `<mesh>__seed<S>__timing.json` and `<mesh>__seed<S>__timing_features.f32` hold the
held-out rows' encoded features (float32, the table's held-out order), the ONNX file of the seed and the argmax decode.
Constants EXPECTED_CT and EXPECTED_CI are idea 56's run_flow constants, copied because importing run_flow runs its config.
No random draws: the export is deterministic. onnxruntime is imported inside export_idea56, not at module import.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

import bucket_answer_core as BC  # the timing-input writer (pure; no host code)

PLAYGROUND = Path(__file__).resolve().parents[2]
REPO = PLAYGROUND.parent
TABLE_SOURCE = PLAYGROUND / "73_direction_distance_table" / "scripts" / "table_core.py"
CLASSIFIER_SOURCE = PLAYGROUND / "56_classifier_vs_sah" / "scripts" / "classifier_core.py"
RANK_SOURCE = PLAYGROUND / "51_cost_model_distillation" / "scripts" / "rank_candidates.py"
TRAINING = REPO / "tools" / "training"
DATASET_SOURCE = TRAINING / "dataset_preprocessor.py"
PREDICT_SOURCE = PLAYGROUND / "_shared" / "predict_onnx.py"

EXPECTED_CT, EXPECTED_CI = 1.0, 1.2  # idea 56's run_flow constants (the frozen cost weights)
SHELLS = 6
ROUND_DECIMALS = 9
_MODULES: Dict[str, Any] = {}


def _load_by_path(private_name: str, source: Path) -> Any:
    """A host module from its file, under a private name. Registered before exec: dataclasses look the module up."""
    if not source.is_file():
        raise ValueError(f"host module missing: {source}")
    spec = importlib.util.spec_from_file_location(private_name, source)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {source}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(spec.name, None)
        raise
    return module


def _host_modules() -> Dict[str, Any]:
    """Each host module loaded once. tools/training is appended to sys.path here, not at import: dataset_preprocessor
    and predict_onnx import their own folder's modules by bare name. Appended, so it never shadows an earlier path entry."""
    if not _MODULES:
        if str(TRAINING) not in sys.path:
            sys.path.append(str(TRAINING))
        loaded = {
            "table": _load_by_path("idea132_export_idea73_table_core", TABLE_SOURCE),
            "classifier": _load_by_path("idea132_export_idea56_classifier_core", CLASSIFIER_SOURCE),
            "rank": _load_by_path("idea132_export_idea51_rank_candidates", RANK_SOURCE),
            "dataset": _load_by_path("idea132_export_dataset_preprocessor", DATASET_SOURCE),
            "predict": _load_by_path("idea132_export_predict_onnx", PREDICT_SOURCE),
        }
        _MODULES.update(loaded)
    return _MODULES


def _cfg(cfg: dict, key: str) -> Any:
    if key not in cfg:
        raise ValueError(f"cfg has no {key!r} (expected under exports_not_built.idea56 in configs/bucket_answer.json)")
    return cfg[key]


def _file(path: Path, what: str) -> Path:
    if not path.is_file():
        raise ValueError(f"{what} is missing: {path}")
    return path


def _split_rows(state_path: Path, split: str, dataset: Path, count: int) -> Tuple[np.ndarray, np.ndarray]:
    """The cap_holdout train and heldout rows from idea 56's state.json: stages.prepare.outputs.splits.<split>.
    Also checks that the state was built on this dataset."""
    state = json.loads(state_path.read_text(encoding="utf-8"))
    stages = state.get("stages", {})
    try:
        built_on = Path(stages["dataset"]["outputs"]["dataset"])
        info = stages["prepare"]["outputs"]["splits"][split]
        train = np.asarray(info["train"], np.int64)
        heldout = np.asarray(info["heldout"], np.int64)
    except (KeyError, TypeError) as exc:
        raise ValueError(f"{state_path} has no stages.prepare.outputs.splits.{split} (missing {exc})") from exc
    if built_on.resolve() != dataset.resolve():
        raise ValueError(f"{state_path} was built on {built_on}, not on {dataset}")
    if train.size == 0 or heldout.size == 0:
        raise ValueError(f"{split}: {train.size} train and {heldout.size} heldout rows; both are needed")
    if train.min() < 0 or heldout.min() < 0 or max(train.max(), heldout.max()) >= count:
        raise ValueError(f"{split}: split rows fall outside the dataset's {count} views")
    if np.intersect1d(train, heldout).size:
        raise ValueError(f"{split}: a view is both train and heldout")
    return train, heldout


def _onnxruntime() -> Any:
    """The CPU runtime the classifier runs on. Imported here, not at module import."""
    import onnxruntime as ort  # noqa: WPS433
    return ort


def export_idea56(cfg: dict, out_dir: Path, mesh: str, seeds: Sequence[int]) -> list[Path]:
    """Writes out_dir / f"{mesh}__seed{S}.npz" for each seed S and returns the written paths.

    cfg keys read: "dataset" (.nospds, relative to the repo root), "state" (idea 56's state.json), "split" (the split name,
    "cap_holdout"), "models" (a template with "<S>" for the seed), "norm_stats" (the split's normalisation json)."""
    dataset_rel = _cfg(cfg, "dataset")
    state_rel = _cfg(cfg, "state")
    split = str(_cfg(cfg, "split"))
    template = str(_cfg(cfg, "models"))
    norm_rel = _cfg(cfg, "norm_stats")
    if "<S>" not in template:
        raise ValueError(f"cfg 'models' template {template!r} has no <S> for the seed")
    seed_list = [int(s) for s in seeds]
    if not seed_list:
        raise ValueError("no seeds given")
    if not str(mesh):
        raise ValueError("mesh name is empty")

    dataset = _file(REPO / str(dataset_rel), "dataset")
    state_path = _file(REPO / str(state_rel), "idea 56 state.json")
    norm_path = _file(REPO / str(norm_rel), "normalisation stats")
    models = {s: _file(REPO / template.replace("<S>", str(s)), f"classifier model for seed {s}") for s in seed_list}
    provenance_path = Path(str(dataset) + ".provenance.json")
    _file(provenance_path, "dataset provenance")
    _onnxruntime()

    mods = _host_modules()
    out_dir.mkdir(parents=True, exist_ok=True)

    prov = json.loads(provenance_path.read_text(encoding="utf-8"))
    if abs(float(prov["ct"]) - EXPECTED_CT) > 1e-6 or abs(float(prov["ci"]) - EXPECTED_CI) > 1e-6:
        raise ValueError(f"{dataset.name} was measured with Ct {prov['ct']}, Ci {prov['ci']}; "
                         f"the table needs Ct {EXPECTED_CT}, Ci {EXPECTED_CI}")
    directions = int(prov["orbit_view_count"])

    _, records = mods["dataset"].read_dataset(dataset)
    count = len(records)
    if directions < 1 or count != directions * SHELLS:
        raise ValueError(f"{dataset.name} has {count} views; expected {directions} directions x {SHELLS} shells")
    if not (np.asarray(records["pose"]["viewpointId"]) == np.arange(count)).all():
        raise ValueError("the dataset's view ids are not its row numbers; the costs would go to the wrong views")
    costs_all = np.asarray(records["costVector"], np.float64)
    sah_all = np.asarray(records["sahCost"], np.float64)
    if costs_all.ndim != 2 or costs_all.shape[1] != mods["rank"].CANDIDATE_COUNT:
        raise ValueError(f"cost vector is {costs_all.shape}; expected (V, {mods['rank'].CANDIDATE_COUNT})")

    train_rows, heldout_rows = _split_rows(state_path, split, dataset, count)
    rows = np.sort(np.concatenate([train_rows, heldout_rows]))
    is_heldout = np.isin(rows, heldout_rows)
    split_label = np.array(["heldout" if h else "train" for h in is_heldout])

    # The cap rule's own stats (make_splits was given compute_norm_stats(records)), so the directions are the split's.
    stats_all = mods["dataset"].compute_norm_stats(records)
    direction_all = mods["dataset"].compute_unit_directions(records, stats_all)
    direction = direction_all[rows]
    cap = float(mods["dataset"].CAP_DEFAULT)
    if not (direction[is_heldout, 1] > cap).all() or not (direction[~is_heldout, 1] <= cap).all():
        raise ValueError(f"{split}: the train and heldout rows do not match the cap rule (y > {cap})")
    rounded = np.round(direction, ROUND_DECIMALS)
    _, inverse = np.unique(rounded, axis=0, return_inverse=True)
    direction_id = np.asarray(inverse, np.int64).reshape(-1)
    if set(direction_id[~is_heldout]) & set(direction_id[is_heldout]):
        raise ValueError(f"{split}: a held-out direction is also a training direction")

    shell = np.asarray(mods["classifier"].shell_ids(rows, directions), np.int64)
    if shell.min() < 0 or shell.max() >= SHELLS:
        raise ValueError(f"shell ids {shell.min()}..{shell.max()} are outside 0..{SHELLS - 1}")

    # The charged cost rule: idea 73's _with_sah substitutes the view's SAH for every rejected (non-finite) cell.
    costs = np.asarray(mods["table"]._with_sah(costs_all, sah_all, rows), np.float64)
    sah = np.asarray(sah_all[rows], np.float64)
    if not np.all(np.isfinite(costs)) or np.any(costs < 0):
        raise ValueError("charged costs must be finite and >= 0")
    if not np.all(np.isfinite(sah)) or np.any(sah < 0):
        raise ValueError("SAH costs must be finite and >= 0")

    norm = mods["dataset"].NormalizationStats.load(norm_path)
    encoded = mods["dataset"].encode_pose_direction_logdist_rot6d(records[rows], norm)
    dataset_sha = mods["predict"].sha256_file(dataset)

    # Timing inputs (added 2026-11-16): the held-out rows' features, in the table's held-out order, for the lookup tool.
    encoded_ho = np.asarray(encoded)[is_heldout]

    written: List[Path] = []
    for seed in seed_list:
        graph = models[seed]
        if mods["predict"].train_dataset_sha(graph) != dataset_sha:
            raise ValueError(f"{graph} is not bound to {dataset}: its picks would not come from this dataset")
        classifier = mods["rank"].open_classifier(graph)
        answer = np.array([mods["rank"].pick_direct(encoded[i], classifier) for i in range(rows.size)], np.int64)
        if answer.min() < 0 or answer.max() >= costs.shape[1]:
            raise ValueError(f"seed {seed}: network_answer is outside the {costs.shape[1]} columns")
        target = out_dir / f"{mesh}__seed{seed}.npz"
        np.savez(target, kind=np.array("column"), view=rows.astype(np.int64), direction=direction.astype(np.float64),
                 direction_id=direction_id, shell=shell, split=split_label, network_answer=answer,
                 costs=costs, sah=sah)
        BC.write_timing_inputs(out_dir, mesh, seed, "column", onnx=graph.resolve(), features=encoded_ho,
                               out_dim=int(costs.shape[1]), decode="argmax")
        written.append(target)
    return written
