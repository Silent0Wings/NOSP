"""
Idea 89 - the mesh pool of view-culled closed meshes, as the mesh source of idea 79's flow.

Idea 79's stage functions read a module-level mesh source named BAR. run_flow.py rebinds that name to this module, so the
same stage code runs over a wider pool, with the interface of idea 73's bar_core (MESHES, MEMBERS, DIRECTIONS, SHELLS,
VIEWS, UNIT_SHELL, PANEL_DIR, load_mesh, panel_on, bar_row, interleaved_rows):
    idea 72's nine meshes     bar_core itself, unchanged (their datasets and their real measured panel)
    72 Objaverse meshes       idea 78's wider_core.load_wider_mesh on that mesh's own dataset and poses (ideas 78 and 85);
                              a two-member stand-in panel (plain bvh-index from idea 75's counted cost, default SAH)
Nothing reads a dataset at import: every load is lazy (load_mesh, panel_on, objaverse_info). Config: configs/closed.json.
Plan: .ignore/implementation/plan_view_culled_closed_meshes.md (sections 3 to 5).
"""
from __future__ import annotations

import functools
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
PLAYGROUND = IDEA.parent
REPO = PLAYGROUND.parent
CONFIG = IDEA / "configs" / "closed.json"
IDEA72_COST_ROOT = PLAYGROUND / "_output" / "75_root_split_bvh_index" / "full" / "02_measure"  # idea 75's joined.npz

# Appended, never inserted: the flow's own scripts folder wins on a name clash.
for _folder in (PLAYGROUND / "73_direction_distance_table" / "scripts", PLAYGROUND / "78_root_bvh_wider_meshes" / "scripts"):
    if str(_folder) not in sys.path:
        sys.path.append(str(_folder))

import bar_core as BAR  # type: ignore # noqa: E402  (idea 73, frozen interface; reads no data at import)
import wider_core as W  # type: ignore # noqa: E402  (idea 78; load_wider_mesh reads a dataset only when called)

CLOSED: Dict[str, Any] = json.loads(CONFIG.read_text(encoding="utf-8"))


# -- pure rules (tested without data) ---------------------------------------------------------------------

def pool_names(cfg: Mapping[str, Any]) -> List[str]:
    """Idea 72's names in their config order, then the Objaverse names of cfg["meshes"] sorted. ValueError when a name is
    in both pools or is left out."""
    idea72 = list(cfg["pool"]["idea72"])
    objaverse = sorted(cfg["meshes"])
    both = sorted(set(idea72) & set(objaverse))
    if both:
        raise ValueError(f"mesh names in both pools: {both}")
    names = idea72 + objaverse
    left_out = sorted(set(names) & set(cfg["pool"].get("left_out", [])))
    if left_out:
        raise ValueError(f"left-out meshes are in the pool: {left_out}")
    return names


def quick_names(cfg: Mapping[str, Any]) -> List[str]:
    """Quick mode: idea 79's quick mesh (curved_torus, as in its buckets.json quick_mesh), plus the Objaverse mesh with the
    fewest triangles when cfg["quick_extra"] is set."""
    names = ["curved_torus"]
    extra = str(cfg.get("quick_extra", "")).strip()
    if extra:
        names.append(extra)
    return names


def missing_source_pins(sources: Mapping[str, Mapping[str, str]], names: Sequence[str]) -> List[str]:
    """One line per mesh whose pins in closed.json sources are absent or empty. Every mesh needs its cost matrix pinned;
    an Objaverse mesh also needs its dataset and its poses. Empty list when all are pinned."""
    out: List[str] = []
    for name in names:
        entry = sources.get(name)
        if entry is None:
            out.append(f"{name}: no entry in closed.json sources")
            continue
        need = ("costs_sha256",) if name in IDEA72 else ("costs_sha256", "dataset_sha256", "poses_sha256")
        empty = [key for key in need if not entry.get(key)]
        if empty:
            out.append(f"{name}: {', '.join(empty)} not pinned")
    return out


# -- the pool ---------------------------------------------------------------------------------------------

IDEA72: Tuple[str, ...] = tuple(CLOSED["pool"]["idea72"])
DIRECTIONS = BAR.DIRECTIONS
SHELLS = BAR.SHELLS
VIEWS = BAR.VIEWS
CANDIDATES = BAR.CANDIDATES
UNIT_SHELL = BAR.UNIT_SHELL
CI_RESAMPLES = BAR.CI_RESAMPLES
CI_SEED = BAR.CI_SEED
CI_LEVEL = BAR.CI_LEVEL
MEMBERS = BAR.MEMBERS
MESHES: Tuple[str, ...] = tuple(pool_names(CLOSED))
bar_row = BAR.bar_row
interleaved_rows = BAR.interleaved_rows


