"""
Export Model 1 predictions for the held-out test splits (milestone M2).

Reads the ground-truth dataset with the repo's own schema reader, recomputes
pose normalization exactly as training did (dataset_preprocessor.
compute_norm_stats -> normalize_poses), rebuilds Model 1 with the repo's own
constructor (nosp_train.model1.model_from_config) from
configs/model1_generalizer.yaml, loads a run's checkpoints/best.npz state
dict (the CheckpointStore layout: npz keys ARE the state_dict keys), runs
inference on BOTH held-out test splits and writes headerless CSVs:

    <outdir>/m2_predictions_interleaved.csv
    <outdir>/m2_predictions_cap_holdout.csv

Row format (no header line; the C++ parser uses std::stoul with no header
handling, so a literal "viewId,axis,offset" line would throw):

    <viewId>,<axis>,<offset>

    viewId = pose.viewpointId (integer)
    axis   = argmax(axis_logits) -> 0, 1 or 2
    offset = split_offset head (continuous float in [0,1], already
             sigmoid-squashed by the model)

Leading '#' comment lines carry provenance and are skipped by the C++ reader
(blank lines and '#' lines are ignored there).

Split rules come straight from dataset_preprocessor.make_splits:
    interleaved : test = i % 10 == 5          (n=500)
    cap_holdout : test = unit-direction y > 0.7 (n=750)

Default checkpoints (chosen by acceptance.json, see notes in the summary):
    interleaved : model1_generalizer_20261002-211128 (passed, lowest offset
                  MAE 0.01691 among passed interleaved runs)
    cap_holdout : model1_cost_aware_20261002-211347  (passed, lowest offset
                  MAE 0.02639 among passed cap_holdout runs; architecture is
                  identical to model1_generalizer.yaml: width 128, depth 4,
                  Fourier L=6)

Seed ensembles (idea 24, owner decision 2026-10-18): --run-interleaved / --run-cap
accept a comma-separated list of run directories. With K > 1 members the axis is
argmax of the MEAN softmax(axis_logits) over members and the offset is the MEAN
split_offset; every member is fingerprint-checked like a single run. With one run
the original single-model path (argmax of the logits) is used unchanged.

Usage:
    python export_predictions.py [--dataset PATH] [--run-interleaved NAME_OR_PATH]
                                 [--run-cap NAME_OR_PATH] [--outdir DIR]
                                 [--config YAML] [--batch-size N]
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Sequence, Tuple

import numpy as np

# tools/training must be importable (flat imports like `dataset_preprocessor`
# and package imports like `nosp_train.*` both resolve against it).
HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import dataset_preprocessor as dp
from nosp_train.experiment import CheckpointStore, ExperimentConfig, sha256_file
from nosp_train.model1 import model_from_config

# Canonical M1 dataset (bunny-ground-truth-dataset). The default run names
# below predate dataset-fingerprint-chain and are UNBOUND (see
# .ignore/training_runs/UNBOUND_RUNS.md): exporting them now exits 4 unless
# --allow-unbound-forensics is given. Pass bound runs explicitly.
DEFAULT_DATASET = REPO_ROOT / ".ignore" / "benchmark_results" / "bunny_dataset_5000.nospds"
DEFAULT_CONFIG = HERE / "configs" / "model1_generalizer.yaml"
RUNS_ROOT = REPO_ROOT / ".ignore" / "training_runs"
DEFAULT_OUTDIR = REPO_ROOT / ".ignore" / "benchmark_results"

# Selection by acceptance.json (see module docstring): best PASSED run per
# split strategy, ranked by lowest test offset MAE (the fragile gate).
DEFAULT_RUN_INTERLEAVED = "model1_generalizer_20261002-211128"
DEFAULT_RUN_CAP = "model1_cost_aware_20261002-211347"

STRATEGIES = ("interleaved", "cap_holdout")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Export Model 1 held-out test predictions to headerless CSVs.")
    p.add_argument("--dataset", type=Path, default=DEFAULT_DATASET,
                   help="path to the .nospds dataset (default: repo m1 dataset)")
    p.add_argument("--run-interleaved", default=DEFAULT_RUN_INTERLEAVED,
                   help="run directory (name under .ignore/training_runs or full path) "
                        "whose checkpoint predicts the interleaved test split")
    p.add_argument("--run-cap", default=DEFAULT_RUN_CAP,
                   help="run directory for the cap_holdout test split")
    p.add_argument("--outdir", type=Path, default=DEFAULT_OUTDIR,
                   help="output directory for the two CSVs")
    p.add_argument("--config", type=Path, default=DEFAULT_CONFIG,
                   help="Model 1 YAML config used to rebuild the architecture")
    p.add_argument("--batch-size", type=int, default=512,
                   help="inference batch size (default 512)")
    p.add_argument("--allow-unbound-forensics", action="store_true",
                   help="export even when a run's manifest does not prove it was trained on "
                        "--dataset; the CSV is stamped binding=FORENSIC and nosp_eval will "
                        "refuse to treat it as a gate result")
    return p.parse_args(argv)


#: Exit code for a checkpoint/dataset fingerprint mismatch (dataset-fingerprint-chain).
EXIT_FINGERPRINT_MISMATCH = 4


def training_dataset_sha(run_dir: Path) -> str | None:
    """SHA-256 of the dataset a run trained on, from its manifest.json (None = unbound)."""
    manifest = run_dir / "manifest.json"
    if not manifest.is_file():
        return None
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    ds = data.get("dataset") or {}
    if not ds.get("exists"):
        return None
    sha = ds.get("sha256")
    return sha if isinstance(sha, str) and len(sha) == 64 else None


def resolve_run(arg: str) -> Path:
    """Accept either a run directory path or a bare run name under RUNS_ROOT."""
    p = Path(arg)
    if p.is_dir():
        return p
    cand = RUNS_ROOT / arg
    if cand.is_dir():
        return cand
    raise FileNotFoundError(f"run directory not found: {arg!r} (tried {p} and {cand})")


def load_best_state(run_dir: Path) -> Tuple[Dict[str, np.ndarray], Dict]:
    """CheckpointStore.load('best') -> (state_dict arrays, meta)."""
    store = CheckpointStore(run_dir / "checkpoints")
    arrays, meta = store.load("best")  # raises FileNotFoundError if missing
    if not arrays:
        raise ValueError(f"checkpoint at {run_dir / 'checkpoints' / 'best.npz'} is empty")
    return arrays, meta


# The 22 pre-stage-3 checkpoints were saved before the view-aligned depth head
# and the 4-way split-mode head existed (33 keys vs the current model's 37).
# M2 exports ONLY axis + split_offset; both of those heads and the whole shared
# trunk are present in every checkpoint. Nothing else may be missing.
PRE_STAGE3_HEADS = frozenset({
    "depth_head.weight", "depth_head.bias",
    "mode_head.weight", "mode_head.bias",
})


def load_state_strict_compat(model, arrays: Dict[str, np.ndarray],
                             run_dir: Path) -> None:
    """
    Load a CheckpointStore npz payload into the model.

    CheckpointStore stores numpy arrays, and torch >= 2.x's load_state_dict
    rejects raw ndarray values ('expected torch.Tensor or Tensor-like object'),
    so each array is converted with torch.as_tensor first. Missing keys are
    allowed ONLY for the two post-checkpoint heads listed in
    PRE_STAGE3_HEADS; any other missing key, any unexpected key or any shape
    mismatch aborts the export (an M2 number from half-loaded weights would be
    a fabricated result).
    """
    import torch
    state = {k: torch.as_tensor(v) for k, v in arrays.items()}
    current = model.state_dict()
    unexpected = sorted(k for k in state if k not in current)
    missing = sorted(k for k in current if k not in state)
    bad_missing = [k for k in missing if k not in PRE_STAGE3_HEADS]
    shape_mismatch = sorted(
        k for k in state
        if k in current and tuple(state[k].shape) != tuple(current[k].shape))
    if unexpected:
        raise RuntimeError(
            f"checkpoint {run_dir}: unexpected key(s) not in the model: {unexpected}")
    if bad_missing:
        raise RuntimeError(
            f"checkpoint {run_dir}: missing key(s) required by the model: {bad_missing}")
    if shape_mismatch:
        raise RuntimeError(
            f"checkpoint {run_dir}: shape mismatch for {shape_mismatch}: "
            + "; ".join(f"{k}: ckpt {tuple(state[k].shape)} vs model "
                        f"{tuple(current[k].shape)}" for k in shape_mismatch))
    model.load_state_dict(state, strict=False)  # only PRE_STAGE3_HEADS missing
    if missing:
        print(f"  note: checkpoint predates the depth/mode heads; "
              f"loaded trunk+axis+offset strictly, left untrained: {missing}")


def check_binding(strategy: str, run_dir: Path, eval_sha: str,
                  allow_forensics: bool):
    """dataset-fingerprint-chain: the checkpoint must have been trained on exactly
    the dataset its predictions will be graded against. -> (binding, train_sha);
    binding None = refuse to export."""
    train_sha = training_dataset_sha(run_dir)
    if train_sha == eval_sha:
        return "MATCH", train_sha
    why = ("run manifest records no dataset hash (unbound run)" if train_sha is None
           else "run was trained on a different dataset")
    print(f"[{strategy}] FINGERPRINT {'UNBOUND' if train_sha is None else 'MISMATCH'}: {why}",
          file=sys.stderr)
    print(f"[{strategy}]   checkpoint : {run_dir}", file=sys.stderr)
    print(f"[{strategy}]   trained on : {train_sha or '(absent)'}", file=sys.stderr)
    print(f"[{strategy}]   evaluating : {eval_sha}", file=sys.stderr)
    if not allow_forensics:
        print(f"[{strategy}] refusing to export (exit {EXIT_FINGERPRINT_MISMATCH}); "
              "--allow-unbound-forensics exports a FORENSIC csv instead", file=sys.stderr)
        return None, train_sha
    return "FORENSIC", train_sha


def acceptance_of(run_dir: Path) -> Dict:
    path = run_dir / "acceptance.json"
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def run_probabilities(model, poses: np.ndarray, batch_size: int
                      ) -> Tuple[np.ndarray, np.ndarray]:
    """-> (softmax(axis_logits) float64 (N, 3), offset float64 (N,)) on CPU, no_grad."""
    import torch
    model.eval()
    probs, offsets = [], []
    with torch.no_grad():
        for start in range(0, len(poses), int(batch_size)):
            x = torch.from_numpy(np.ascontiguousarray(poses[start:start + batch_size]))
            axis_logits, split_offset, _depth = model(x)  # SplitResMLP 3-tuple
            probs.append(torch.softmax(axis_logits.double(), dim=1).cpu().numpy())
            offsets.append(np.asarray(split_offset.reshape(-1).cpu().numpy(),
                                      dtype=np.float64))
    if not probs:
        raise ValueError("inference got an empty index set")
    return np.concatenate(probs), np.concatenate(offsets)


def run_inference(model, poses: np.ndarray, batch_size: int
                  ) -> Tuple[np.ndarray, np.ndarray]:
    """-> (axis argmax int64 (N,), offset float32 (N,)) on CPU, no_grad."""
    import torch
    model.eval()
    axes, offsets = [], []
    with torch.no_grad():
        for start in range(0, len(poses), int(batch_size)):
            x = torch.from_numpy(np.ascontiguousarray(poses[start:start + batch_size]))
            axis_logits, split_offset, _depth = model(x)  # SplitResMLP 3-tuple
            axes.append(axis_logits.argmax(dim=1).cpu().numpy())
            offsets.append(np.asarray(split_offset.reshape(-1).cpu().numpy(),
                                      dtype=np.float64))
    if not axes:
        raise ValueError("inference got an empty index set")
    return np.concatenate(axes).astype(np.int64), np.concatenate(offsets)


def write_csv(path: Path,
              view_ids: np.ndarray,
              axes: np.ndarray,
              offsets: np.ndarray,
              comments: Sequence[str]) -> int:
    """Write a HEADERLESS csv ('#' provenance lines allowed). Returns rows."""
    if not (len(view_ids) == len(axes) == len(offsets)):
        raise ValueError("view_ids/axes/offsets length mismatch")
    outside = int(np.count_nonzero((offsets < 0.0) | (offsets > 1.0)))
    if outside:
        # The C++ evaluator clamps round(offset*50) to [0,50], but an offset
        # outside the sigmoid range means a broken head -> shout about it.
        print(f"WARNING: {outside} predicted offset(s) outside [0,1] "
              f"while writing {path} (min={offsets.min():.6f}, max={offsets.max():.6f})")
    else:
        print(f"  offsets in [0,1]: OK (min={offsets.min():.6f}, max={offsets.max():.6f})")

    path.parent.mkdir(parents=True, exist_ok=True)
    rows = 0
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for line in comments:
            f.write(f"# {line}\n")
        for vid, axis, offset in zip(view_ids, axes, offsets):
            f.write(f"{int(vid)},{int(axis)},{float(offset):.6f}\n")
            rows += 1
    return rows


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)

    print(f"config : {args.config}")
    config = ExperimentConfig.load_yaml(args.config)
    dm = float(config.section("data")["distance_multiplier"])
    cap = float(config.section("split")["cap_threshold"])
    print(f"dataset: {args.dataset}")
    header, records = dp.read_dataset(args.dataset)  # schema + CRC32 validated
    eval_sha = sha256_file(args.dataset)
    print(f"  schema v{header.version}, {len(records)} records, "
          f"crc32=0x{header.payload_crc32:08x}, sha256={eval_sha}")

    # Normalization exactly as training (prepare() does the same two calls
    # with the config's distance_multiplier).
    stats = dp.compute_norm_stats(records, distance_multiplier=dm)
    poses = dp.normalize_poses(records, stats)
    view_ids_all = np.asarray(records["pose"]["viewpointId"], dtype=np.int64)
    print(f"  norm: center={np.round(stats.center, 6).tolist()} radius={stats.radius:.6f}")

    splits = {s: dp.make_splits(records, strategy=s, stats=stats, cap_threshold=cap)
              for s in STRATEGIES}

    print(f"model : model_from_config({args.config.name})")
    model = model_from_config(config)

    plan = (("interleaved", args.run_interleaved),
            ("cap_holdout", args.run_cap))
    summary = []
    for strategy, run_arg in plan:
        members = [resolve_run(a.strip()) for a in str(run_arg).split(",") if a.strip()]
        if not members:
            raise ValueError(f"[{strategy}] no run directory given")
        test_idx = np.asarray(splits[strategy].test, dtype=np.int64)
        prob_sum = None
        offset_sum = None
        bindings, train_shas, ckpt_notes = [], [], []
        for run_dir in members:
            binding, train_sha = check_binding(strategy, run_dir, eval_sha,
                                               args.allow_unbound_forensics)
            if binding is None:
                return EXIT_FINGERPRINT_MISMATCH
            arrays, meta = load_best_state(run_dir)
            # npz layout: CheckpointStore.save stores payload_fn() (= state_dict)
            # directly, so npz keys ARE the parameter/buffer names; values are
            # numpy arrays and get converted to tensors with a strict whitelist.
            load_state_strict_compat(model, arrays, run_dir)
            print(f"[{strategy}] checkpoint: {run_dir}")
            acc = acceptance_of(run_dir)
            if acc:
                g = acc.get("gates", {})
                print(f"[{strategy}] acceptance: passed={g.get('passed')} "
                      f"axis_acc={g.get('axis_accuracy')} offset_mae={g.get('offset_mae')}")
            if meta.get("monitor_value") is not None:
                print(f"[{strategy}] monitor: value={meta['monitor_value']} "
                      f"mode={meta.get('monitor_mode')} epoch={meta.get('epoch')}")
            if len(members) == 1:
                axes, offsets = run_inference(model, poses[test_idx], args.batch_size)
            else:
                probs, offs = run_probabilities(model, poses[test_idx], args.batch_size)
                prob_sum = probs if prob_sum is None else prob_sum + probs
                offset_sum = offs if offset_sum is None else offset_sum + offs
            bindings.append(binding)
            train_shas.append(train_sha or "")
            ckpt_notes.append(f"{run_dir / 'checkpoints' / 'best.npz'} "
                              + (f"monitor_value={meta.get('monitor_value')}" if meta else ""))
        if len(members) > 1:
            axes = prob_sum.argmax(axis=1).astype(np.int64)
            offsets = offset_sum / float(len(members))
        binding = "MATCH" if all(b == "MATCH" for b in bindings) else "FORENSIC"
        train_sha = train_shas[0] if len(set(train_shas)) == 1 else ";".join(train_shas)
        run_dir = members[0] if len(members) == 1 else Path(";".join(str(m) for m in members))

        out_path = Path(args.outdir) / f"m2_predictions_{strategy}.csv"
        comments = [
            "NOSP M2 Model 1 held-out predictions (tools/training/export_predictions.py)",
            f"generated_utc={datetime.now(timezone.utc).isoformat(timespec='seconds')}",
            f"dataset={args.dataset} records={len(records)} "
            f"schema=v{header.version} crc32=0x{header.payload_crc32:08x}",
            f"train_dataset_sha256={train_sha or ''} eval_dataset_sha256={eval_sha} "
            f"binding={binding}",
            f"config={args.config} "
            f"hidden_width={config.section('model')['hidden_width']} "
            f"depth={config.section('model')['depth']} fourier_L={config.section('encoding')['L']}",
            f"split_strategy={strategy} test_indices={len(test_idx)} "
            f"cap_threshold={cap} "
            + ("rule=i%10==5" if strategy == "interleaved"
               else "rule=unit_direction_y>cap"),
        ]
        if len(members) == 1:
            comments += [
                f"checkpoint={ckpt_notes[0]}",
                "columns=viewId,axis,offset "
                "(HEADERLESS: no column-name row; '#' and blank lines are comments)",
                "axis=argmax(axis_logits); offset=split_offset head, sigmoid in [0,1]; "
                "cpp_lookup=axis*51+round(offset*50) clamped to [0,50]",
            ]
        else:
            comments += [f"ensemble_members={len(members)}"]
            comments += [f"checkpoint[{k}]={note}" for k, note in enumerate(ckpt_notes)]
            comments += [
                "columns=viewId,axis,offset "
                "(HEADERLESS: no column-name row; '#' and blank lines are comments)",
                "axis=argmax(mean over members of softmax(axis_logits)); offset=mean over members "
                "of split_offset, in [0,1]; cpp_lookup=axis*51+round(offset*50) clamped to [0,50]",
            ]
        rows = write_csv(out_path, view_ids_all[test_idx], axes, offsets, comments)
        summary.append((strategy, run_dir, out_path, rows, len(test_idx)))
        print(f"[{strategy}] wrote {rows} rows -> {out_path}")

    print("\nSUMMARY")
    for strategy, run_dir, out_path, rows, expected in summary:
        status = "OK" if rows == expected and rows > 0 else "MISMATCH"
        print(f"  {strategy:12s} rows={rows} (test split n={expected}) [{status}] "
              f"file={out_path}")
        print(f"  {'':12s} checkpoint={run_dir}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # surface the exact failure, no fake outputs
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise
