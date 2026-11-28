"""Idea 225 - pure rules of the confirmation of idea 224 (standard library only; no file, no tool, no random).

Idea 224's guard_core (and through it idea 221's cautious_core) is loaded by path under a private module name, so there is one
copy of the four legs of gate C and of the seed, path-id and limit checks. This file adds what is new here: three draws, the
fixed setting check, the worst of the three seed models within a draw, the arm list and the checks between draws.
"""
from __future__ import annotations

import importlib.util
import itertools
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

_REPO = Path(__file__).resolve().parents[3]


def _load_224_guard() -> Any:
    name = "idea224_guard_core_for_225"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, _REPO / "playground/224_drift_picker_guarded/scripts/guard_core.py")
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


GC224 = _load_224_guard()
GATE_CRITERIA = GC224.GATE_CRITERIA
gate_legs = GC224.gate_legs                         # the four legs of gate C, idea 224's (idea 221's) code
stage_limit_problems = GC224.stage_limit_problems  # each timeout exactly twice its estimate

DROPPED_ARMS: Tuple[str, ...] = ("ref217_net", "growth_net")
STAT_KEYS: Tuple[str, ...] = ("time_vs_growth_med", "time_vs_growth_hi", "time_vs_engine_med", "tree_vs_growth_med_pct",
                              "tree_vs_growth_max_mesh_pct")


# -- the fixed setting --------------------------------------------------------------------------------------------------------

def fixed_setting_problems(record: Any, fixed: Mapping[str, Any], picker_224: Mapping[str, Any] = None) -> List[str]:
    """Idea 224's count record (count.json) must name exactly the fixed net (margin, gap, retries) and say go. picker_224, when
    given, is idea 224's `gated_picker` block: its setting name and threshold must be the fixed picker. Empty list: all as fixed."""
    if not isinstance(record, Mapping):
        return ["idea 224's count record is not a mapping"]
    out: List[str] = []
    if record.get("go") is not True:
        out.append("idea 224's count record does not say go")
    pick = record.get("picked")
    if not isinstance(pick, Mapping):
        out.append("idea 224's count record names no picked setting")
    else:
        for key in ("margin", "gap", "retries"):
            got = pick.get(key)
            try:
                same = got is not None and float(got) == float(fixed[key])
            except (TypeError, ValueError):
                same = False
            if not same:
                out.append(f"idea 224 picked {key} = {got!r}, this idea is fixed at {fixed[key]!r}")
    if picker_224 is not None:
        if picker_224.get("setting") != fixed["setting"]:
            out.append(f"idea 224's picker setting is {picker_224.get('setting')!r}, this idea is fixed at {fixed['setting']!r}")
        if abs(float(picker_224.get("tau", float("nan"))) - float(fixed["tau"])) > 1e-12:
            out.append(f"idea 224's picker threshold is {picker_224.get('tau')!r}, this idea is fixed at {fixed['tau']!r}")
    return out


def mirror_problems(mine: Mapping[str, Any], theirs: Mapping[str, Any], keys: Sequence[str]) -> List[str]:
    """Config values that must equal idea 224's (tool, tau, timing, motion, tolerances, calibration meshes ...)."""
    return [f"config key {k!r} differs from idea 224's" for k in keys if mine.get(k) != theirs.get(k)]


def pin_problems(mine: Mapping[str, str], theirs: Mapping[str, str]) -> List[str]:
    """A pin that both configs hold must be the same value (copied, not re-typed). Pins only here may be empty."""
    return [f"pin {k} differs from idea 224's" for k, v in mine.items() if k in theirs and v != theirs[k]]


# -- the draws -----------------------------------------------------------------------------------------------------------------

def draw_plan(cfg: Mapping[str, Any], full: bool, paths: int = 0) -> List[Dict[str, Any]]:
    """The draws of a run. Full: A, B, C with their fresh seeds, spare seeds and held path ids. Quick: one draw, its own seed and
    ids (the first `paths` of them)."""
    if not full:
        q = cfg["quick"]["draw"]
        return [{"name": str(q["name"]), "prefix": "Q", "fresh": [int(q["mesh_seed"])], "spare": [],
                 "ids": [int(i) for i in q["path_ids"]][: int(paths)]}]
    out = []
    for name, d in cfg["draws"].items():
        lo, hi = d["path_ids"]
        out.append({"name": str(name), "prefix": f"H{name}", "fresh": [int(s) for s in d["fresh_seeds"]],
                    "spare": [int(s) for s in d["spare_seeds"]], "ids": list(range(int(lo), int(hi) + 1))})
    return out