def sources_dir() -> Path:
    """This idea's own output: one folder per mesh, holding joined.npz (joined and plain) copied by the sources stage."""
    return REPO / CLOSED["sources_dir"]


def objaverse_entry(mesh: str) -> Dict[str, Any]:
    if mesh not in CLOSED["meshes"]:
        raise ValueError(f"{mesh!r} is not one of the Objaverse meshes in closed.json")
    return CLOSED["meshes"][mesh]


def _source_dir(source: str) -> Path:
    sources = CLOSED["pool"]["objaverse_sources"]
    if source not in sources:
        raise ValueError(f"source idea {source!r} is not in closed.json pool.objaverse_sources")
    return REPO / sources[source]


def objaverse_dir(mesh: str) -> Path:
    """The 03_measure folder of an Objaverse mesh in its source idea's output (its poses.csv and costs.npz). Path only."""
    return _source_dir(objaverse_entry(mesh)["source"]) / "03_measure" / mesh


def objaverse_info(mesh: str) -> Tuple[Path, Path]:
    """(dataset, poses.csv) of an Objaverse mesh, as its source idea recorded them. Reads that idea's state.json only.
    Idea 78 records its datasets under measure/measured, idea 85 under measure/recorded (the same key, dataset)."""
    entry = objaverse_entry(mesh)
    source_dir = _source_dir(entry["source"])
    state_path = source_dir / "state.json"
    if not state_path.is_file():
        _incomplete(f"{state_path} is missing (idea {entry['source']}'s full run writes it)")
    outputs = json.loads(state_path.read_text(encoding="utf-8"))["stages"]["measure"]["outputs"]
    key = "measured" if entry["source"] == "78" else "recorded"
    records = outputs.get(key, {})
    if mesh not in records:
        _incomplete(f"{mesh} is not in idea {entry['source']}'s measure output '{key}'")
    dataset = Path(records[mesh]["dataset"])
    if not dataset.is_absolute():
        dataset = REPO / dataset
    return dataset, objaverse_dir(mesh) / "poses.csv"


def cost_source(mesh: str) -> Path:
    """The cost matrix the sources stage copies: idea 75's joined.npz for idea 72's meshes, the costs.npz of the source
    idea (keys joined and plain) for an Objaverse mesh."""
    if mesh in IDEA72:
        return IDEA72_COST_ROOT / mesh / "joined.npz"
    return objaverse_dir(mesh) / "costs.npz"


class _PanelDir:
    """PANEL_DIR / mesh is the folder of a mesh's poses.csv: idea 72's 02_measure folder, or the 03_measure folder of an
    Objaverse mesh's source idea. Only the path is built here; no file is read."""

    def __truediv__(self, mesh: str) -> Path:
        if mesh in IDEA72:
            return BAR.PANEL_DIR / mesh
        return objaverse_dir(mesh)


PANEL_DIR = _PanelDir()


@functools.lru_cache(maxsize=4)  # a few meshes at a time: 81 datasets held at once could run out of memory
def load_mesh(mesh: str) -> Any:
    """Measured per-view data of one mesh, as bar_core.MeshData: idea 72's meshes through bar_core, the Objaverse meshes
    through idea 78's load_wider_mesh on their own dataset and poses."""
    if mesh in IDEA72:
        return BAR.load_mesh(mesh)
    dataset, poses = objaverse_info(mesh)
    return W.load_wider_mesh(dataset, poses, mesh)


def panel_on(mesh: str, rows: np.ndarray) -> Dict[str, np.ndarray]:
    """member -> per-row counted cost on `rows`. An idea 72 mesh: bar_core's real panel. An Objaverse mesh: a two-member
    stand-in, plain bvh-index (idea 75's counted cost, copied by the sources stage) and the default SAH cost of the
    dataset. The SAH member is the gate's own baseline column, so its parity check is trivially true for these meshes."""
    if mesh in IDEA72:
        return BAR.panel_on(mesh, rows)
    path = sources_dir() / mesh / "joined.npz"
    if not path.is_file():
        _incomplete(f"{path} is missing (the sources stage of idea 89 writes it)")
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
