"""
Run an exported ONNX model on held-out inputs and write a fingerprinted
predictions CSV (plan_playground_fake_data_purge.md Stage 1 Item 3 / Stage 2 Item 3).

This is how a playground flow gets "the model's own predictions" (rule 9): the
DEPLOYED artifact (the .onnx file) is what runs, so what is scored is what would
ship. The CSV is the input of `nosp_pred_eval`, which builds the predicted tree
and traces real rays. Nothing here computes a cost.

CSV contract v1 (five comment lines, then headerless rows):

    # nosp_predictions v1
    # mode=root|tree|side_budget
    # train_dataset_sha256=<hex>     (from the ONNX's nosp.dataset_sha256 metadata)
    # eval_dataset_sha256=<hex>      (sha256 of the dataset the views come from)
    # model_sha256=<hex>             (sha256 of the .onnx file actually loaded)
    root:        viewId,familyId,p0,p1,p2,p3
    tree:        viewId,node,familyId,p0,p1,p2,p3
    side_budget: viewId,dNear,dFar

The idea supplies `decode(outputs, view_ids) -> rows`, because only the idea
knows how its heads map to a family's parameters.
"""
from __future__ import annotations

import hashlib
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Sequence

import numpy as np

_TRAINING = Path(__file__).resolve().parents[2] / "tools" / "training"
if str(_TRAINING) not in sys.path:
    sys.path.insert(0, str(_TRAINING))

from onnx_provenance import KEY_DATASET, is_bound, read_onnx_provenance  # noqa: E402

CSV_VERSION = "nosp_predictions v1"
ROW_WIDTH = {"root": 6, "tree": 7, "side_budget": 3}

Row = Sequence[float]
Decoder = Callable[[Dict[str, np.ndarray], Sequence[int]], List[Row]]


@dataclass(frozen=True)
class PredictionProvenance:
    csv: str
    onnx: str
    mode: str
    rows: int
    model_sha256: str
    train_dataset_sha256: str
    eval_dataset_sha256: str


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def train_dataset_sha(onnx_path: Path) -> str:
    """The dataset the model trained on, from the ONNX's own metadata. An unbound
    model (synthetic smoke training, or exported without provenance) is refused:
    its predictions could not be tied to any measured data."""
    props = read_onnx_provenance(onnx_path)
    if not is_bound(props):
        raise ValueError(f"{onnx_path} is not bound to a dataset ({KEY_DATASET!r} missing or empty; "
                         f"scene_source={props.get('nosp.scene_source')!r}); refusing to score it")
    return props[KEY_DATASET]


def run_onnx(onnx_path: Path, inputs: Mapping[str, np.ndarray]) -> Dict[str, np.ndarray]:
    """One CPU inference over the whole batch; returns every graph output by name."""
    import onnxruntime as ort  # imported here so a missing runtime is the caller's Incomplete

    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    names = [o.name for o in sess.get_outputs()]
    outs = sess.run(names, {k: np.ascontiguousarray(v) for k, v in inputs.items()})
    return dict(zip(names, outs))


def _validate(mode: str, rows: Sequence[Row]) -> None:
    if mode not in ROW_WIDTH:
        raise ValueError(f"unknown mode {mode!r}; expected one of {sorted(ROW_WIDTH)}")
    width = ROW_WIDTH[mode]
    seen = set()
    for i, row in enumerate(rows):
        if len(row) != width:
            raise ValueError(f"row {i}: {len(row)} values, mode {mode!r} needs {width}")
        if any(not math.isfinite(float(x)) for x in row):
            raise ValueError(f"row {i}: non-finite value {list(row)}")
        key = tuple(int(x) for x in row[:2]) if mode == "tree" else int(row[0])
        if key in seen:
            raise ValueError(f"row {i}: duplicate {'(viewId, node)' if mode == 'tree' else 'viewId'} {key}")
        seen.add(key)


def _fmt(mode: str, row: Row) -> str:
    n_int = {"root": 2, "tree": 3, "side_budget": 3}[mode]
    return ",".join(str(int(x)) if i < n_int else f"{float(x):.9g}" for i, x in enumerate(row))


def write_predictions_csv(out: Path, mode: str, rows: Sequence[Row], *, onnx: Path,
                          model_sha256: str, train_sha256: str, eval_sha256: str) -> PredictionProvenance:
    _validate(mode, rows)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"# {CSV_VERSION}", f"# mode={mode}", f"# train_dataset_sha256={train_sha256}",
             f"# eval_dataset_sha256={eval_sha256}", f"# model_sha256={model_sha256}"]
    lines += [_fmt(mode, r) for r in rows]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return PredictionProvenance(csv=str(out), onnx=str(onnx), mode=mode, rows=len(rows),
                                model_sha256=model_sha256, train_dataset_sha256=train_sha256,
                                eval_dataset_sha256=eval_sha256)


def predict(onnx_path: Path, inputs: Mapping[str, np.ndarray], view_ids: Sequence[int],
            decode: Decoder, *, mode: str, out: Path, eval_dataset: Path) -> PredictionProvenance:
    """Run the deployed model on `inputs` (one row per entry of `view_ids`), decode
    its outputs into contract rows, and write the fingerprinted CSV."""
    onnx_path, eval_dataset = Path(onnx_path), Path(eval_dataset)
    model_sha = sha256_file(onnx_path)  # hash of exactly the bytes ORT loads below
    train_sha = train_dataset_sha(onnx_path)
    outputs = run_onnx(onnx_path, inputs)
    rows = decode(outputs, view_ids)
    if mode != "tree" and len(rows) != len(view_ids):
        raise ValueError(f"decode returned {len(rows)} rows for {len(view_ids)} views")
    return write_predictions_csv(out, mode, rows, onnx=onnx_path, model_sha256=model_sha,
                                 train_sha256=train_sha, eval_sha256=sha256_file(eval_dataset))
