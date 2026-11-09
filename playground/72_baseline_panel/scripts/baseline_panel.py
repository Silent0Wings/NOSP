"""
Idea 72: the baseline panel, as a module a later idea imports by path.

    from baseline_panel import panel_costs
    costs = panel_costs(mesh_args, poses_csv, out_dir, rays)     # {member: (views,) float64}

Given a mesh, a pose list (nosp_datagen --dump-poses) and an output folder, it runs only the C++ tools:

    build/bin/nosp_structsel.exe          at config A and config B, with --no-nosp-oracle (writes only to out_dir)
    build-variants/x72/bin/nosp_x72_lbvh.exe   at config A and config B (idea 72's cpp/)

and returns one counted-composite array per member, one value per view in pose order. A view where a member
has no counted cost (status not Ok) holds NaN, never a substitute (rule 9). Nothing here computes a cost.

Members (names are the panel table's columns):
    default-sah     flatbvh-sah at config B (the default SAH tree)
    flatbvh-sah     flatbvh-sah at config A (idea 14's)
    tinybvh, bvh-index, uniform-grid, rtree, pca-oriented, lbvh     at config B
    A/<name>        the same entrants at config A, for the CSV (tinybvh, bvh-index, uniform-grid, rtree,
                    pca-oriented, lbvh)
octree and kdtree are recorded by nosp_structsel as Uncounted with a reason; `entrant_statuses` returns it.

Plan: .ignore/implementation/plan_baseline_panel.md
"""
from __future__ import annotations

import csv
import math
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

import numpy as np

REPO = Path(__file__).resolve().parents[3]
_TRAINING = REPO / "tools" / "training"
if str(_TRAINING) not in sys.path:
    sys.path.insert(0, str(_TRAINING))

from nosp_struct_schema import ENTRANT_NAMES, STATUS_OK, read_nospstruct  # type: ignore # noqa: E402

STRUCTSEL = REPO / "build" / "bin" / "nosp_structsel.exe"
LBVH_TOOL = REPO / "build-variants" / "x72" / "bin" / "nosp_x72_lbvh.exe"

CONFIG_A: Dict[str, Any] = {"bucket": 8, "depth": 12, "bins": 16}
CONFIG_B: Dict[str, Any] = {"bucket": 4, "depth": 48, "bins": 16}
CT, CI = 1.0, 1.2

# Counted entrants of nosp_structsel that the panel reports (besides flatbvh-sah and lbvh).
OTHER_COUNTABLE = ("tinybvh", "bvh-index", "uniform-grid", "rtree", "pca-oriented")
NOT_MEASURED = ("octree", "kdtree")
# The panel table's members, in column order. Each is countable, so each needs a cost on every view.
TABLE_MEMBERS = ("default-sah", "flatbvh-sah", "tinybvh", "bvh-index", "uniform-grid", "rtree", "pca-oriented", "lbvh")


class ToolMissing(RuntimeError):
    """A tool the panel needs is not built. The flow turns this into INCOMPLETE; nothing is computed instead."""


def require_tool(path: Path, owner: str) -> Path:
    if not Path(path).is_file():
        raise ToolMissing(f"{Path(path).name} is not built (owner: {owner}); the panel cannot be measured without it")
    return Path(path)


@dataclass
class PanelRun:
    costs: Dict[str, np.ndarray]                       # member -> (views,), NaN where the member has no counted cost
    tool_flatbvh: Dict[str, np.ndarray]                # "A"/"B" -> the LBVH tool's own flatbvh-sah column
    entrants: Dict[str, Dict[str, Dict[str, Any]]]     # config -> entrant name -> {"status", "reason"} (structsel)
    lbvh_status: Dict[str, str] = field(default_factory=dict)   # config -> the LBVH tool's stderr status lines

    def missing_views(self) -> Dict[str, int]:
        return {k: int(np.isnan(v).sum()) for k, v in self.costs.items()}


# -- readers ---------------------------------------------------------------------------------

def read_entrants_csv(path: Path) -> Dict[str, Dict[str, Any]]:
    """nosp_structsel's entrants.csv -> {name: {"id", "status", "reason", "config"}}."""
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError(f"{path} lists no entrants")
    return {r["name"]: {"id": int(r["id"]), "status": int(r["status"]), "reason": r["reason"], "config": r["config"]}
            for r in rows}


def entrant_statuses(run_or_dir: Any, config: str = "B") -> Dict[str, Dict[str, Any]]:
    """Each entrant's status (0 Ok, 1 Uncounted, 2 NotApplicable) and the tool's own reason, at `config`.
    Takes a PanelRun or the out_dir given to panel_costs."""
    if isinstance(run_or_dir, PanelRun):
        return run_or_dir.entrants[config]
    return read_entrants_csv(Path(run_or_dir) / config / "structsel" / "entrants.csv")


def read_pose_count(path: Path) -> int:
    """Rows of a nosp_datagen --dump-poses CSV; refuses indices that are not 0..n-1 ascending."""
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(ln for ln in f if not ln.startswith("#")))
    ids = [int(r["index"]) for r in rows]
    if not rows or ids != list(range(len(rows))):
        raise ValueError(f"{path}: pose indices must be 0..n-1 ascending and the list must not be empty")
    return len(rows)


