"""Idea 180: tuning views and frozen settings. Copied from idea 165's scripts/onion_rule.py (split_tuning_directions,
HeldOutGuard, settings_sha256, freeze_settings, verify_frozen), unchanged in behaviour, so the tuning views are drawn
the way winner 165 drew its own and the held-out views can never reach the tuning step.
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import List

import numpy as np


def settings_sha256(obj: dict) -> str:
    """Canonical sha256 of a settings object (sorted keys, no spaces)."""
    blob = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def split_tuning_directions(held_dirs, n: int, seed: int, min_sep_deg: float = 5.0) -> np.ndarray:
    """Tuning views are drawn as uniform random unit directions from the rig (normal samples, normalised), each one at
    least min_sep_deg from every held-out direction and from the tuning directions already drawn. Seeded."""
    held = np.asarray(held_dirs, np.float64)
    held = held / np.linalg.norm(held, axis=1, keepdims=True)
    cos_min = math.cos(math.radians(min_sep_deg))
    rng = np.random.default_rng(seed)
    out: List[np.ndarray] = []
    tries = 0
    while len(out) < n:
        tries += 1
        if tries > 100000 * n:
            raise RuntimeError("could not draw tuning directions with this separation")
        v = rng.normal(size=3)
        v /= np.linalg.norm(v)
        if np.any(held @ v >= cos_min):
            continue
        if out and np.any(np.asarray(out) @ v >= cos_min):
            continue
        out.append(v)
    return np.asarray(out)


class HeldOutGuard:
    """The tuning step reads views through this guard. A held-out view id raises; the tuning code never sees one."""

    def __init__(self, held_ids) -> None:
        self.held = frozenset(int(v) for v in held_ids)

    def tuning_view(self, view_id: int) -> int:
        if int(view_id) in self.held:
            raise PermissionError(f"view {view_id} is held out and may not be read by tuning")
        return int(view_id)


def freeze_settings(path, chosen: dict, grid_meta: dict) -> str:
    """Writes the chosen layer-2 setting with its sha256, before any held-out timing. Returns the sha256."""
    body = {"chosen": chosen, "grid": grid_meta}
    digest = settings_sha256(body)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"settings": body, "sha256": digest}, f, indent=1, sort_keys=True)
    return digest


def verify_frozen(path) -> str:
    """Recomputes the sha256 of a frozen settings file. Raises if it was changed after freezing."""
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    digest = settings_sha256(doc["settings"])
    if digest != doc["sha256"]:
        raise ValueError(f"frozen settings changed: {digest} != {doc['sha256']}")
    return digest
