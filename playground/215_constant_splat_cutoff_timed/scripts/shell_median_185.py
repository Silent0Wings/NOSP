"""Idea 215 - the three shell medians, recomputed with idea 185's own function.

Idea 185's `baselines.shell_median(t_scalar, shell_code, idx_train)` is loaded by path (the file is read, never
edited) and called on idea 185's pinned arrays.npz. The flow compares the result with configs/flow.json to 1e-9, so
the frozen constants are proven to be 185's, not a copy that may have drifted.

No random numbers. numpy only reads the arrays.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Callable, Dict

import numpy as np

REPO = Path(__file__).resolve().parents[3]
BASELINES_185 = REPO / "playground" / "185_splat_cutoff_matched_quality" / "scripts" / "baselines.py"
MODULE_NAME = "x215_idea185_baselines"


def load_shell_median(path: Path = BASELINES_185) -> Callable[..., Dict[int, float]]:
    """Idea 185's shell_median, imported by path. Its folder is on sys.path only while the file loads (it imports
    its neighbour `calibrate`); the path is taken off again afterwards."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"idea 185's baselines.py is missing: {path}")
    folder = str(path.parent)
    added = folder not in sys.path
    if added:
        sys.path.insert(0, folder)
    try:
        spec = importlib.util.spec_from_file_location(MODULE_NAME, str(path))
        if spec is None or spec.loader is None:
            raise ImportError(f"cannot load {path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        if added and folder in sys.path:
            sys.path.remove(folder)
    return module.shell_median


def recompute(arrays_path: Path, baselines_path: Path = BASELINES_185) -> Dict[int, float]:
    """shell code -> median oracle cutoff of idea 185's training views, from its arrays.npz, by its own function."""
    fn = load_shell_median(baselines_path)
    with np.load(Path(arrays_path)) as z:
        t = np.asarray(z["t_scalar"], dtype=np.float64)
        shell = np.asarray(z["shell_code"])
        train = np.asarray(z["idx_train"], dtype=np.int64)
    return {int(k): float(v) for k, v in fn(t, shell, train).items()}