def sidecar_columns(sidecar: Path, names: Sequence[str]) -> Dict[str, np.ndarray]:
    """Per-view composite of each entrant in `names`, NaN where its status on that view is not Ok."""
    ds = read_nospstruct(sidecar)
    costs = ds["views"]["costs"]
    out: Dict[str, np.ndarray] = {}
    for name in names:
        eid = ENTRANT_NAMES.index(name)
        ok = costs["status"][:, eid] == STATUS_OK
        out[name] = np.where(ok, costs["composite"][:, eid].astype(np.float64), np.nan)
    return out


def read_lbvh_csv(path: Path, views: int) -> Dict[str, np.ndarray]:
    """The LBVH tool's CSV -> {"flatbvh": (views,), "lbvh": (views,)}, NaN where the status is not 0."""
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if len(rows) != views or [int(r["view"]) for r in rows] != list(range(views)):
        raise ValueError(f"{path}: expected {views} rows for views 0..{views - 1}, found {len(rows)}")
    out = {}
    for key, col in (("flatbvh", "flatbvh_sah"), ("lbvh", "lbvh")):
        status = np.array([int(r[f"{col}_status"]) for r in rows])
        value = np.array([float(r[f"{col}_composite"]) for r in rows], np.float64)
        out[key] = np.where(status == 0, value, np.nan)
    return out


def dataset_sah_costs(dataset: Path) -> np.ndarray:
    """sahCost of every record of a .nospds dataset (the baseline the default SAH tree must reproduce)."""
    from dataset_preprocessor import read_dataset  # type: ignore  # imported here: it is heavy and only the flow needs it
    _, records = read_dataset(dataset)
    return np.asarray(records["sahCost"], np.float64)


# -- running the tools -----------------------------------------------------------------------

def _run(cmd: Sequence[Any], log: Path, cwd: Path, runner: Optional[Any]) -> None:
    cmd = [str(c) for c in cmd]
    if runner is not None:               # the flow passes fc.run, which echoes, logs and ledgers the binary
        runner(cmd, cwd=cwd, log=log)
        return
    proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace")
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text((proc.stdout or "") + (proc.stderr or ""), encoding="utf-8")
    if proc.returncode != 0:
        raise RuntimeError(f"command failed with exit {proc.returncode}: {' '.join(cmd)}")


def _common_args(cfg: Mapping[str, Any], rays: int) -> List[str]:
    return ["--rays", str(rays), "--bucket", str(cfg["bucket"]), "--depth", str(cfg["depth"]),
            "--bins", str(cfg["bins"]), "--ct", str(CT), "--ci", str(CI)]


def panel_run(mesh_args: Sequence[Any], poses_csv: Path, out_dir: Path, rays: int, *,
              configs: Optional[Mapping[str, Mapping[str, Any]]] = None, threads: Optional[int] = None,
              runner: Optional[Any] = None) -> PanelRun:
    """Run both tools at both configs on `poses_csv`. `mesh_args` is [] for the tools' own bunny, else
    ["--mesh", path]. `runner(cmd, cwd=, log=)` defaults to subprocess; the flow passes flow_common.run."""
    structsel = require_tool(STRUCTSEL, "nosp_structsel (plan_per_view_structure_selection.md)")
    lbvh = require_tool(LBVH_TOOL, "idea 72 cpp/build_tool.bat")
    cfgs = dict(configs) if configs is not None else {"A": CONFIG_A, "B": CONFIG_B}
    threads = threads or max(1, os.cpu_count() or 1)
    out_dir = Path(out_dir)
    views = read_pose_count(Path(poses_csv))

    tables: Dict[str, Dict[str, np.ndarray]] = {}
    tool_flat: Dict[str, np.ndarray] = {}
    entrants: Dict[str, Dict[str, Dict[str, Any]]] = {}
    lbvh_notes: Dict[str, str] = {}
    wanted = ("flatbvh-sah",) + OTHER_COUNTABLE
    for name, cfg in cfgs.items():
        folder = out_dir / name
        sdir = folder / "structsel"
        sdir.mkdir(parents=True, exist_ok=True)
        _run([structsel, "--poses", poses_csv, "--out", sdir, *mesh_args, "--no-nosp-oracle", "--threads", threads,
              *_common_args(cfg, rays)], folder / "structsel.log", REPO, runner)
        sidecar = sdir / "structures.nospstruct"
        if not sidecar.is_file():
            raise RuntimeError(f"nosp_structsel wrote no sidecar at {sidecar}")
        tables[name] = sidecar_columns(sidecar, wanted)
        entrants[name] = {k: {"status": v["status"], "reason": v["reason"], "config": v["config"]}
                          for k, v in read_entrants_csv(sdir / "entrants.csv").items()}
        lcsv = folder / "lbvh.csv"
        _run([lbvh, "--poses", poses_csv, "--out", lcsv, *mesh_args, "--threads", threads,
              *_common_args(cfg, rays)], folder / "lbvh.log", REPO, runner)
        got = read_lbvh_csv(lcsv, views)
        tables[name]["lbvh"] = got["lbvh"]
        tool_flat[name] = got["flatbvh"]
        log = folder / "lbvh.log"
        lbvh_notes[name] = "\n".join(l for l in log.read_text(encoding="utf-8").splitlines() if "x72_lbvh" in l) \
            if log.is_file() else ""
        for col in tables[name].values():
            if len(col) != views:
                raise RuntimeError(f"{name}: a column has {len(col)} rows for {views} views")

    costs: Dict[str, np.ndarray] = {}
    if "B" in tables:
        costs["default-sah"] = tables["B"]["flatbvh-sah"]
        for m in OTHER_COUNTABLE + ("lbvh",):
            costs[m] = tables["B"][m]
    if "A" in tables:
        costs["flatbvh-sah"] = tables["A"]["flatbvh-sah"]
        for m in OTHER_COUNTABLE + ("lbvh",):
            costs[f"A/{m}"] = tables["A"][m]
    return PanelRun(costs, tool_flat, entrants, lbvh_notes)