def seed_problems(mine: Mapping[str, Sequence[int]], earlier: Mapping[str, Sequence[int]]) -> List[str]:
    """Seeds of this idea that appear in an earlier idea's list, and seeds shared between two of this idea's own draws."""
    out = list(GC224.new_seed_problems(mine, earlier))
    for (a, sa), (b, sb) in itertools.combinations(mine.items(), 2):
        clash = sorted(set(int(s) for s in sa) & set(int(s) for s in sb))
        if clash:
            out.append(f"{a} and {b} share the seeds {clash}")
    return out


def path_problems(draw_ranges: Mapping[str, Sequence[int]], quick_ids: Sequence[int],
                  earlier: Mapping[str, Sequence[Tuple[int, int]]]) -> List[str]:
    """Held path ids that fall inside an earlier idea's inclusive ranges, or inside another draw of this idea (or the quick ids)."""
    out: List[str] = []
    for name, (lo, hi) in draw_ranges.items():
        out += [f"draw {name}: {p}" for p in GC224.path_overlap_problems(range(int(lo), int(hi) + 1), earlier)]
    out += [f"quick: {p}" for p in GC224.path_overlap_problems([int(i) for i in quick_ids], earlier)]
    mine = {f"draw {n}": [(int(lo), int(hi))] for n, (lo, hi) in draw_ranges.items()}
    for name, (lo, hi) in draw_ranges.items():
        others = {k: v for k, v in mine.items() if k != f"draw {name}"}
        out += [f"draw {name}: {p}" for p in GC224.path_overlap_problems(range(int(lo), int(hi) + 1), others)]
    out += [f"quick: {p}" for p in GC224.path_overlap_problems([int(i) for i in quick_ids], mine)]
    return out


# -- the arms -----------------------------------------------------------------------------------------------------------------

def arm_names(seeds: Sequence[str]) -> List[str]:
    """The timed arms of one draw, in the order they are given to the tool (the `perfect` arm last)."""
    s = [str(x) for x in seeds]
    return ["baseline", "baseline_twin", "growth", *[f"picker_s{x}" for x in s], *[f"nonet_s{x}" for x in s], "perfect"]


# -- the gate over draws -------------------------------------------------------------------------------------------------------

def _worst(values: Sequence[float]) -> float:
    vals = [float(v) for v in values]
    if not vals or not all(math.isfinite(v) for v in vals):
        return float("nan")
    return max(vals)


def worst_stats(per_model: Mapping[str, Mapping[str, float]], aa_ratio: float, aa_half_width: float) -> Dict[str, float]:
    """The worst of the seed models of ONE draw for every leg (the largest value of each of STAT_KEYS; a nan counts as the worst
    and stays nan), with the draw's A/A control. per_model maps a model arm to a dict holding STAT_KEYS."""
    if not per_model:
        raise ValueError("no seed model")
    out = {k: _worst([m.get(k, float("nan")) for m in per_model.values()]) for k in STAT_KEYS}
    out["aa_ratio"], out["aa_half_width"] = float(aa_ratio), float(aa_half_width)
    return out


def draw_legs(stats: Mapping[str, float], tree_max_pct: float, mesh_max_pct: float, aa_ratio_max: float,
              aa_half_max: float) -> Dict[str, float]:
    return gate_legs(stats, tree_max_pct=tree_max_pct, mesh_max_pct=mesh_max_pct, aa_ratio_max=aa_ratio_max, aa_half_max=aa_half_max)


def draw_rows(stats_by_draw: Mapping[str, Mapping[str, float]], tree_max_pct: float = 1.0, mesh_max_pct: float = 3.0,
              aa_ratio_max: float = 0.015, aa_half_max: float = 0.015) -> List[Dict[str, Any]]:
    """One gate row per draw: the unit name and the four 0/1 legs."""
    return [{"unit": f"draw {d}", **draw_legs(s, tree_max_pct, mesh_max_pct, aa_ratio_max, aa_half_max)}
            for d, s in stats_by_draw.items()]


def count_over(per_mesh_pct: Mapping[str, float], limit_pct: float) -> List[str]:
    """Meshes whose tree is more than limit_pct worse (a nan counts as over)."""
    return sorted(m for m, v in per_mesh_pct.items() if not (math.isfinite(float(v)) and float(v) <= float(limit_pct)))
