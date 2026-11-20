"""
Idea 174 (stored tables of winner 145, from idea 168's scene tool): stored tables for the scene tool, exported from idea 132's recorded answers (read only).

    export(mesh, seed, out_dir)   writes <out_dir>/<mesh>_seed<S>.tbl (the tool's table file, see cpp/src) and
                                  <out_dir>/<mesh>_seed<S>_views.csv (the held-out views: dx dy dz shell)
    reference(mesh, seed)         the view-by-view rows of idea 145's stored mask (table_seed<S>.bin), 108 x G, 1 = draw
    check(mesh, seed, out_dir)    runs the tool's --mode table_selfcheck and compares its rows and keys with
                                  idea 145's stored mask and with numpy's key of the same views (0 differing views)

Sources, all read only: idea 132's 05_fill answers and 02_export views; idea 145's 03_masks (the reference); idea 73's
table_core.py loaded by path (the key of a view, numpy). Plan: .ignore/implementation/plan_scene_stored_tables.md.
"""
from __future__ import annotations

import hashlib
import importlib.util
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np

REPO = Path(__file__).resolve().parents[3]
PLAY = REPO / "playground"
FILL = PLAY / "_output" / "132_bucket_answer_table" / "full" / "05_fill"
EXPORT = PLAY / "_output" / "132_bucket_answer_table" / "full" / "02_export" / "idea100"
REF145 = PLAY / "_output" / "145_table_vs_live_occlusion" / "full" / "03_masks"
KEY_SOURCE = PLAY / "73_direction_distance_table" / "scripts" / "table_core.py"
TOOL = REPO / "build-variants" / "x174" / "bin" / "nosp_x174_scene_table_gpu_bins_pass.exe"

TABLE_MAGIC = 0x38363154  # "T168"
KEYS = 288

_keys_mod = None


def _keys():
    """Idea 73's table_core, loaded by path under its own name (registered before it runs: dataclasses need it)."""
    global _keys_mod
    if _keys_mod is None:
        spec = importlib.util.spec_from_file_location("idea73_table_core_168", KEY_SOURCE)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        _keys_mod = mod
    return _keys_mod


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def answers_path(mesh: str, seed: int) -> Path:
    return FILL / f"idea100__{mesh}__seed{int(seed)}" / "bucket_answers.npz"


def views_path(mesh: str, seed: int) -> Path:
    return EXPORT / f"{mesh}__seed{int(seed)}.npz"


def ref_path(mesh: str, seed: int) -> Path:
    return REF145 / mesh / f"table_seed{int(seed)}.bin"


def heldout(mesh: str, seed: int) -> Dict[str, np.ndarray]:
    """The held-out views of the export, in export order: direction (n, 3), shell (n,)."""
    d = np.load(views_path(mesh, seed))
    h = d["split"] == "heldout"
    return {"direction": np.asarray(d["direction"][h], np.float64), "shell": np.asarray(d["shell"][h], np.int64)}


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


def keys_of(direction: np.ndarray, shell: np.ndarray) -> np.ndarray:
    """Idea 73's key (cell_band) of each view, numpy."""
    return np.asarray(_keys().key_of(direction, shell, "cell_band"), np.int64)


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


def write_views(path: Path, direction: np.ndarray, shell: np.ndarray) -> Path:
    lines = [f"{repr(float(x))} {repr(float(y))} {repr(float(z))} {int(s)}"
             for (x, y, z), s in zip(direction, shell)]
    path.write_text("\n".join(lines) + "\n", encoding="ascii")
    return path


def export(mesh: str, seed: int, out_dir: Path) -> Tuple[Path, Path]:
    out_dir = Path(out_dir)
    tbl = write_table(out_dir / f"{mesh}_seed{int(seed)}.tbl", answers(mesh, seed), constant(mesh, seed))
    v = heldout(mesh, seed)
    csv = write_views(out_dir / f"{mesh}_seed{int(seed)}_views.csv", v["direction"], v["shell"])
    return tbl, csv


def reference(mesh: str, seed: int) -> np.ndarray:
    """Idea 145's stored rows for the held-out views (108 x G, 1 = draw)."""
    raw = np.fromfile(ref_path(mesh, seed), np.uint8)
    g = raw.size // 108
    if raw.size != 108 * g:
        raise ValueError(f"{ref_path(mesh, seed)}: {raw.size} bytes is not a multiple of 108")
    return raw.reshape(108, g)


def check(mesh: str, seed: int, out_dir: Path) -> Dict[str, object]:
    """Runs the tool's table_selfcheck for one mesh and seed and compares it with idea 145 (rows) and numpy (keys)."""
    out_dir = Path(out_dir)
    tbl, csv = export(mesh, seed, out_dir)
    prefix = out_dir / f"{mesh}_seed{int(seed)}_check"
    cmd = [str(TOOL), "--mode", "table_selfcheck", "--table", str(tbl), "--views", str(csv), "--out", str(prefix)]
    run = subprocess.run(cmd, capture_output=True, text=True)
    if run.returncode != 0:
        raise RuntimeError(f"tool exit {run.returncode}: {run.stderr.strip()} {run.stdout.strip()}")
    v = heldout(mesh, seed)
    expect_keys = keys_of(v["direction"], v["shell"])
    tool_keys = np.array([int(x) for x in Path(f"{prefix}_keys.txt").read_text().split()], np.int64)
    g = answers(mesh, seed).shape[1]
    tool_rows = np.fromfile(f"{prefix}_rows.bin", np.uint8).reshape(-1, g)
    ref = reference(mesh, seed)
    key_diff = int(np.count_nonzero(tool_keys != expect_keys))
    row_diff_ref = int(np.count_nonzero(np.any(tool_rows != ref, axis=1)))
    row_diff_numpy = int(np.count_nonzero(np.any(tool_rows != answers(mesh, seed)[expect_keys], axis=1)))
    parts = [sorted(int(x) for x in line.split()) for line in Path(f"{prefix}_parts.txt").read_text().splitlines()]
    part_diff = sum(1 for i, p in enumerate(parts) if p != list(np.nonzero(ref[i])[0]))
    return {
        "mesh": mesh, "seed": int(seed), "views": int(tool_keys.size), "groups": int(g),
        "keys_differing_numpy": key_diff, "rows_differing_idea145": row_diff_ref,
        "rows_differing_numpy": row_diff_numpy, "part_lists_differing_idea145": part_diff,
        "tool_stdout": run.stdout.strip(), "tool_sha256": sha256(TOOL) if TOOL.exists() else "",
        "key_source_sha256": sha256(KEY_SOURCE),
    }


if __name__ == "__main__":
    import json
    import tempfile
    mesh = sys.argv[1] if len(sys.argv) > 1 else "T100k_1"
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1337
    scratch = Path(sys.argv[3]) if len(sys.argv) > 3 else Path(tempfile.mkdtemp())
    print(json.dumps(check(mesh, seed, scratch), indent=1))