def panel_costs(mesh_args: Sequence[Any], poses_csv: Path, out_dir: Path, rays: int, **kw: Any) -> Dict[str, np.ndarray]:
    """{member: per-view counted composite}. See the module docstring. Extra keywords go to panel_run."""
    return panel_run(mesh_args, poses_csv, out_dir, rays, **kw).costs


# -- scoring (pure: arrays in, numbers out) --------------------------------------------------

def pooled(values: np.ndarray) -> float:
    """Mean over the views, NaN when any view has no counted cost."""
    v = np.asarray(values, np.float64)
    return float(v.mean()) if v.size and np.all(np.isfinite(v)) else math.nan


def _ratio(num: float, den: float) -> float:
    return num / den if den > 0.0 and math.isfinite(num) and math.isfinite(den) else math.nan


def abs_error_from_one(ratio: float) -> float:
    return abs(ratio - 1.0) if math.isfinite(ratio) else math.nan


def score_mesh(costs: Mapping[str, np.ndarray], tool_flatbvh: Mapping[str, np.ndarray],
               dataset_sah: np.ndarray) -> Dict[str, Any]:
    """The gate's four row criteria, and the panel ratios, for one mesh.

    members_missing_views            views, summed over TABLE_MEMBERS, with no counted cost
    default_sah_pooled_error         |pooled(default-sah) / pooled(dataset sahCost) - 1|
    default_sah_worst_view_error     max over views of |default-sah / sahCost - 1|
    flatbvh_tool_pooled_error        max over configs of |pooled(tool flatbvh-sah) / pooled(nosp_structsel's) - 1|
    ratios / pooled                  every costs key: pooled composite, and its ratio to the default SAH
    Anything not measurable is NaN, which no criterion accepts."""
    for m in TABLE_MEMBERS:
        if m not in costs:
            raise KeyError(f"panel member {m!r} has no cost array")
    sah = np.asarray(dataset_sah, np.float64)
    default = np.asarray(costs["default-sah"], np.float64)
    if sah.shape != default.shape:
        raise ValueError(f"{sah.size} dataset sahCost values for {default.size} panel views")
    missing = sum(int(np.isnan(np.asarray(costs[m], np.float64)).sum()) for m in TABLE_MEMBERS)

    with np.errstate(invalid="ignore", divide="ignore"):
        per_view = np.where(sah > 0.0, default / sah, np.nan)
    worst = float(np.max(np.abs(per_view - 1.0))) if np.all(np.isfinite(per_view)) else math.nan

    structsel_of = {"A": costs["flatbvh-sah"], "B": costs["default-sah"]}
    tool_errors = [abs_error_from_one(_ratio(pooled(tool_flatbvh[c]), pooled(structsel_of[c]))) for c in ("A", "B")
                   if c in tool_flatbvh]
    tool_error = max(tool_errors) if tool_errors and all(math.isfinite(e) for e in tool_errors) else math.nan

    pooled_costs = {k: pooled(v) for k, v in costs.items()}
    base = pooled_costs["default-sah"]
    ratios = {k: _ratio(v, base) for k, v in pooled_costs.items()}
    return {"members_missing_views": missing,
            "default_sah_pooled_error": abs_error_from_one(_ratio(base, pooled(sah))),
            "default_sah_worst_view_error": worst,
            "flatbvh_tool_pooled_error": tool_error,
            "pooled": pooled_costs, "ratios": ratios,
            "missing_by_member": {k: int(np.isnan(np.asarray(v, np.float64)).sum()) for k, v in costs.items()}}


def best_member(ratios: Mapping[str, float], members: Sequence[str] = TABLE_MEMBERS) -> Optional[str]:
    """The member with the lowest finite ratio among `members`; the first in `members` wins a tie.
    None when no member has one. Reported, never gated."""
    best, best_value = None, math.inf
    for m in members:
        v = ratios.get(m, math.nan)
        if math.isfinite(v) and v < best_value:
            best, best_value = m, v
    return best
