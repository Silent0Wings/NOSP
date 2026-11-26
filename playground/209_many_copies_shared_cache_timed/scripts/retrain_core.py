"""Idea 209, stage retrain: the training poses of the copies' networks and their training through idea 149's code.

Nothing here runs on the CPU as a network: idea 149's visibility_core trains on the GPU (network_device refuses a non-CUDA
device, see cpu_network_rule), and the labels come from idea 149's tool in its labels mode, on the GPU (the flow's
labels stage). Random draws are used only inside functions named split* or train* (the shared lint rule).

The pose distribution: the object-frame camera positions that copies have over the single-mesh scenes' TRAINING paths
(a seed set different from the test paths), kept inside the distance range the copies really reach (the flow records
the range it trained on, beside idea 149's 1.6 to 9.5 units)."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
P149 = IDEA.parent / "149_gpu_resident_visibility" / "scripts"


def _visibility_core():
    """Idea 149's training module, imported by path (its pin is checked by the flow's source stage)."""
    if str(P149) not in sys.path:
        sys.path.insert(0, str(P149))
    import visibility_core as V  # type: ignore
    return V


def split_training_poses(eyes_obj: Any, rig: Sequence[float], unit: float, count: int, lo_units: float, hi_units: float,
                         seed: int) -> Tuple[np.ndarray, np.ndarray]:
    """(eyes (count, 3) object frame, distances in units). Draws `count` eyes from the training paths' object-frame eyes
    that lie between lo_units and hi_units (the trained range), with replacement, seeded. The returned eyes are where
    labels are measured; the label itself is the tool's exact test at that pose."""
    rng = np.random.default_rng(seed)
    eyes = np.asarray(eyes_obj, np.float64).reshape(-1, 3)
    rel = eyes - np.asarray(rig, np.float64)
    dist_u = np.linalg.norm(rel, axis=1) / float(unit)
    keep = (dist_u >= lo_units) & (dist_u <= hi_units)
    if not keep.any():
        raise ValueError("no training-path eye lies inside the trained distance range")
    pool = eyes[keep]
    pick = rng.integers(0, len(pool), size=int(count))
    chosen = pool[pick]
    return chosen, np.linalg.norm(chosen - np.asarray(rig, np.float64), axis=1) / float(unit)


def train_mesh_networks(parts: np.ndarray, eyes: np.ndarray, rig: Sequence[float], unit: float,
                        counts: np.ndarray, flags: np.ndarray, seeds: Sequence[int], recipe: Dict[str, Any],
                        kind: str = "all") -> Dict[str, Dict[str, Any]]:
    """Trains one network per seed with idea 149's recipe (its train_visibility_net, the same arguments the labels and
    train stages of idea 149 pass), on the GPU. Returns {seed: fit record and blob}. The hide cut is calibrated by 149's
    rule (at most recipe['max_wrongly_hidden_share'] of visible part-views hidden on held training poses)."""
    V = _visibility_core()
    rig_a = np.asarray(rig, np.float64)
    fwds = rig_a - eyes
    fwds /= np.linalg.norm(fwds, axis=1, keepdims=True)
    target, weight = V.labels_for(kind, counts, flags)
    out: Dict[str, Dict[str, Any]] = {}
    for s in seeds:
        out[str(int(s))] = _train_one(V, parts, eyes, fwds, target, weight, rig_a, unit, int(s), recipe)
    return out


def _train_one(V: Any, parts: np.ndarray, eyes: np.ndarray, fwds: np.ndarray, target: np.ndarray, weight: np.ndarray,
               rig: np.ndarray, unit: float, seed: int, recipe: Dict[str, Any]) -> Dict[str, Any]:
    fit = V.train_visibility_net(
        parts, eyes, fwds, target, weight, rig, unit, seed=seed, hidden=recipe["hidden"], emb=int(recipe["embedding"]),
        epochs=int(recipe["epochs"]), poses_per_step=int(recipe["poses_per_step"]), lr=float(recipe["learning_rate"]),
        wrong_hidden_weight=float(recipe["wrong_hidden_weight"]), held_fraction=float(recipe["held_fraction"]),
        max_wrong_share=float(recipe["max_wrongly_hidden_share"]))
    return {"blob": fit["blob"], "record": fit["record"]}
