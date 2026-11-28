"""Idea 224 - pure rules of the guarded drift picker (standard library only; no file, no tool, no random).

The net is  :net=M,K,R  on an arm spec (see cpp/src/nosp_x224_drift_picker.cpp). This file holds the grid of settings, the arm
spec strings, the pick rule for (M, K), the arm list of the timed run and the gate legs. Idea 221's gate legs and checks are
reused by path (importlib, a private module name), so there is one copy of them.
"""
from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

_REPO = Path(__file__).resolve().parents[3]


def _load_221_core() -> Any:
    name = "idea221_cautious_core_for_224"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, _REPO / "playground/221_drift_picker_cautious/scripts/cautious_core.py")
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


CC221 = _load_221_core()
GATE_CRITERIA = CC221.GATE_CRITERIA
gate_legs = CC221.gate_legs                         # the four legs of gate C, unchanged
new_seed_problems = CC221.new_seed_problems
stage_limit_problems = CC221.stage_limit_problems  # each timeout exactly twice its estimate

MARGINS: Tuple[float, ...] = (0.10, 0.25, 0.50)
GAPS: Tuple[int, ...] = (4, 16, 32)
RETRIES = 3
PICK_MEDIAN_PCT = 0.5     # idea 221's half tolerance
PICK_MESH_PCT = 1.5
PICK_PATH_PCT = 10.0      # the main session's guard, not the owner's gate
MIN_SAVING = 0.03         # idea 221's go rule: a predicted net saving under 3 % is a no-go
SAVING_BAND = 0.005       # savings within half a point of the best are taken as equal


def settings(margins: Sequence[float] = MARGINS, gaps: Sequence[int] = GAPS, retries: int = RETRIES) -> List[Tuple[float, int, int]]:
    """Every (M, K, R) of the grid, M ascending then K ascending."""
    return [(float(m), int(k), int(retries)) for m in margins for k in gaps]


def net_suffix(margin: float, gap: int, retries: int) -> str:
    """The suffix of an arm spec: ':net=0.25,16,3'."""
    return f":net={float(margin):g},{int(gap)},{int(retries)}"


def setting_name(margin: float, gap: int, retries: int) -> str:
    return f"M{float(margin):g}_K{int(gap)}_R{int(retries)}"


def with_net(spec: str, margin: float, gap: int, retries: int) -> str:
    """An arm spec with the net on it (learned arms and growth only). A spec that has one already is refused."""
    if ":net=" in spec:
        raise ValueError(f"the spec already has a net: {spec}")
    if not spec.startswith(("mlp:", "rf:", "gbt:", "gnn:", "growth:", "one:")):
        raise ValueError(f"the net is for learned arms and the growth rule, not {spec}")
    return spec + net_suffix(margin, gap, retries)


def parse_net_suffix(spec: str) -> Optional[Tuple[float, int, int]]:
    """(M, K, R) of a spec's suffix, or None. The same checks as the tool (M >= 0, K >= 1, R >= 1, three numbers)."""
    at = spec.rfind(":net=")
    if at < 0:
        return None
    parts = spec[at + 5:].split(",")
    if len(parts) != 3:
        raise ValueError(f"the net suffix wants M,K,R: {spec}")
    m, k, r = float(parts[0]), int(parts[1]), int(parts[2])
    if not (math.isfinite(m) and m >= 0.0 and k >= 1 and r >= 1):
        raise ValueError(f"the net wants M >= 0, K >= 1, R >= 1: {spec}")
    return m, k, r


# -- the pick rule ------------------------------------------------------------------------------------------------------------

def _median(values: Sequence[float]) -> float:
    vals = sorted(float(v) for v in values)
    if not vals:
        return float("nan")
    mid = len(vals) // 2
    return vals[mid] if len(vals) % 2 else 0.5 * (vals[mid - 1] + vals[mid])


def tree_ok(per_mesh_pct: Mapping[str, float], per_path_pct: Mapping[str, float], median_max: float = PICK_MEDIAN_PCT,
            mesh_max: float = PICK_MESH_PCT, path_max: float = PICK_PATH_PCT) -> bool:
    """One seed model of one setting: the median over validation meshes at most median_max, the worst mesh at most mesh_max
    (idea 221's half tolerance) and the worst single path at most path_max (percent worse than the growth rule's on that path;
    the main session's guard, not the owner's gate). Anything missing or not finite fails."""
    mesh = [float(v) for v in per_mesh_pct.values()]
    path = [float(v) for v in per_path_pct.values()]
    if not mesh or not path or not all(math.isfinite(v) for v in mesh + path):
        return False
    return _median(mesh) <= median_max and max(mesh) <= mesh_max and max(path) <= path_max


