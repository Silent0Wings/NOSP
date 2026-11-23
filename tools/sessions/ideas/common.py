"""Pieces shared by the per-idea adapters: the stage record, the errors, and the command lines every idea reuses."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

HERE = Path(__file__).resolve().parents[1]
REPO = HERE.parents[1]
BIN = REPO / "build" / "bin"
TRAINING = REPO / "tools" / "training"
SHARED = REPO / "playground" / "_shared"
WINNERS = REPO / "winning_ideas"
FOLDERS = {"09": "09_recursive_node_wise_predictor", "59": "59_recursive_node_wise_confirm",
           "47": "47_hybrid_global_local_split", "61": "61_hybrid_root_confirm",
           "56": "56_classifier_vs_sah", "75": "75_root_split_bvh_index"}


class Cancelled(BaseException):
    """Raised by the signal handler; BaseException so no stage's `except Exception` swallows it."""


class StageFailed(RuntimeError):
    pass


class Stage:
    def __init__(self, name: str, fn: Callable[[Any], None]):
        self.name = name
        self.fn = fn


def mesh_name_of(path: Path) -> str:
    name = path.name
    for suffix in (".obj.txt", ".OBJ.TXT", ".obj", ".OBJ", ".txt"):
        if name.endswith(suffix):
            name = name[: -len(suffix)]
            break
    return re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_") or "mesh"


def add_paths(*folders: Path) -> None:
    """Make repo script folders importable (python -I has no script folder and no PYTHONPATH)."""
    for folder in folders:
        if str(folder) not in sys.path:
            sys.path.insert(0, str(folder))


def require_binary(name: str, exe_dir: Path = BIN) -> Path:
    exe = exe_dir / name
    if not exe.is_file():
        raise StageFailed(f"{exe} is not built; build it with `cmake --build --preset release`")
    return exe


def train_recursive_cmd(hier: Path, mesh: Path, out_dir: Path, seed: int, epochs: int, views_holdout: int,
                        device: str) -> List[Any]:
    """The winners' trainer call (idea 09/59 stage `train`, idea 47/61 stage `train_below_root`), on the session's mesh.
    The only change from the recorded runs: --device is the GPU, not cpu (owner rule: training runs on the GPU)."""
    return [TRAINING / "train_recursive_predictor.py", "--hier", hier, "--mesh", mesh, "--out-dir", out_dir,
            "--seed", seed, "--epochs", epochs, "--views-holdout", views_holdout, "--device", device]


def default_seeds(seeds: Optional[Sequence[int]], fallback: Sequence[int] = (1337,)) -> List[int]:
    return [int(s) for s in (seeds if seeds else fallback)]


def read_json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))
