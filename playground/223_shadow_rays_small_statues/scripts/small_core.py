"""
Idea 223: the pure rules of the flow. No GPU, no tool, no file is read here; the flow and the tests call these with
plain values. Idea 216's own rules (shadow_core.py) are called by the flow by path, not copied.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Sequence

# Winner 183's full-run layout, which idea 216 reads and which this idea's train_new stage writes for the two new statues
# (idea 179's stages in folders 02..07 of the train_new output, as winner 183's flow numbers them).
TOOL_DIR = "03_tool"
LABELS_DIR = "04_labels"
TRAIN_DIR = "06_train"
FIELD_FILE = "atlas.x179f.bin"
STORED_FILE = "mask.x179m.bin"

# Keys of the config that are limits or notes, never part of what a result depends on (the resume key leaves them out).
RESUME_EXCLUDED = ("stages", "stall_seconds", "estimate", "cooldown", "status")


def held_views_csv(root: str, mesh: str) -> str:
    return f"{root}/{TOOL_DIR}/views/{mesh}_held.csv"


def train_views_csv(root: str, mesh: str) -> str:
    return f"{root}/{TOOL_DIR}/views/{mesh}_train.csv"


def units_file(root: str, mesh: str) -> str:
    return f"{root}/{LABELS_DIR}/{mesh}/held_units.bin"


def model_file(root: str, mesh: str, seed: int) -> str:
    return f"{root}/{TRAIN_DIR}/{mesh}/seed{int(seed)}/{FIELD_FILE}"


def stored_file(root: str, mesh: str, seed: int) -> str:
    return f"{root}/{TRAIN_DIR}/{mesh}/seed{int(seed)}/{STORED_FILE}"


def source_root(mesh: str, reused: Sequence[str], reused_root: str, new_root: str) -> str:
    """Where a statue's winner-183-layout files live: winner 183's full run for a reused statue, this run's train_new
    output for a new one. A statue in neither list is an error (a typo must not read the wrong run)."""
    if mesh in reused:
        return reused_root
    if new_root:
        return new_root
    raise ValueError(f"{mesh}: not a reused statue and no train_new output is known yet")


def new_statue_files(root: str, mesh: str, seeds: Iterable[int]) -> List[str]:
    """Every file of a newly trained statue that a later stage reads (its views, units, fields and stored masks)."""
    seeds = [int(s) for s in seeds]
    out = [held_views_csv(root, mesh), train_views_csv(root, mesh), units_file(root, mesh)]
    out += [model_file(root, mesh, s) for s in seeds]
    out += [stored_file(root, mesh, s) for s in seeds]
    return out


def hash_problems(expected: Dict[str, str], actual: Dict[str, str]) -> List[str]:
    """Sentences for every file whose hash is missing or differs from the one train_new recorded (empty when all hold)."""
    out: List[str] = []
    for name, want in expected.items():
        got = actual.get(name)
        if got is None:
            out.append(f"{name} is missing")
        elif got != want:
            out.append(f"{name} changed since train_new wrote it")
    return out


def triangle_limit_problems(counts: Dict[str, int], limit: int) -> List[str]:
    """The claim's size limit: a statue with more than `limit` triangles may not be in the run."""
    return [f"{m} has {int(n)} triangles, above the claim's limit of {int(limit)}" for m, n in counts.items()
            if int(n) > int(limit)]


def check197_compared(mesh: str, new_meshes: Sequence[str], mode: str) -> bool:
    """Check 2 compares with idea 197's record only in a full run and only for a statue the record holds."""
    return mode == "full" and mesh not in new_meshes


def resume_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """The config as the resume key sees it: without limits, estimates, notes and status text."""
    out = {k: v for k, v in cfg.items() if k not in RESUME_EXCLUDED and not str(k).startswith("_")}
    if isinstance(out.get("train_new"), dict):           # the limits of idea 179's commands are limits too
        out["train_new"] = {k: v for k, v in out["train_new"].items() if k not in ("timeouts_minutes", "stall_seconds")}
    return out


def limits_problems(stages: Dict[str, Dict[str, Any]]) -> List[str]:
    """Every stage needs an estimate and a limit of exactly twice that estimate."""
    out: List[str] = []
    for name, v in stages.items():
        if name.startswith("_"):
            continue
        if "estimate_seconds" not in v or "timeout_seconds" not in v:
            out.append(f"{name}: needs estimate_seconds and timeout_seconds")
        elif float(v["timeout_seconds"]) != 2.0 * float(v["estimate_seconds"]):
            out.append(f"{name}: timeout_seconds is not twice estimate_seconds")
    return out


def train_folder_name(stage_names: Sequence[str]) -> str:
    """The numbered folder the pipeline gives the train_new stage (1-based position in the stage list)."""
    return f"{list(stage_names).index('train_new') + 1:02d}_train_new"