def setting_eligible(per_seed: Mapping[str, Mapping[str, Mapping[str, float]]], median_max: float = PICK_MEDIAN_PCT,
                     mesh_max: float = PICK_MESH_PCT, path_max: float = PICK_PATH_PCT) -> bool:
    """A setting is eligible when EVERY one of the timed seed models passes tree_ok. per_seed maps a seed to
    {"mesh": {mesh: pct}, "path": {"mesh/path": pct}}. No seed: not eligible."""
    if not per_seed:
        return False
    return all(tree_ok(v.get("mesh", {}), v.get("path", {}), median_max, mesh_max, path_max) for v in per_seed.values())


def pick_setting(rows: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """The pick of (M, K). Each row: margin, gap, eligible (bool), net_saving (predicted, a fraction of the update). Among the
    eligible rows with a finite saving of at least MIN_SAVING: the rows within SAVING_BAND of the best saving are taken as equal
    (the validation paths may hold no poor rebuild, so the saving cannot tell the settings apart), and the most protective of
    them is picked: the smallest M, then the largest K (the one repair on record, the engine rule's in idea 221, came 32
    frames after the poor rebuild). None eligible, or no saving of MIN_SAVING: no pick, go False (the count stops as a no-go)."""
    ok = [r for r in rows if bool(r["eligible"]) and math.isfinite(float(r["net_saving"]))]
    if not ok:
        return {"picked": None, "go": False, "reason": "none eligible"}
    top = max(float(r["net_saving"]) for r in ok)
    if top < MIN_SAVING:
        return {"picked": None, "go": False, "reason": f"the best predicted net saving {top:.4f} is under {MIN_SAVING:g}"}
    near = [r for r in ok if float(r["net_saving"]) >= top - SAVING_BAND - 1e-12]
    best = min(near, key=lambda r: (float(r["margin"]), -int(r["gap"])))
    return {"picked": {"margin": float(best["margin"]), "gap": int(best["gap"]), "retries": int(best.get("retries", RETRIES))},
            "go": True, "reason": ""}


# -- the arm list --------------------------------------------------------------------------------------------------------------

def timed_arm_specs(seed_files: Mapping[str, str], tau: float, ref_file: str, ref_tau: float, net: Tuple[float, int, int],
                    growth_tau: float = 2.5) -> Dict[str, Any]:
    """The timed arms of the run as name -> spec, in groups. The graph network is not here (it stays dropped); the roots file of
    the `perfect` arm is added by the flow. gated: the picker with the net, one arm per seed model. reported: the same models
    without the net, idea 217's rf setting with the net, the growth rule with the net."""
    m, k, r = net
    gated = {f"picker_s{s}": with_net(f"mlp:{Path(f).as_posix()}:{float(tau):.9g}", m, k, r) for s, f in seed_files.items()}
    reported = {f"nonet_s{s}": f"mlp:{Path(f).as_posix()}:{float(tau):.9g}" for s, f in seed_files.items()}
    reported["ref217_net"] = with_net(f"rf:{Path(ref_file).as_posix()}:{float(ref_tau):.9g}", m, k, r)
    reported["growth_net"] = with_net(f"growth:{float(growth_tau):g}", m, k, r)
    plain = {"baseline": "baseline", "baseline_twin": "baseline", "growth": f"growth:{float(growth_tau):g}"}
    return {"plain": plain, "gated": gated, "reported": reported}


def worst_path_ratio(sah_arm: Sequence[float], sah_ref: Sequence[float]) -> float:
    """The worst single path: the largest percent by which an arm's tree cost is above the reference's on one path
    (sequences of the per-path SAH sums). nan when a reference is not positive."""
    worst = float("-inf")
    for a, b in zip(sah_arm, sah_ref):
        if not (float(b) > 0.0):
            return float("nan")
        worst = max(worst, 100.0 * (float(a) / float(b) - 1.0))
    return worst if worst > float("-inf") else float("nan")


def path_overlap_problems(mine: Sequence[int], earlier: Mapping[str, Sequence[Tuple[int, int]]]) -> List[str]:
    """Path ids of this idea that fall inside an earlier idea's inclusive (lo, hi) ranges. Empty when every id is new."""
    out: List[str] = []
    for label, ranges in earlier.items():
        clash = sorted(i for i in (int(x) for x in mine) if any(int(lo) <= i <= int(hi) for lo, hi in ranges))
        if clash:
            out.append(f"path ids {clash[:3]}{'...' if len(clash) > 3 else ''} are also used by {label}")
    return out
