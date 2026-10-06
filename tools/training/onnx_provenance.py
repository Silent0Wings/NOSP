"""
ONNX provenance stamping (tools/training/onnx_provenance.py).

Backlog `dataset-fingerprint-chain`: every exported model carries, in its ONNX
`metadata_props`, the fingerprints of what produced it, so a runtime or an
evaluator can refuse a model that was not trained on the data it is used with.

Keys (all strings):
  nosp.dataset_sha256     -- SHA-256 of the .nospds file the model trained on
  nosp.mesh_sha256        -- mesh file SHA-256 from the dataset's provenance
                             sidecar ("" when the dataset has none)
  nosp.checkpoint_sha256  -- SHA-256 of the checkpoint file exported ("" when the
                             export came straight from an in-memory model)
  nosp.scene_source       -- "file" | "in-memory" | "unknown" (sidecar value)
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Dict, Mapping, Optional, Union

PathLike = Union[str, Path]

KEY_DATASET = "nosp.dataset_sha256"
KEY_MESH = "nosp.mesh_sha256"
KEY_CHECKPOINT = "nosp.checkpoint_sha256"
KEY_SCENE_SOURCE = "nosp.scene_source"
REQUIRED_KEYS = (KEY_DATASET, KEY_MESH, KEY_CHECKPOINT, KEY_SCENE_SOURCE)


def _sha256(path: PathLike) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def provenance_for_dataset(dataset_path: PathLike,
                           checkpoint_path: Optional[PathLike] = None) -> Dict[str, str]:
    """Build the metadata dict for a model trained on `dataset_path`."""
    ds = Path(dataset_path)
    side = Path(str(ds) + ".provenance.json")
    mesh_sha, source = "", "unknown"
    if side.is_file():
        try:
            prov = json.loads(side.read_text(encoding="utf-8"))
            mesh_sha = str(prov.get("mesh_sha256") or "")
            source = str(prov.get("scene_source") or "unknown")
        except (OSError, ValueError):
            pass
    return {
        KEY_DATASET: _sha256(ds),
        KEY_MESH: mesh_sha,
        KEY_CHECKPOINT: _sha256(checkpoint_path) if checkpoint_path else "",
        KEY_SCENE_SOURCE: source,
    }


def stamp_onnx(onnx_path: PathLike, props: Mapping[str, str]) -> None:
    """Write `props` into the model's metadata_props (replacing same-named keys)."""
    import onnx  # local import: only needed when exporting

    model = onnx.load(str(onnx_path))
    existing = {p.key: p for p in model.metadata_props}
    for key, value in props.items():
        if key in existing:
            existing[key].value = str(value)
        else:
            entry = model.metadata_props.add()
            entry.key = key
            entry.value = str(value)
    onnx.save(model, str(onnx_path))


def read_onnx_provenance(onnx_path: PathLike) -> Dict[str, str]:
    """metadata_props of an ONNX file as a dict (only the nosp.* keys)."""
    import onnx

    model = onnx.load(str(onnx_path), load_external_data=False)
    return {p.key: p.value for p in model.metadata_props if p.key.startswith("nosp.")}


def is_bound(props: Mapping[str, str]) -> bool:
    """True when the model names the dataset it was trained on."""
    sha = props.get(KEY_DATASET, "")
    return isinstance(sha, str) and len(sha) == 64
