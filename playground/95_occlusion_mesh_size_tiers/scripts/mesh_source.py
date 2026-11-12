"""
Idea 95 - the merged meshes of the size tiers, as the mesh source of idea 79's flow (its BAR) and of idea 92's (its MS).

Idea 89's closed_source.py reads idea 89's closed.json at import and finds each mesh in the finished runs of ideas 78 and 85,
so it cannot serve this idea's meshes; this module has the same interface (idea 73 bar_core's: MESHES, MEMBERS, DIRECTIONS,
SHELLS, VIEWS, CANDIDATES, UNIT_SHELL, CI_*, PANEL_DIR, load_mesh, panel_on, bar_row, interleaved_rows; idea 89's:
sources_dir, cost_source) over THIS run's outputs:
    the merged meshes       idea 78's wider_core.load_wider_mesh on the dataset and poses that idea 85's measure stage
                            (this idea's `costs` stage) wrote for them; a two-member stand-in panel, as idea 89's
                            (plain bvh-index from idea 75's counted cost, copied by this idea's `sources` stage, default SAH)
run_flow.py calls bind(root, recorded) before every reused stage; nothing reads a dataset at import, and an unbound or
unknown mesh ends the stage INCOMPLETE. Config: configs/size_tiers.json (sources_dir).
Plan: .ignore/implementation/plan_occlusion_mesh_size_tiers.md (section 4).
"""
from __future__ import annotations

import functools
import json
import sys
from pathlib import Path
from typing import Any, Dict, Mapping, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
PLAYGROUND = IDEA.parent
REPO = PLAYGROUND.parent
CONFIG = IDEA / "configs" / "size_tiers.json"

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
# Appended, never inserted: the flow's own scripts folder wins on a name clash (as idea 89's closed_source.py does).
for _folder in (PLAYGROUND / "73_direction_distance_table" / "scripts", PLAYGROUND / "78_root_bvh_wider_meshes" / "scripts"):
    if str(_folder) not in sys.path:
        sys.path.append(str(_folder))

import size_core as Z  # noqa: E402  (this idea's pure rules: the merged mesh names)
import bar_core as BAR  # type: ignore # noqa: E402  (idea 73, frozen interface; reads no data at import)
import wider_core as W  # type: ignore # noqa: E402  (idea 78; load_wider_mesh reads a dataset only when called)

SIZES: Dict[str, Any] = json.loads(CONFIG.read_text(encoding="utf-8"))

DIRECTIONS = BAR.DIRECTIONS
SHELLS = BAR.SHELLS
VIEWS = BAR.VIEWS
CANDIDATES = BAR.CANDIDATES
UNIT_SHELL = BAR.UNIT_SHELL
CI_RESAMPLES = BAR.CI_RESAMPLES
CI_SEED = BAR.CI_SEED
CI_LEVEL = BAR.CI_LEVEL
MEMBERS = BAR.MEMBERS
MESHES: Tuple[str, ...] = tuple(Z.group_names(quick=False) + Z.group_names(quick=True))
bar_row = BAR.bar_row
interleaved_rows = BAR.interleaved_rows

# This run's output root and the costs stage's records (idea 85's measure_stage outputs "recorded": per mesh its folder
# "dir", relative to the root, and its "dataset"). Set by bind(); empty until then.
_BOUND: Dict[str, Any] = {"root": None, "recorded": {}}


def bind(root: Path, recorded: Mapping[str, Mapping[str, Any]]) -> None:
    """Points the source at a run's output root and its costs-stage records. A change clears load_mesh's cache."""
    root = Path(root)
    recorded = {m: dict(r) for m, r in recorded.items()}
    if _BOUND["root"] != root or _BOUND["recorded"] != recorded:
        _BOUND.update(root=root, recorded=recorded)
        load_mesh.cache_clear()


def _record(mesh: str) -> Dict[str, Any]:
    if mesh not in MESHES:
        raise ValueError(f"{mesh!r} is not one of this idea's merged meshes")
    if _BOUND["root"] is None or mesh not in _BOUND["recorded"]:
        _incomplete(f"{mesh}: the costs stage has not recorded its dataset and poses in this run")
    return _BOUND["recorded"][mesh]


def measured_dir(mesh: str) -> Path:
    """The costs stage's folder of a mesh (its poses.csv and costs.npz). Path only."""
    return Path(_BOUND["root"] or REPO) / _record(mesh)["dir"]


def measured_files(mesh: str) -> Tuple[Path, Path]:
    """(dataset, poses.csv) of a merged mesh, as the costs stage recorded them."""
    dataset = Path(_record(mesh)["dataset"])
    if not dataset.is_absolute():
        dataset = REPO / dataset
    return dataset, measured_dir(mesh) / "poses.csv"


def cost_source(mesh: str) -> Path:
    """The cost matrix (keys joined and plain) of idea 75's tool, as the costs stage wrote it."""
    return measured_dir(mesh) / "costs.npz"


def sources_dir() -> Path:
    """This idea's own output: one folder per mesh, holding joined.npz (joined and plain) copied by the sources stage, where
    idea 79's score stage (CFG joined_root) and panel_on read it."""
    return REPO / SIZES["sources_dir"]


class _PanelDir:
    """PANEL_DIR / mesh is the folder of a mesh's poses.csv (the costs stage's folder). Only the path is built here."""

    def __truediv__(self, mesh: str) -> Path:
        return measured_dir(mesh)


PANEL_DIR = _PanelDir()


@functools.lru_cache(maxsize=4)  # a few meshes at a time, as idea 89's
def load_mesh(mesh: str) -> Any:
    """Measured per-view data of one merged mesh, as bar_core.MeshData, through idea 78's load_wider_mesh."""
    dataset, poses = measured_files(mesh)
    return W.load_wider_mesh(dataset, poses, mesh)


def panel_on(mesh: str, rows: np.ndarray) -> Dict[str, np.ndarray]:
    """member -> per-row counted cost on `rows`: idea 89's two-member stand-in, plain bvh-index (idea 75's counted cost,
    copied by the sources stage) and the default SAH cost of the dataset."""
    path = sources_dir() / mesh / "joined.npz"
    if not path.is_file():
        _incomplete(f"{path} is missing (the sources stage of idea 95 writes it)")
    rows = np.asarray(rows, np.int64)
    with np.load(path) as z:
        plain = np.asarray(z["plain"], np.float64)
    if plain.shape != (VIEWS,):
        _step_failed(f"{mesh}: plain has shape {plain.shape}, expected {(VIEWS,)}")
    if not np.isfinite(plain).all():
        _step_failed(f"{mesh}: plain bvh-index has a non-finite cost; a member must count every view")
    return {"bvh-index": plain[rows], "default-sah": load_mesh(mesh).sah[rows]}


# -- exceptions: the engine's own classes, imported late so the pure rules load without the pipeline ----------

def _incomplete(message: str) -> None:
    from pipeline import Incomplete  # type: ignore
    raise Incomplete(message)


def _step_failed(message: str) -> None:
    import flow_common as fc  # type: ignore
    raise fc.StepFailed(message)
