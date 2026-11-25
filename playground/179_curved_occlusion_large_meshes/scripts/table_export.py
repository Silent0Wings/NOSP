"""
Idea 179: winner 145's stored tables for the reported arm table145 (the 9 tier meshes). A COPY of idea 174's
scripts/table_export.py (itself winner 168's exporter), without the part that calls idea 174's tool. Nothing of ideas
132, 145, 73 or 174 is edited; their files are read only and pinned (configs/pins.json).

    export(mesh, seed, out_dir)   writes <out_dir>/<mesh>_seed<S>.tbl.bin: the 288-key answer table of idea 132
                                  (int32 magic, K, G; uint8 rows K x G, 1 = draw the group; uint8 constant G)
    reference(mesh, seed)         the view-by-view rows of idea 145's stored mask (108 x G, 1 = draw)
    check(mesh, seed)             numpy only: the table rows at the keys of the held-out views equal idea 145's rows
                                  (0 differing views expected)

The file ends in .bin so the repo's ignore rule for heavy run data covers it (/playground/_output/**/*.bin).
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any, Dict

import numpy as np

REPO = Path(__file__).resolve().parents[3]
PLAY = REPO / "playground"
FILL = PLAY / "_output" / "132_bucket_answer_table" / "full" / "05_fill"
EXPORT = PLAY / "_output" / "132_bucket_answer_table" / "full" / "02_export" / "idea100"
REF145 = PLAY / "_output" / "145_table_vs_live_occlusion" / "full" / "03_masks"
KEY_SOURCE = PLAY / "73_direction_distance_table" / "scripts" / "table_core.py"

TABLE_MAGIC = 0x38363154  # "T168"
KEYS = 288

_keys_mod = None


def _keys():
    """Idea 73's table_core, loaded by path under its own name (registered before it runs: dataclasses need it)."""
    global _keys_mod
    if _keys_mod is None:
        spec = importlib.util.spec_from_file_location("idea73_table_core_179", KEY_SOURCE)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        _keys_mod = mod
    return _keys_mod


def answers_path(mesh: str, seed: int) -> Path:
    return FILL / f"idea100__{mesh}__seed{int(seed)}" / "bucket_answers.npz"


def views_path(mesh: str, seed: int) -> Path:
    return EXPORT / f"{mesh}__seed{int(seed)}.npz"


def ref_path(mesh: str, seed: int) -> Path:
    return REF145 / mesh / f"table_seed{int(seed)}.bin"


def answers(mesh: str, seed: int) -> np.ndarray:
    """The 288 x G answer table (1 = draw), as idea 132 filled it."""
    a = np.load(answers_path(mesh, seed))["answers"]
    if a.shape[0] != KEYS or a.ndim != 2:
        raise ValueError(f"{mesh} seed {seed}: answers are {a.shape}, expected {KEYS} x G")
    if np.setdiff1d(np.unique(a), np.asarray([0, 1], a.dtype)).size:
        raise ValueError("answers must be 0 or 1")
    return a.astype(np.uint8)


def constant(mesh: str, seed: int) -> np.ndarray:
    return np.load(answers_path(mesh, seed))["constant"].astype(np.uint8)


def write_table(path: Path, rows: np.ndarray, const: np.ndarray) -> Path:
    """int32 magic, K, G; uint8 rows (K x G, 1 = draw); uint8 constant (G)."""
    k, g = rows.shape
    head = np.array([TABLE_MAGIC, k, g], np.int32)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.write(head.tobytes())
        f.write(np.ascontiguousarray(rows, np.uint8).tobytes())
        f.write(np.ascontiguousarray(const, np.uint8).tobytes())
    return path


def export(mesh: str, seed: int, out_dir: Path) -> Path:
    return write_table(Path(out_dir) / f"{mesh}_seed{int(seed)}.tbl.bin", answers(mesh, seed), constant(mesh, seed))


def reference(mesh: str, seed: int) -> np.ndarray:
    """Idea 145's stored rows for the held-out views (108 x G, 1 = draw)."""
    raw = np.fromfile(ref_path(mesh, seed), np.uint8)
    g = raw.size // 108
    if raw.size != 108 * g:
        raise ValueError(f"{ref_path(mesh, seed)}: {raw.size} bytes is not a multiple of 108")
    return raw.reshape(108, g)


def check(mesh: str, seed: int) -> Dict[str, Any]:
    """numpy only: the rows of the exported table at idea 73's key of each held-out view against idea 145's rows."""
    d = np.load(views_path(mesh, seed))
    h = d["split"] == "heldout"
    keys = np.asarray(_keys().key_of(np.asarray(d["direction"][h], np.float64), np.asarray(d["shell"][h], np.int64),
                                     "cell_band"), np.int64)
    table = answers(mesh, seed)
    ref = reference(mesh, seed)
    differing = int(np.count_nonzero(np.any(table[keys] != ref, axis=1)))
    return {"mesh": mesh, "seed": int(seed), "views": int(keys.size), "groups": int(table.shape[1]),
            "rows_differing_idea145": differing}
