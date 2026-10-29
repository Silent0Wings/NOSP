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

Build identity keys (stamped on every Model 1 / Model 2 export, bound or not):
  nosp.feature_contract_version -- FEATURE_CONTRACT_VERSION: the version of the
                                   input-feature contract the graph was exported
                                   against (bump when the feature layout changes)
  nosp.build_git_commit         -- `git rev-parse HEAD` read at EXPORT time, or
                                   "unknown" (never a configure-time value)
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path
from typing import Dict, Mapping, Optional, Union

PathLike = Union[str, Path]

KEY_DATASET = "nosp.dataset_sha256"
KEY_MESH = "nosp.mesh_sha256"
KEY_CHECKPOINT = "nosp.checkpoint_sha256"
KEY_SCENE_SOURCE = "nosp.scene_source"
REQUIRED_KEYS = (KEY_DATASET, KEY_MESH, KEY_CHECKPOINT, KEY_SCENE_SOURCE)

# Single definition of the Model 1 / Model 2 input-feature contract version.
# Model 1 (7-D pose + Fourier lift) and Model 2 (28 pre-encoded Fourier features)
# are both at version "1"; bump it only when the feature layout or encoding changes.
FEATURE_CONTRACT_VERSION = "1"
KEY_FEATURE_CONTRACT_VERSION = "nosp.feature_contract_version"
KEY_BUILD_GIT_COMMIT = "nosp.build_git_commit"
IDENTITY_KEYS = (KEY_FEATURE_CONTRACT_VERSION, KEY_BUILD_GIT_COMMIT)

REPO_ROOT = Path(__file__).resolve().parents[2]
_GIT_SHA_RE = re.compile(r"[0-9a-f]{40,64}")


def build_git_commit(repo_dir: PathLike = REPO_ROOT) -> str:
    """`git rev-parse HEAD` of `repo_dir`, read at run time; "unknown" on any
    failure (no git, not a checkout, non-hex output). Same policy as
    src/spatial/DatagenMain.cpp RunTimeGitHead: never a configure-time value."""
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(repo_dir),
                             capture_output=True, text=True, timeout=15, check=False)
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    head = out.stdout.strip() if out.returncode == 0 else ""
    return head if _GIT_SHA_RE.fullmatch(head) else "unknown"


def identity_props() -> Dict[str, str]:
    """Build-identity metadata_props every exported Model 1 / Model 2 carries."""
    return {
        KEY_FEATURE_CONTRACT_VERSION: FEATURE_CONTRACT_VERSION,
        KEY_BUILD_GIT_COMMIT: build_git_commit(),
    }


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
